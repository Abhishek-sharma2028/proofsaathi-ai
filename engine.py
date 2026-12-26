"""Untrusted document parsing and bounded evidence planner."""

import io, re, textwrap, os
from functools import lru_cache
from PIL import Image, ImageOps
from reportlab.pdfgen.canvas import Canvas
import pypdfium2 as pdf
from pydantic import BaseModel, Field

Image.MAX_IMAGE_PIXELS = 16000000
TYPES = {
    "Employee identification": [
        "Employee identification",
        "Employee ID card",
        "Staff identity record",
        "Employee badge",
    ],
    "Application form": [
        "Application form",
        "Reimbursement application",
        "Employee claim form",
        "Expense claim application",
    ],
    "Itemized invoice": ["Itemized invoice", "Tax invoice", "Itemised bill", "Invoice"],
    "Payment receipt": [
        "Payment receipt",
        "Proof of payment",
        "Paid receipt",
        "Receipt",
    ],
    "Travel itinerary": [
        "Travel itinerary",
        "Travel booking",
        "Trip schedule",
        "Flight itinerary",
    ],
    "Bank statement": ["Bank statement", "Account statement", "Statement of account"],
}
REQ = list(TYPES)[:4]


@lru_cache
def classifier():
    import json

    with open("model.json") as f:
        return json.load(f)


def classify(title: str) -> str:
    from collections import Counter
    from math import sqrt

    labels, bias, weights = classifier()
    grams = Counter()
    for word in title.lower().split():
        padded = " " + word + " "
        for size in range(3, 6):
            grams.update(padded[j : j + size] for j in range(len(padded) - size + 1))
    features = {k: n * weights[k][0] for k, n in grams.items() if k in weights}
    length = sqrt(sum(n * n for n in features.values())) or 1
    scores = [
        b + sum(weights[k][i + 1] * n / length for k, n in features.items())
        for i, b in enumerate(bias)
    ]
    return labels[scores.index(max(scores))] if max(scores) > 0.04 else "Unrecognized"


class Page(BaseModel):
    text: str = Field(max_length=8000)
    method: str
    fields: dict[str, str]
    confidence: float | None = None


def extract(text: str, method="PDF", confidence=None) -> Page:
    fields = {}
    for line in text.splitlines():
        m = re.fullmatch(
            r"(?i)\s*(Employee name|Full name|Applicant name|Name|Reference(?: number)?|Service date|Date|Amount|Signature|Total|Paid|Signed by)\s*[:：]\s*(.{1,100})",
            line,
        )
        if m:
            key = (
                m[1]
                .lower()
                .replace("employee ", "")
                .replace("full ", "")
                .replace("applicant ", "")
                .replace(" number", "")
                .replace("service ", "")
            )
            fields[key] = m[2].strip()
    return Page(text=text[:8000], fields=fields, method=method, confidence=confidence)


def images(raw: bytes):
    if raw.startswith(b"%PDF-"):
        with pdf.PdfDocument(raw) as src:
            if not 1 <= len(src) <= 12:
                raise ValueError()
            for p in src:
                try:
                    size = max(p.get_size())
                    if not 1 < size < 10000:
                        raise ValueError()
                    yield (
                        p.render(scale=min(2, 1800 / size)).to_pil().convert("RGB"),
                        p.get_textpage().get_text_bounded(),
                    )
                finally:
                    p.close()
    else:
        im = Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"])
        if im.width * im.height > 16000000:
            raise ValueError()
        im = ImageOps.exif_transpose(im)
        im.thumbnail((1800, 1800))
        yield im.convert("RGB"), ""


@lru_cache
def reader():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def scan_gray(im):
    """Reduce uneven lighting and screen texture without moving page coordinates."""
    import cv2
    import numpy as np

    cv2.setNumThreads(1)
    gray = np.asarray(im.convert("L"))
    background = cv2.GaussianBlur(gray, (0, 0), 12)
    return cv2.divide(gray, np.maximum(background, 1), scale=240)


