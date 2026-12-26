import forms
import os, sqlite3, threading, time, secrets, json, hashlib, re, multiprocessing
from datetime import datetime, timezone
from contextlib import contextmanager, asynccontextmanager
from pathlib import Path
from collections import Counter
from typing import Literal
from fastapi import FastAPI, Request, Response, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ConfigDict
from pebble import ProcessPool
from engine import stamp, read, sample, verify, readiness, bundle, REQ, norm

lock = threading.RLock()
wake = threading.Event()
url = os.getenv("DATABASE_URL")


def token():
    return secrets.token_urlsafe(32)


def digest(s):
    return hashlib.sha256(s if isinstance(s, bytes) else s.encode()).hexdigest()


def check(ok, msg="Access denied", code=403):
    if not ok:
        raise HTTPException(code, msg)


@contextmanager
def db():
    with lock:
        if url:
            import psycopg

            conn = psycopg.connect(url, connect_timeout=6)
        else:
            Path("data").mkdir(exist_ok=True)
            conn = sqlite3.connect(os.getenv("DB", "data/private.db"))
        try:
            with conn:
                yield lambda q, *a: conn.execute(q.replace("?", "%s") if url else q, a)
        finally:
            conn.close()


def migrate():
    with db() as q:
        q(
            "CREATE TABLE IF NOT EXISTS cases(id text primary key,owner text,updated bigint,body text)"
        )
        q(
            "CREATE TABLE IF NOT EXISTS files(cid text references cases(id) on delete cascade,id text primary key,bytes bytea)"
        )
        q("CREATE INDEX IF NOT EXISTS by_owner ON cases(owner)")
        q("CREATE TABLE IF NOT EXISTS migrations(version int primary key)")
        q("INSERT INTO migrations VALUES (1) ON CONFLICT DO NOTHING")


def event(c, tool, text, level="ok"):
    c["events"].append(
        dict(
            tool=tool,
            text=text,
            level=level,
            at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        )
    )


def save(q, c):
    if c["status"] == "Processing" and "form" in c:
        c["form"].update(approved=False, queued=True)
        q("DELETE FROM files WHERE cid=? AND id=?", c["id"], c["id"] + ":output")
    c["version"] += 1
    q(
        "UPDATE cases SET body=?, updated=? WHERE id=?",
        json.dumps(c),
        int(time.time()),
        c["id"],
    )
    if c["status"] == "Processing" or c.get("form", {}).get("queued"):
        wake.set()


def get(q, cid, owner=None):
    row = q("SELECT owner,body FROM cases WHERE id=?", cid).fetchone()
    check(row and (owner is None or owner == row[0]), "Case not found", 404)
    return json.loads(row[1])


def put(q, c, key, b):
    q(
        "INSERT INTO files VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET bytes=excluded.bytes",
        c["id"],
        key,
        b,
    )


def blob(q, c, key):
    r = q("SELECT bytes FROM files WHERE cid=? AND id=?", c["id"], key).fetchone()
    check(r, "File not ready", 404)
    return bytes(r[0])


def validate(name, raw):
    ext = name.split(".")[-1].lower()
    check(
        0 < len(raw) <= 5 * 1024**2
        and ext in ("pdf", "jpg", "jpeg", "png")
        and raw.startswith(
            {"pdf": b"%PDF-", "png": b"\x89PNG\r\n\x1a\n"}.get(ext, b"\xff\xd8\xff")
        ),
        "Choose a valid PDF, JPEG or PNG up to 5 MB",
        422,
    )
    return re.sub(r"[^\w .-]", "_", name)[-90:]


def add(q, c, name, raw, scope=None):
    name = validate(name, raw)
    if url:
        check(
            q("SELECT pg_database_size(current_database())").fetchone()[0] < 810000000,
            "Storage capacity reached",
            503,
        )
    check(
        len(c["docs"]) < 18
        and sum(d["size"] for d in c["docs"]) + len(raw) <= 25 * 1024**2,
        "Case file limit reached",
        413,
    )
    h = digest(raw)
    check(
        all(d["hash"] != h for d in c["docs"]),
        "Duplicate file. Choose different evidence.",
        409,
    )
    d = dict(id=token(), name=name, size=len(raw), hash=h, scope=scope)
    put(q, c, d["id"], raw)
    c["docs"].append(d)
    if scope is None and c.get("form", {}).get("selected") is not None:
        c["form"]["selected"].append(d["id"])
    c.update(status="Processing", score=0, attempts=0)
    q("DELETE FROM files WHERE id=?", c["id"])
    event(c, "ingest", "Received " + name)


