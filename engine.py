"""Untrusted document parsing and bounded evidence planner."""

import io, re, textwrap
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
            r"(?i)\s*(Employee name|Name|Reference(?: number)?|Service date|Date|Amount|Signature|Total|Paid|Signed by)\s*[:：]\s*(.{1,100})",
            line,
        )
        if m:
            key = (
                m[1]
                .lower()
                .replace("employee ", "")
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


def read(raw: bytes):
    pages = []
    previews = []
    for im, t in images(raw):
        if len(t.strip()) < 12:
            import numpy as np

            rows, _ = reader()(np.array(im)[:, :, ::-1].copy())
            rows = rows or []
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


def bundle(c: dict, previews: dict) -> bytes:
    out = io.BytesIO()
    p = Canvas(out, pagesize=(595, 842))
    y = 0

    def line(s, big=False):
        nonlocal y
        for part in textwrap.wrap(s, 45 if big else 91):
            if y < 60:
                if y:
                    p.showPage()
                y = 780
            p.setFillColorRGB(0.04, 0.22, 0.23)
            p.setFont("Helvetica-Bold" if big else "Helvetica", 18 if big else 10)
            p.drawString(38, y, part)
            y -= 30 if big else 17

    line("ClaimRelay AI   /   Document package", True)
    line(("FICTIONAL SAMPLE   /   " if c["sample"] else "") + c["title"], True)
    line(f"{c['category']}   {c['reference']}   {c['date']}   |   {c['status']}")
    line(
        "Administrative review only. Completeness does not establish authenticity or claim eligibility."
    )
    line("Checklist and attachment index", True)
    for i, r in enumerate(c["rows"]):
        d = next((d for d in c["docs"] if d["id"] == r["doc"]), None)
        line(
            f"{i + 1}. {r['label']} - {r['state']} "
            + (" (optional)" if i in c["optional"] else "")
        )
        line(r["reason"])
        if d and d["id"] in previews:
            line(d["name"])
            for j, pg in enumerate(d["pages"], 1):
                line(f"p.{j}: " + str(pg["fields"]))
    line("Warnings and discrepancy history", True)
    line(
        "Review source images and signatures manually. Unmatched or superseded files excluded."
    )
    for e in c["events"]:
        if e["level"] == "warning":
            line(e["text"])
    line("Activity log (UTC)", True)
    for e in c["events"]:
        line(e["at"] + " " + e["tool"] + " / " + e["text"])
    from reportlab.lib.utils import ImageReader

    for pages in previews.values():
        for jpg in pages:
            p.showPage()
            p.drawImage(
                ImageReader(io.BytesIO(jpg)), 0, 0, 595, 842, preserveAspectRatio=True
            )
    p.save()
    return out.getvalue()


def stamp(raw: bytes, at: str) -> bytes:
    """Append a review record without changing any evidence page."""
    out = io.BytesIO()
    page = io.BytesIO()
    canvas = Canvas(page, pagesize=(595, 842))
    canvas.setFont("Helvetica-Bold", 20)
    canvas.drawString(42, 756, "ClaimRelay AI   /   Review record")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(
        42, 700, "Owner approved this package for download on " + at + " UTC."
    )
    canvas.drawString(42, 670, "This is not a decision about eligibility or payment.")
    canvas.save()
    with pdf.PdfDocument(raw) as doc, pdf.PdfDocument(page.getvalue()) as record:
        doc.import_pages(record)
        doc.save(out)
    return out.getvalue()