def bilingual_lines(im):
    """Local Hindi and English OCR with boxes in the source image frame."""
    from tesserocr import PyTessBaseAPI, PSM, RIL, OEM

    with PyTessBaseAPI(
        path="./tessdata", lang="eng+hin", oem=OEM.LSTM_ONLY, psm=PSM.SPARSE_TEXT
    ) as api:
        normalized = scan_gray(im)
        api.SetImage(
            Image.fromarray(normalized).point(
                lambda v: max(0, min(255, round(v * 1.3 - 66)))
            )
        )
        api.Recognize()
        it = api.GetIterator()
        rows = []
        if it:
            while True:
                box = it.BoundingBox(RIL.TEXTLINE)
                if box:
                    text = (it.GetUTF8Text(RIL.TEXTLINE) or "").strip()
                    if text:
                        rows.append((text, *box, it.Confidence(RIL.TEXTLINE) / 100))
                if not it.Next(RIL.TEXTLINE):
                    break
        return rows


def read(raw: bytes):
    pages = []
    previews = []
    for im, t in images(raw):
        if len(t.strip()) < 12:
            if os.getenv("PROOFSAATHI_OCR") == "rapid":
                import numpy as np

                rows, _ = reader()(np.array(im)[:, :, ::-1].copy())
                rows = rows or []
            else:
                rows = [(None, row[0], row[-1]) for row in bilingual_lines(im)]
            pg = extract(
                "\n".join(r[1] for r in rows),
                "OCR",
                round(sum(r[2] for r in rows) / max(1, len(rows)), 3),
            )
        else:
            pg = extract(t)
        pages.append(pg.model_dump())
        out = io.BytesIO()
        im.save(out, "JPEG", quality=90)
        previews.append(out.getvalue())
    title = next((s.strip() for s in pages[0]["text"].splitlines() if s.strip()), "")
    return dict(title=title[:120], kind=classify(title[:120]), pages=pages), previews


def norm(s):
    return " ".join(re.findall(r"\w+", s.casefold()))


def matches(doc, req):
    base = re.split(r"(?i)\s*[(,]?\s*(?:signed|signature required)\b", req)[0].strip()
    return bool(
        base
        and (
            norm(doc["title"]) == norm(base)
            or (
                doc["kind"] != "Unrecognized"
                and doc["kind"] == classify(base)
                and norm(base) in [norm(x) for x in TYPES[doc["kind"]]]
            )
        )
    )


def verify(c: dict) -> list[dict]:
    expected = {
        k: v for k, v in [("reference", c["reference"]), ("date", c["date"])] if v
    }
    result = []
    used = set()
    for i, req in enumerate(c["requirements"]):
        candidates = [
            d
            for d in reversed(c["docs"])
            if d.get("pages")
            and d.get("scope") in (None, i)
            and matches(d, req)
            and d["id"] not in used
        ]
        row = dict(
            label=req,
            state="Missing",
            reason="No matching document. Request " + req,
            doc=None,
        )
        for d in candidates:
            problems = []
            conflicts = []
            values = dict(expected)
            if any(
                len(p["text"].strip()) < 12
                or p["method"] == "OCR"
                and p["confidence"] < 0.85
                for p in d["pages"]
            ):
                problems.append("Rescan unclear pages")
            fields = {}
            for n, p in enumerate(d["pages"], 1):
                for k, v in p["fields"].items():
                    fields[k] = v
                    if k in ("name", "date", "reference"):
                        if k in values and norm(values[k]) != norm(v):
                            conflicts.append(
                                f"{k.title()} on p. {n}: {v} differs from {values[k]}"
                            )
                        values[k] = v
            if not fields:
                problems.append("Provide a completed copy with labeled fields")
            if c["reference"] and not fields.get("reference"):
                problems.append("Include reference")
            if c["date"] and not fields.get("date"):
                problems.append("Include service date")
            if re.search("signed|signature", req, re.I) and norm(
                fields.get("signature", fields.get("signed by", ""))
            ) in ("", "no", "missing", "unsigned", "blank"):
                problems.append("Confirm signature with a signed copy")
            if d["kind"] == "Payment receipt" and not any(
                re.search(r"\d", fields.get(k, "")) for k in ["amount", "total", "paid"]
            ):
                problems.append("Include payment amount")
            state = "Conflict" if conflicts else "Review" if problems else "Verified"
            if row["doc"] is None or state == "Verified":
                row.update(
                    state=state,
                    doc=d["id"],
                    reason=" · ".join(conflicts + problems)
                    or "Title and available fields agree · p. 1",
                )
            if state == "Verified":
                expected = values
                used.add(d["id"])
                break
        result.append(row)
    return result