def plan(c):
    if not c["requirements"]:
        c.update(status="Form workspace", score=0, rows=[])
        return
    rows = verify(c)
    c.update(rows=rows, score=readiness(rows, c["optional"]))
    event(c, "compare_evidence", f"{c['score']}% of mandatory evidence verified")
    for i, r in enumerate(rows):
        link = c["links"].get(str(i))
        if link and link.get("pending"):
            pending = link.pop("pending")
            doc = next(d for d in c["docs"] if d["id"] == pending)
            ok = r["doc"] == doc["id"] and r["state"] == "Verified"
            link["result"] = (
                "Evidence verified"
                if ok
                else "Replacement insufficient. Please retry with a complete "
                + r["label"]
            )
            if not ok:
                r["reason"] = f"Received {doc['kind']} · " + r["reason"]
            event(c, "validate_replacement", link["result"], "ok" if ok else "warning")
        if r["state"] == "Verified":
            if link:
                link["closed"] = True
        else:
            event(
                c,
                "replan" if link else "create_resolution_task",
                r["label"] + " · " + r["reason"],
                "warning",
            )
    c["status"] = "Assembling" if c["score"] == 100 else "Needs attention"


def step(cid):
    with db() as q:
        current = get(q, cid)
        queued = current.get("form", {}).get("queued") and current["status"] not in (
            "Processing",
            "Paused",
            "Assembling",
        )
    if queued:
        process_form(current)
        return
    with db() as q:
        c = get(q, cid)
        if c["status"] not in ("Processing", "Assembling"):
            return
        doc = next((d for d in c["docs"] if "pages" not in d), None)
        if doc:
            raw = blob(q, c, doc["id"])
        elif c["status"] == "Processing":
            plan(c)
            save(q, c)
            return
        else:
            index = {d["id"]: d for d in c["docs"]}
            previews = {
                r["doc"]: [
                    blob(q, c, r["doc"] + str(n))
                    for n in range(len(index[r["doc"]]["pages"]))
                ]
                for r in c["rows"]
                if r["state"] == "Verified"
            }
    if doc:
        try:
            info, imgs = pool.schedule(read, args=(raw,), timeout=55).result()
        except Exception:
            if not doc.get("retry"):
                doc["retry"] = True
                event(c, "retry", "Read failed. Retrying once.", "warning")
                with db() as q:
                    if get(q, cid)["version"] == c["version"]:
                        save(q, c)
                time.sleep(0.5)
                return
            info, imgs = dict(kind="Unreadable", pages=[], title=""), []
        doc.update(info)
        event(c, "read_document", f"{doc['name']} · {len(imgs)} pages")
        if not imgs or any(len(p["text"].strip()) < 12 for p in doc["pages"]):
            event(
                c, "request_rescan", "Unreadable evidence · " + doc["name"], "warning"
            )
        else:
            event(c, "classify_document", doc["kind"] + " · " + doc["name"])
            event(
                c,
                "extract_document_fields",
                f"{sum(len(p['fields']) for p in doc['pages'])} labeled fields from {doc['name']}",
            )
            if any(x != doc and x.get("pages") == doc["pages"] for x in c["docs"]):
                event(
                    c,
                    "detect_duplicates",
                    "Repeated content · " + doc["name"],
                    "warning",
                )
    else:
        c["status"] = "Ready for review"
        event(
            c,
            "generate_bundle",
            f"Prepared {len(previews)} attachments for human review",
        )
        result = pool.schedule(bundle, args=(c, previews), timeout=40).result()
    with db() as q:
        if get(q, cid)["version"] != c["version"]:
            return
        if doc:
            for n, img in enumerate(imgs):
                put(q, c, doc["id"] + str(n), img)
        else:
            put(q, c, cid, result)
        save(q, c)


def worker(stop):
    while not stop.is_set():
        try:
            wake.clear()
            with db() as q:
                threshold = int(time.time()) - 604800
                q(
                    "DELETE FROM files WHERE cid IN (SELECT id FROM cases WHERE updated<?)",
                    threshold,
                )
                q("DELETE FROM cases WHERE updated<?", threshold)
                ids = [
                    i
                    for i, b in q("SELECT id,body FROM cases ORDER BY updated")
                    if (state := json.loads(b))["status"]
                    in ("Processing", "Assembling")
                    or state["status"] != "Paused"
                    and state.get("form", {}).get("queued")
                ]
            if not ids:
                wake.wait(30)
            for cid in ids:
                try:
                    step(cid)
                except HTTPException:
                    continue
                except Exception:
                    with db() as q:
                        c = get(q, cid)
                        if c["status"] in ("Processing", "Assembling"):
                            c["status"] = "Paused"
                            event(
                                c,
                                "pause",
                                "Processing error. Resume to retry.",
                                "warning",
                            )
                            save(q, c)
        except Exception:
            time.sleep(2)


@asynccontextmanager
async def lifespan(app):
    global pool
    if os.getenv("RENDER") and not url:
        raise RuntimeError("Persistent database required")
    migrate()
    pool = ProcessPool(
        max_workers=1, max_tasks=14, context=multiprocessing.get_context("spawn")
    )
    stop = threading.Event()
    thread = threading.Thread(target=worker, args=(stop,), daemon=True)
    thread.start()
    yield
    stop.set()
    wake.set()
    thread.join(2)
    pool.stop()
    pool.join()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/web", StaticFiles(directory="web"))
limits = Counter()


@app.middleware("http")
async def session(req: Request, next):
    sid = req.cookies.get("relay", "")
    fresh = not re.fullmatch(r"[\w-]{43}", sid)
    if fresh:
        sid = token()
    req.state.owner = digest(sid)
    if len(limits) > 5000:
        for old in list(limits):
            if old[1] < int(time.time() / 60):
                del limits[old]
    if req.method != "GET":
        if req.headers.get("x-relay") != "1" or req.headers.get(
            "sec-fetch-site", "same-origin"
        ) not in ("same-origin", "none"):
            return JSONResponse({"detail": "Invalid origin"}, 403)
        if (
            not req.headers.get("content-length", "0").isdigit()
            or int(req.headers.get("content-length", "0")) > 5300000
            or "transfer-encoding" in req.headers
        ):
            return JSONResponse({"detail": "Upload limit is 5 MB"}, 413)
        k = (req.client.host, int(time.time() / 60))
        limits[k] += 1
        if limits[k] > 90:
            return JSONResponse({"detail": "Slow down and retry in a minute"}, 429)
    try:
        res = await next(req)
    except Exception:
        return JSONResponse({"detail": "Operation failed. Refresh and retry."}, 500)
    if fresh and req.url.path in ("/", "/api/cases", "/api/sample", "/api/forms"):
        res.set_cookie(
            "relay",
            sid,
            max_age=604800,
            httponly=True,
            samesite="lax",
            secure=bool(os.getenv("RENDER") or req.url.scheme == "https"),
        )
    res.headers.update(
        {
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'self'; base-uri 'none'",
        }
    )
    return res


@app.exception_handler(RequestValidationError)
async def invalid(req, e):
    return JSONResponse({"detail": "Check required fields and checklist lengths."}, 422)


@app.get("/")
def home():
    return FileResponse("web/index.html")


@app.get("/health")
def health():
    with db() as q:
        return {"ok": q("SELECT 1").fetchone()[0] == 1}


class Case(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=50)
    reference: str = Field(default="", max_length=50)
    date: str = Field(default="", pattern=r"^(\d{4}-\d\d-\d\d)?$")
    recipient: str = Field(default="", max_length=120)
    requirements: list[str] = Field(min_length=1, max_length=12)
    optional: list[int] = Field(default_factory=list, max_length=11)


def validate_list(c):
    rs = c["requirements"]
    check(
        all(1 <= len(r) <= 90 and norm(r) for r in rs)
        and len(set(map(norm, rs))) == len(rs)
        and set(c["optional"]) < set(range(len(rs))),
        "Use distinct items and at least one required document.",
        422,
    )