def readiness(rows, optional):
    mandatory = [r for i, r in enumerate(rows) if i not in optional]
    return (
        100 * sum(r["state"] == "Verified" for r in mandatory) // max(1, len(mandatory))
    )


def sample(kind: str, typo=False):
    out = io.BytesIO()
    p = Canvas(out, pagesize=(595, 842), invariant=1)
    p.setFillColorRGB(0.03, 0.26, 0.25)
    p.setFont("Helvetica-Bold", 26)
    p.drawString(45, 755, kind)
    p.setFont("Helvetica", 13)
    p.drawString(45, 710, "SAMPLE ONLY   /   FICTIONAL   /   MOSS & KITE STUDIO")
    lines = (
        REQ
        if kind == "Example checklist"
        else [
            "Name: " + ("Mira Rao" if not typo else "Meera Rao"),
            "Reference: MK-2048",
            "Service date: 2026-12-12",
            "Department: Design",
            "Purpose: Home office equipment",
            "Amount: INR 2900",
        ]
    )
    for i, s in enumerate(lines):
        p.drawString(45, 640 - 45 * i, s)
    p.drawString(45, 70, "Training material only. No legal or financial value.")
    p.save()
    return out.getvalue()


INK = "#142E35"
TEAL = "#006F5E"
MUTED = "#476268"
LIGHT = "#E5F5EF"
LINE = "#D9E6E1"


def _label(p, x, y, s, size=11, bold=False, color=INK, right=False):
    p.setFillColor(color)
    p.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (p.drawRightString if right else p.drawString)(x, y, str(s))


def _fit(s, width, size=11):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    text = " ".join(str(s).split())
    if stringWidth(text, "Helvetica-Bold", size) <= width:
        return text
    while text and stringWidth(text + "...", "Helvetica-Bold", size) > width:
        text = text[:-1]
    return text + "..."


def _rule(p, y):
    p.setStrokeColor(LINE)
    p.line(44, y, 551, y)


def _frame(p, section, number=None, sample=False):
    _label(p, 44, 789, "ProofSaathi", 17, True)
    _label(p, 144, 789, "AI", 17, True, TEAL)
    _label(p, 551, 791, section, 10, True, TEAL, True)
    _rule(p, 770)
    _rule(p, 54)
    _label(
        p,
        44,
        32,
        "Fictional example  /  For demonstration only"
        if sample
        else "Private  /  For the case owner",
        10,
        False,
        MUTED,
    )
    _label(
        p,
        551,
        32,
        "Page " + str(number) if number else "Review record",
        10,
        True,
        MUTED,
        True,
    )


def _date(s):
    from datetime import datetime

    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return s or "Not provided"


def _amount(s):
    if re.fullmatch(r"INR \d+", s):
        return f"INR {int(s[4:]):,}"
    return s or "Not provided"


def _history(c):
    """Group repeated checks and record decisions without backend tool names."""
    seen = set()
    for e in c["events"]:
        k, s = e["tool"], e["text"]
        if k == "compare_evidence":
            msg = "Checklist progress: " + s.split(" ")[0] + " complete."
        elif k == "create_resolution_task" or k == "replan":
            parts = s.split(" · ")
            if len(parts) > 2 and parts[1].startswith("Received "):
                msg = parts[1] + ". Still needed: " + parts[0] + "."
            elif "No matching document" in s:
                msg = "Missing document: " + parts[0] + "."
            else:
                msg = s.replace(" · ", ": ").replace("p. 1:", "page 1:")
        elif k == "generate_secure_upload_link":
            msg = "Created a private upload link for " + s.split(" · ")[-1] + "."
        elif k == "validate_replacement":
            if "insufficient" in s:
                continue
            msg = "The replacement matched the request."
        elif k == "classify_document":
            kind = s.split(" · ")[0].lower()
            msg = "Checked " + kind + "."
            if msg in seen:
                msg = "Checked another copy of the " + kind + "."
        elif k in (
            "remove_document",
            "update_checklist",
            "generate_bundle",
            "request_rescan",
            "detect_duplicates",
            "retry",
            "pause",
            "resume",
            "revoke",
            "draft_followup_message",
        ):
            msg = s
        else:
            continue
        if msg not in seen:
            seen.add(msg)
            yield e["at"], msg