def create(owner, model, judge=False, standalone=False):
    c = model.model_dump()
    if standalone:
        c["requirements"] = []
    else:
        validate_list(c)
    c.update(
        id=token(),
        version=0,
        sample=judge,
        links={},
        events=[],
        docs=[],
        score=0,
        status="Processing",
        rows=[],
    )
    with db() as q:
        check(
            q("SELECT count(*) FROM cases WHERE owner=?", owner).fetchone()[0] < 10,
            "Delete an old case first",
            429,
        )
        check(
            q("SELECT COUNT(*) FROM cases").fetchone()[0] < 400,
            "Workspace capacity reached",
            503,
        )
        q("INSERT INTO cases VALUES(?,?,?,?)", c["id"], owner, 0, "{}")
        event(
            c,
            "retrieve_requirements",
            f"Loaded {len(c['requirements'])} confirmed requirements",
        )
        if standalone:
            c["status"] = "Form workspace"
        if judge:
            for i, k in enumerate(REQ[:3]):
                add(q, c, k + ".pdf", sample(k, i == 1))
        save(q, c)
    return c


@app.get("/api/cases")
def cases(req: Request):
    with db() as q:
        return [
            {
                k: c[k]
                for k in (
                    "id",
                    "title",
                    "category",
                    "version",
                    "score",
                    "status",
                    "sample",
                    "rows",
                )
            }
            | {"last": c["events"][-1]}
            for (b,) in q(
                "SELECT body FROM cases WHERE owner=? ORDER BY updated DESC",
                req.state.owner,
            )
            for c in [json.loads(b)]
        ]


@app.post("/api/cases")
def new(req: Request, m: Case):
    return create(req.state.owner, m)


@app.post("/api/sample")
def demo(req: Request):
    checklist = pool.schedule(
        read, args=(sample("Example checklist"),), timeout=30
    ).result()[0]
    confirmed = [s for s in checklist["pages"][0]["text"].splitlines() if s in REQ]
    check(confirmed == REQ, "Could not read sample checklist", 503)
    return create(
        req.state.owner,
        Case(
            title="Home office reimbursement",
            category="Employee expenses",
            reference="MK-2048",
            date="2026-12-12",
            requirements=confirmed,
            recipient="Studio accounts",
        ),
        True,
    )


@app.get("/example/{which}")
def example(which: Literal["wrong", "right", "fix", "list"]):
    kind = {
        "wrong": "Travel itinerary",
        "right": REQ[3],
        "fix": REQ[1],
        "list": "Example checklist",
    }[which]
    return Response(
        sample(kind),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{kind}.pdf"'},
    )


@app.post("/api/import")
def checklist(file: UploadFile):
    raw = file.file.read()
    validate(file.filename, raw)
    try:
        return [
            s.strip()
            for pg in pool.schedule(read, args=(raw,), timeout=55).result()[0]["pages"]
            for s in pg["text"].splitlines()
            if s.strip()
        ][:30]
    except Exception:
        raise HTTPException(422, "Could not read the checklist")


@app.get("/api/c/{cid}")
def case(req: Request, cid: str):
    with db() as q:
        return get(q, cid, req.state.owner)


@app.get("/api/c/{cid}/events")
def stream(req: Request, cid: str, version: int):
    def events():
        last = version
        for _ in range(75):
            with db() as q:
                try:
                    c = get(q, cid, req.state.owner)
                except HTTPException:
                    return
            if last != c["version"]:
                last = c["version"]
                yield f"data: {last}\n\n"
            time.sleep(0.45 if c["status"] in ("Processing", "Assembling") else 2)
        yield "retry: 1500\n\n"

    with db() as q:
        get(q, cid, req.state.owner)
    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@app.get("/api/c/{cid}/file/{key}")
def preview(req: Request, cid: str, key: str):
    with db() as q:
        c = get(q, cid, req.state.owner)
        if key in ("package", "download"):
            check(
                c["status"] == "Approved"
                or key == "package"
                and c["status"] == "Ready for review"
            )
            return Response(
                blob(q, c, cid),
                media_type="application/pdf",
                headers={
                    "Content-Disposition": (
                        "inline" if key == "package" else "attachment"
                    )
                    + '; filename="ProofSaathi.pdf"'
                },
            )
        check(
            any(
                key == d["id"] + str(i)
                for d in c["docs"]
                for i in range(len(d.get("pages", [])))
            )
        )
        return Response(blob(q, c, key), media_type="image/jpeg")