def bundle(c: dict, previews: dict) -> bytes:
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.utils import simpleSplit

    out = io.BytesIO()
    p = Canvas(out, pagesize=(595, 842))
    p.setTitle("ProofSaathi AI - " + c["title"])
    p.setAuthor("ProofSaathi AI")
    docs = {d["id"]: d for d in c["docs"]}
    rows = c["rows"]
    selected = [
        docs[r["doc"]]
        for r in rows
        if r["doc"] in previews and r["state"] == "Verified"
    ]

    def common(keys):
        values = {
            v
            for d in selected
            for pg in d["pages"]
            for k, v in pg["fields"].items()
            if k in keys and v
        }
        return (
            next(iter(values))
            if len(values) == 1
            else "See documents"
            if values
            else ""
        )

    history = [[]]
    y = 650
    for at, msg in _history(c):
        lines = simpleSplit(msg, "Helvetica", 11, 380)
        for offset in range(0, len(lines), 22):
            chunk = lines[offset : offset + 22]
            h = 18 * len(chunk) + 17
            if y - h < 70:
                history.append([])
                y = 650
            history[-1].append((y, at, chunk))
            y -= h
    chunks = [rows[:4]] + [rows[i : i + 7] for i in range(4, len(rows), 7)]
    page = len(chunks) + len(history) + 1
    required = len(rows) - len(c["optional"])
    resolved = []
    for e in c["events"]:
        msg = e["text"]
        if "Name on p." in msg and "differs from" in msg:
            resolved.append(
                "The corrected documents now show the same name: "
                + _fit(common(["name"]), 190)
                + "."
                if common(["name"]) not in ("", "See documents")
                else "An earlier name did not match. Check the names before submitting."
            )
        if "Received Travel itinerary" in msg and msg.startswith("Payment receipt"):
            resolved.append(
                "A travel itinerary was sent instead of a receipt. The receipt is now included."
                if any(
                    r["label"] == "Payment receipt" and r["state"] == "Verified"
                    for r in rows
                )
                else "A travel itinerary could not be used as a payment receipt."
            )
    resolved = list(dict.fromkeys(resolved))
    if any(r["state"] != "Verified" for r in rows):
        resolved.insert(
            0, "Some optional items are missing or need review. See the checklist."
        )
    for n, group in enumerate(chunks):
        _frame(p, "DOCUMENT SUMMARY", n + 1, c["sample"])
        if n == 0:
            size = 25
            while size > 17 and p.stringWidth(c["title"], "Helvetica-Bold", size) > 500:
                size -= 1
            title = simpleSplit(c["title"], "Helvetica-Bold", size, 505)
            for j, s in enumerate(title[:3]):
                _label(p, 44, 728 - j * 22, s, size, True)
            y = 690 - 22 * (min(3, len(title)) - 1)
            p.setFillColor(LIGHT)
            p.roundRect(44, y - 42, 507, 56, 10, fill=1, stroke=0)
            _label(
                p,
                60,
                y - 9,
                f"{required} of {required} required documents included",
                15,
                True,
                TEAL,
            )
            _label(
                p,
                60,
                y - 28,
                "The paperwork is complete. The claim still needs a separate decision.",
                11,
                False,
                INK,
            )
            y -= 75
            for j, (label, value) in enumerate(
                [
                    ("Name", common(["name"])),
                    ("Amount shown", _amount(common(["amount", "total", "paid"]))),
                    ("Reference", c["reference"] or common(["reference"])),
                    ("Service date", _date(c["date"] or common(["date"]))),
                ]
            ):
                x = 44 + 260 * (j % 2)
                yy = y - 55 * (j // 2)
                _label(p, x, yy, label, 10, False, MUTED)
                _label(p, x, yy - 19, _fit(value or "Not provided", 240, 14), 14, True)
            y -= 116
        else:
            _label(p, 44, 720, "Document checklist continued", 22, True)
            y = 668
        _label(p, 44, y, "Document checklist", 16, True)
        _label(p, 551, y, "PDF PAGE", 9, True, MUTED, True)
        _rule(p, y - 12)
        for r in group:
            i = rows.index(r)
            ok = r["state"] == "Verified"
            count = len(previews[r["doc"]]) if ok else 0
            label = r["label"] + (" (optional)" if i in c["optional"] else "")
            lines = simpleSplit(label, "Helvetica", 11, 325)
            if len(lines) > 2 or any(
                p.stringWidth(line, "Helvetica", 11) > 325 for line in lines
            ):
                lines = textwrap.wrap(label, 29)
            y -= 33
            for j, s in enumerate(lines):
                _label(p, 44, y - 14 * j, s)
            _label(
                p,
                395,
                y,
                "Included" if ok else r["state"],
                10,
                True,
                TEAL if ok else "#965315",
            )
            if ok:
                _label(
                    p,
                    551,
                    y,
                    str(page) if count == 1 else f"{page} - {page + count - 1}",
                    11,
                    True,
                    INK,
                    True,
                )
                page += count
            y -= 14 * (len(lines) - 1)
            _rule(p, y - 12)
        if not n:
            y -= 48
            if y > 145:
                _label(
                    p,
                    44,
                    y,
                    "What changed" if resolved else "Before you submit",
                    15,
                    True,
                )
                for s in resolved or [
                    "Check the attached pages and signatures before sharing the package."
                ]:
                    y -= 22
                    if y > 87:
                        _label(p, 44, y, s, 11, False, MUTED)
            _label(
                p,
                44,
                70,
                f"Review history starts on page {len(chunks) + 1}.",
                10,
                True,
                TEAL,
            )
        p.showPage()
    for j, entries in enumerate(history):
        _frame(p, "REVIEW HISTORY", len(chunks) + 1 + j, c["sample"])
        _label(p, 44, 721, "How the documents were checked", 22, True)
        _label(
            p,
            44,
            694,
            "Key actions in time order. Repeated checks are grouped. Times are in UTC.",
            11,
            False,
            MUTED,
        )
        for y, at, lines in entries:
            _label(p, 44, y, _date(at[:10]), 9, True, TEAL)
            _label(p, 44, y - 12, at[11:], 9, False, MUTED)
            for i, s in enumerate(lines):
                _label(p, 161, y - i * 18, s, 11)
            _rule(p, y - 18 * len(lines) - 4)
        p.showPage()
    for d in selected:
        for jpg in previews[d["id"]]:
            p.drawImage(
                ImageReader(io.BytesIO(jpg)), 0, 0, 595, 842, preserveAspectRatio=True
            )
            p.showPage()
    p.save()
    return out.getvalue()


def stamp(raw: bytes, at: str) -> bytes:
    """Keep the approval separate from the original evidence."""
    out = io.BytesIO()
    page = io.BytesIO()
    p = Canvas(page, pagesize=(595, 842))
    _frame(p, "OWNER REVIEW")
    _label(p, 44, 714, "Approved for download", 25, True)
    _label(
        p,
        44,
        670,
        "The case owner reviewed this package and approved the download.",
        12,
    )
    _label(p, 44, 642, _date(at[:10]) + " at " + at[11:] + " UTC", 12, True, TEAL)
    _rule(p, 608)
    _label(p, 44, 562, "What happens next?", 16, True)
    _label(
        p,
        44,
        533,
        "Submit the paperwork through the process your organization uses.",
        12,
    )
    _label(
        p, 44, 508, "ProofSaathi has not submitted the claim or approved a payment.", 12
    )
    p.save()
    with pdf.PdfDocument(raw) as doc, pdf.PdfDocument(page.getvalue()) as record:
        doc.import_pages(record)
        doc.save(out)
    return out.getvalue()