@app.post("/api/c/{cid}/upload")
def upload(req: Request, cid: str, file: UploadFile):
    with db() as q:
        c = get(q, cid, req.state.owner)
        add(q, c, file.filename, file.file.read())
        save(q, c)
        return c


@app.delete("/api/c/{cid}")
def delete(req: Request, cid: str):
    with db() as q:
        get(q, cid, req.state.owner)
        q("DELETE FROM files WHERE cid=?", cid)
        q("DELETE FROM cases WHERE id=?", cid)
        return True


class Action(BaseModel):
    op: Literal["request", "revoke", "pause", "resume", "approve", "followup"]
    version: int
    index: int = Field(default=0, ge=0, lt=12)
    recipient: str = Field(default="", max_length=120)
    hindi: bool = False


@app.post("/api/c/{cid}/act")
def action(req: Request, cid: str, a: Action):
    with db() as q:
        c = get(q, cid, req.state.owner)
        check(c["version"] == a.version, "Case changed. Refresh and retry.", 409)
        i = a.index
        k = str(i)
        state = c["status"]
        if a.op == "followup":
            link = c["links"].get(k)
            check(link and not link.get("closed") and link["expires"] > time.time())
            link["message"] = (
                (
                    "अनुस्मारक: कृपया पूरी प्रति अपलोड करें। "
                    if a.hindi
                    else "Reminder: please upload a complete copy of "
                )
                + c["requirements"][i]
                + (
                    ". Check the document title and include all labeled fields."
                    if not a.hindi
                    else ""
                )
            )
            event(
                c,
                "draft_followup_message",
                "Prepared reminder for " + c["requirements"][i],
            )
        elif a.op == "pause":
            check(state in ("Processing", "Assembling"))
            c["status"] = "Paused"
        elif a.op == "resume":
            check(state == "Paused")
            c["status"] = "Processing"
        elif a.op == "approve":
            check(state == "Ready for review" and c["score"] == 100)
            c["status"] = "Approved"
            event(c, "human_review", "Owner approved the package for download")
            original = blob(q, c, cid)
            put(
                q,
                c,
                cid,
                pool.schedule(
                    stamp, args=(original, c["events"][-1]["at"]), timeout=20
                ).result(),
            )
        elif a.op == "revoke":
            check(k in c["links"])
            del c["links"][k]
        else:
            check(
                state in ("Needs attention", "Ready for review")
                and i < len(c["rows"])
                and c["rows"][i]["state"] != "Verified"
                and a.recipient.strip()
            )
            item = c["requirements"][i]
            msg = (
                f"कृपया {item} की स्पष्ट और पूरी प्रति इस निजी लिंक पर 24 घंटे में अपलोड करें।"
                if a.hindi
                else f"Please upload a clear, complete copy of {item} using this private link within 24 hours."
            )
            if c["reference"]:
                msg += (
                    " संदर्भ शामिल करें।" if a.hindi else " Include the shared reference."
                )
            if c["date"]:
                msg += (
                    " सेवा तिथि शामिल करें।" if a.hindi else " Include the service date."
                )
            if item == "Payment receipt":
                msg += " राशि शामिल करें।" if a.hindi else " Include the amount paid."
            c["links"][k] = dict(
                secret=token(),
                expires=int(time.time()) + 86400,
                recipient=a.recipient,
                message=msg,
                tries=0,
                result="Awaiting upload",
            )
            event(c, "generate_secure_upload_link", "24-hour upload only · " + item)
        event(c, a.op, "Owner confirmed · " + a.op)
        save(q, c)
        return c


def access(c, i, s):
    link = c["links"].get(str(i))
    check(
        link
        and secrets.compare_digest(link["secret"].encode(), s.encode())
        and link["expires"] > time.time(),
        "Link expired or revoked",
        410,
    )
    return link


@app.get("/api/drop/{cid}/{i}")
def portal(req: Request, cid: str, i: int):
    with db() as q:
        c = get(q, cid)
        l = access(c, i, req.headers.get("x-link", ""))
        return dict(
            item=c["requirements"][i],
            result=l["result"],
            closed=l.get("closed", False),
            sample=c["sample"],
            pending=bool(l.get("pending")),
            expires=l["expires"],
        )


@app.post("/api/drop/{cid}/{i}")
def fulfill(req: Request, cid: str, i: int, file: UploadFile):
    with db() as q:
        c = get(q, cid)
        l = access(c, i, req.headers.get("x-link", ""))
        check(
            not l.get("closed")
            and not l.get("pending")
            and l["tries"] < 5
            and c["status"] != "Paused",
            "Uploads closed or processing",
            409,
        )
        add(q, c, file.filename, file.file.read(), i)
        l.update(
            pending=c["docs"][-1]["id"],
            tries=l["tries"] + 1,
            result="Checking replacement…",
        )
        save(q, c)
        return True


class Checklist(BaseModel):
    requirements: list[str] = Field(min_length=1, max_length=12)
    optional: list[int] = Field(max_length=11)
    version: int


@app.post("/api/c/{cid}/checklist")
def edit_requirements(req: Request, cid: str, m: Checklist, preview: bool = False):
    validate_list(m.model_dump())
    with db() as q:
        c = get(q, cid, req.state.owner)
        check(
            c["version"] == m.version
            and c["status"] not in ("Processing", "Assembling"),
            "Wait for the latest analysis",
            409,
        )
        # Keep scoped evidence confined to the original requirement even when reordered.
        for doc in c["docs"]:
            if doc["scope"] is not None:
                label = doc.get("scopeLabel") or c["requirements"][doc["scope"]]
                doc["scopeLabel"] = label
                doc["scope"] = (
                    m.requirements.index(label) if label in m.requirements else -1
                )
        if preview:
            draft = {**c, "requirements": m.requirements, "optional": m.optional}
            rows = verify(draft)
            return {
                "before": c["score"],
                "after": readiness(rows, m.optional),
                "rows": [
                    {
                        **row,
                        "added": row["label"] not in c["requirements"],
                        "optional": i in m.optional,
                        "source": next(
                            (d["name"] for d in c["docs"] if d["id"] == row["doc"]),
                            None,
                        ),
                    }
                    for i, row in enumerate(rows)
                ],
                "removed": [r for r in c["requirements"] if r not in m.requirements],
                "links": sum(
                    not l.get("closed") and l["expires"] > time.time()
                    for l in c["links"].values()
                ),
            }
        c.update(
            requirements=m.requirements,
            optional=m.optional,
            links={},
            status="Processing",
            score=0,
            rows=[],
        )
        q("DELETE FROM files WHERE cid=? AND id=?", cid, cid)
        event(
            c,
            "update_checklist",
            "Owner confirmed revised checklist. Prior links revoked.",
        )
        save(q, c)
        return c


@app.delete("/api/c/{cid}/docs/{did}")
def remove_document(req: Request, cid: str, did: str):
    with db() as q:
        c = get(q, cid, req.state.owner)
        d = next((d for d in c["docs"] if d["id"] == did), None)
        check(
            d and c["status"] not in ("Processing", "Assembling"),
            "Wait for processing or refresh.",
            409,
        )
        for key in [did, cid] + [did + str(n) for n in range(len(d.get("pages", [])))]:
            q("DELETE FROM files WHERE cid=? AND id=?", cid, key)
        c["docs"].remove(d)
        if did in (c.get("form", {}).get("selected") or []):
            c["form"]["selected"].remove(did)
        c.update(status="Processing", score=0, rows=[], links={})
        event(
            c,
            "remove_document",
            "Removed evidence and revoked links. Earlier audit entries retained.",
        )
        save(q, c)
        return c


# Original bytes, verified output and field decisions share the existing case transaction.
def form_tool(fn, *args):
    try:
        return pool.schedule(fn, args=args, timeout=75).result()
    except Exception:
        raise HTTPException(
            422,
            "Could not process this layout. Use a clear blank PDF or image without scripts, links, passwords or prefilled fields.",
        )


def process_form(c):
    cid = c["id"]
    form = c["form"]
    with db() as q:
        if get(q, cid)["version"] != c["version"]:
            return
        raw = blob(q, c, cid + ":original")
    try:
        forms.map_fields(c)
        event(
            c,
            "search_supporting_documents",
            f"{len(forms.search_supporting_documents(c))} readable sources in scope",
        )
        event(
            c,
            "map_evidence_to_field",
            f"{sum(bool(f['value']) for f in form['fields'])} values mapped or confirmed",
        )
        event(
            c, "validate_field_value", f"{len(form['pending'])} fields need attention"
        )
        with db() as q:
            if get(q, cid)["version"] != c["version"]:
                return
            save(q, c)
        result, bad, retries = form_tool(forms.export_completed_form, raw, form)
        if retries:
            event(
                c,
                "replan",
                "Retried with smaller type. Unsafe values are withheld.",
                "warning",
            )
        for f in form["fields"]:
            if f["id"] in bad:
                f.update(state="Check layout", withheld=f["value"], value="")
            else:
                f.pop("withheld", None)
        form.update(
            pending=forms.request_missing_information(form), queued=False, error=""
        )
        event(
            c,
            "verify_filled_form",
            f"{form['pages']} pages rendered and checked · {len(bad)} withheld",
        )
        if form["pending"]:
            event(
                c,
                "request_missing_information",
                f"{len(form['pending'])} fields require review",
                "warning",
            )
    except Exception:
        result = None
        form.update(
            error="Rendering failed. Review the original and retry.",
            queued=False,
            approved=False,
        )
        event(
            c,
            "form_paused",
            "Form verification failed. Retry or replace the form.",
            "warning",
        )
    with db() as q:
        if get(q, cid)["version"] != c["version"]:
            return
        if result:
            put(q, c, cid + ":output", result)
        save(q, c)


@app.post("/api/forms")
def new_form(req: Request):
    return create(
        req.state.owner,
        Case(title="Smart Form Filling", category="Paperwork", requirements=["Form"]),
        standalone=True,
    )


@app.get("/samples/{which}")
def form_sample(which: Literal["blank", "staff", "claim"]):
    return Response(
        forms.example(which),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{which}.pdf"'},
    )


@app.post("/api/c/{cid}/form")
def attach_form(req: Request, cid: str, file: UploadFile, version: int):
    with db() as q:
        c = get(q, cid, req.state.owner)
        check(
            c["version"] == version and not c.get("form"),
            "Refresh this case or remove the existing form first.",
            409,
        )
        if url:
            check(
                q("SELECT pg_database_size(current_database())").fetchone()[0]
                < 810000000,
                "Storage capacity reached",
                503,
            )
    raw = file.file.read()
    name = validate(file.filename, raw)
    form = form_tool(forms.analyze_form_layout, raw)
    form.update(name=name, queued=True, pending=[], error="")
    with db() as q:
        c = get(q, cid, req.state.owner)
        check(
            c["version"] == version, "Case changed. Retry after document analysis.", 409
        )
        c["form"] = form
        if not c["requirements"]:
            c["title"] = name[:80]
        put(q, c, cid + ":original", raw)
        event(c, "analyze_form_layout", f"{form['pages']} pages inspected")
        event(c, "detect_form_fields", f"{len(form['fields'])} fields located")
        save(q, c)
        return c


@app.delete("/api/c/{cid}/form")
def remove_form(req: Request, cid: str, version: int):
    with db() as q:
        c = get(q, cid, req.state.owner)
        check(c["version"] == version and c.get("form"), "Refresh and retry", 409)
        c.pop("form")
        q(
            "DELETE FROM files WHERE cid=? AND id IN (?,?)",
            cid,
            cid + ":original",
            cid + ":output",
        )
        event(c, "remove_form", "Deleted original, output and field decisions")
        save(q, c)
        return c


@app.post("/api/c/{cid}/review")
def review_form(req: Request, cid: str, m: forms.Review):
    with db() as q:
        c = get(q, cid, req.state.owner)
        form = c.get("form")
        check(
            form
            and c["version"] == m.version
            and not form["queued"]
            and c["status"] != "Paused",
            "Wait for the current analysis and refresh.",
            409,
        )
        if m.approve:
            check(
                not m.changes
                and m.selected is None
                and not form["pending"]
                and not form["error"]
                and (not c["requirements"] or c["score"] == 100),
                "Resolve outstanding fields and document requirements first.",
                409,
            )
            form["approved"] = True
            event(
                c,
                "approve_form",
                "Owner reviewed the form. Complete signatures by hand.",
            )
        else:
            if m.selected is not None:
                check(
                    set(m.selected)
                    <= {d["id"] for d in c["docs"] if d.get("scope") is None}
                )
                form["selected"] = m.selected
            fields = {f["id"]: f for f in form["fields"]}
            for key, edit in m.changes.items():
                f = fields.get(key)
                check(f and f["kind"] != "human", "Reserved or unknown field", 422)
                if edit is None:
                    form["edits"].pop(key, None)
                else:
                    if edit.box:
                        check(
                            not f["native"]
                            and not f["cells"]
                            and forms.valid_box(edit.box),
                            "Choose a box inside this page",
                            422,
                        )
                        for other in fields.values():
                            if other["page"] != f["page"] or other["id"] == key:
                                continue
                            x, y, w, h = edit.box
                            a, b, d, e = other["box"]
                            check(
                                x + w <= a or a + d <= x or y + h <= b or b + e <= y,
                                "Overlapping fields. Move this box.",
                                422,
                            )
                    if edit.value:
                        v = forms.validate_field_value(f, edit.value.strip(), True)
                        check(v, "Check the value, length and requested format.", 422)
                        edit.value = v
                    form["edits"][key] = edit.model_dump(mode="json")
                form["audit"].append(
                    dict(id=key, decision=form["edits"].get(key), at=int(time.time()))
                )
            form["audit"] = form["audit"][-200:]
            groups = [
                f["group"]
                for f in fields.values()
                if f["group"] and form["edits"].get(f["id"], {}).get("value")
            ]
            check(
                len(set(groups)) == len(groups),
                "Choose one option per radio group.",
                422,
            )
            form.update(approved=False, queued=True)
            event(
                c,
                "replan_form",
                f"{len(m.changes)} owner edits · checking selected sources and output",
            )
            q("DELETE FROM files WHERE cid=? AND id=?", cid, cid + ":output")
        save(q, c)
        return c


@app.get("/api/c/{cid}/form/{kind}")
def form_download(
    req: Request,
    cid: str,
    kind: Literal[
        "original",
        "before",
        "after",
        "png",
        "jpeg",
        "pdf",
        "package",
        "report",
        "missing",
    ],
    page: int = 0,
):
    with db() as q:
        c = get(q, cid, req.state.owner)
        form = c.get("form")
        check(form and 0 <= page < form["pages"], "Form or page unavailable", 404)
        original = kind in ("original", "before")
        if not original:
            check(
                not form["queued"] and not form["error"], "Wait for verification.", 409
            )
        prefix = "reviewed" if form["approved"] else "partial-unreviewed"
        if kind in ("report", "missing"):
            rows = [
                f
                for f in form["fields"]
                if kind == "report" or f["label"] in form["pending"]
            ]
            return JSONResponse(
                dict(
                    approved=form["approved"],
                    fields=rows,
                    documents=c["rows"],
                    audit=form["audit"] if kind == "report" else [],
                ),
                headers={
                    "Content-Disposition": f'attachment; filename="{prefix}-{kind}.json"'
                },
            )
        data = blob(q, c, cid + (":original" if original else ":output"))
        if kind == "package":
            check(form["approved"], "Review the form before combining documents.", 409)
            docs = forms.search_supporting_documents(c)
            check(
                0 < sum(len(d["pages"]) for d in docs) <= 36,
                "Select between 1 and 36 supporting pages.",
                422,
            )
            images = [
                blob(q, c, d["id"] + str(i))
                for d in docs
                for i in range(len(d["pages"]))
            ]
    ext = "pdf"
    if kind == "package":
        check(sum(map(len, images)) <= 20000000, "Select fewer evidence pages", 422)
        data = form_tool(forms.combined, data, images)
    if kind in ("png", "jpeg", "before", "after"):
        ext = "jpeg" if kind == "jpeg" else "png"
        data = form_tool(forms.render_form_preview, data, page, ext.upper())
    if kind == "original":
        ext = form["name"].split(".")[-1].lower()
        prefix = "blank"
    headers = (
        {}
        if kind in ("before", "after")
        else {"Content-Disposition": f'attachment; filename="{prefix}-{kind}.{ext}"'}
    )
    return Response(
        data,
        media_type="application/octet-stream"
        if kind == "original"
        else "application/pdf"
        if ext == "pdf"
        else "image/" + ext,
        headers=headers,
    )
