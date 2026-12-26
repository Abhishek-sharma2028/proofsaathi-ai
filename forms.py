"""Bounded form tools. Coordinates in normalized, displayed page space."""

import io, re, datetime
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
from PIL import Image, ImageOps, ImageChops
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    NameObject,
    TextStringObject,
    DecodedStreamObject,
    DictionaryObject,
    RectangleObject,
    NumberObject,
)
import pypdfium2 as pdf
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, shapeStr
from reportlab.lib.utils import ImageReader
from engine import reader, bilingual_lines


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    value: str | None = Field(None, max_length=180)
    box: tuple[float, float, float, float] | None = None
    align: Literal["left", "center", "right"] = "left"


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    changes: dict[str, Correction | None] = Field(default_factory=dict, max_length=100)
    selected: list[str] | None = Field(None, max_length=18)
    approve: bool = False


class FieldInfo(BaseModel):
    id: str
    label: str = Field(max_length=150)
    meaning: str
    kind: Literal["text", "date", "number", "check", "radio", "human", "cells"]
    page: int
    box: tuple[float, float, float, float]
    required: bool | None
    format: str = ""
    native: str = ""
    option: str = ""
    limit: int = 0
    cells: list = Field(default_factory=list)
    group: str = ""


groups = {
    "name": "name|applicant name|full name|name of applicant|name of the applicant|applicant full name|employee name|नाम|पूरा नाम|आवेदक का नाम",
    "dob": "date of birth|birth date|dob|जन्म तिथि|जन्मतिथि",
    "employee id": "employee id|employee code|employee number|staff id|कर्मचारी कोड",
    "address": "address|residential address|home address|पता|आवासीय पता",
    "account holder": "account holder|account holder name|bank account holder name",
    "account number": "account number|bank account number|account no",
    "phone": "mobile number|mobile|phone number|phone|contact number|मोबाइल नंबर",
    "email": "email|email address|e mail",
    "claim amount": "claim amount|amount claimed|reimbursement amount|दावा राशि",
    "claim date": "claim date|date of claim",
    "reference": "reference|reference no|reference number",
    "organization": "organization name|organisation name|employer name|company name",
    "issue date": "date of issue|issue date",
    "certificate number": "certificate number|certificate no",
    "father name": "father name|fathers name|name of father|पिता का नाम",
}


def clean(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return " ".join(
        re.sub(r"['’]", "", re.sub(r"[^a-zA-Z0-9\u0900-\u097f'’]+", " ", s))
        .lower()
        .split()
    )


aliases = {
    clean(k).replace(" ", ""): key
    for key, names in groups.items()
    for k in names.split("|")
}


def semantic(s):
    s = clean(
        re.sub(r"(?i)\boptional\b|(?i:dd[/ .-]?mm[/ .-]?yyyy|yyyy[-/]mm[-/]dd)", "", s)
    )
    return aliases.get(s.replace(" ", ""), s)


def human(s):
    return re.search(
        r"signatur|signed by|declaration|attest|photograph|photo|stamp|consent|certify|i agree|office use|official seal|हस्ताक्षर|घोषणा",
        s,
        re.I,
    )


def valid_box(b):
    x, y, w, h = b
    return (
        0 <= x < 1
        and 0 <= y < 1
        and w > 0
        and h > 0
        and x + w <= 1.00001
        and y + h <= 1.00001
    )


def field(label, page, box, **kw):
    label = label.strip(" :_-")[:150]
    key = semantic(label)
    fmt = re.search(r"dd[/ .-]?mm[/ .-]?yyyy|yyyy[-/]mm[-/]dd", label, re.I)
    kind = kw.pop(
        "kind",
        "date"
        if fmt or "date" in key or key == "dob"
        else "number"
        if "amount" in key or key in ("phone", "account number")
        else "text",
    )
    if human(label + " " + kw.get("native", "")):
        kind = "human"
    required = kw.pop(
        "required",
        True if "*" in label else False if "optional" in label.lower() else None,
    )
    return FieldInfo(
        id="",
        label=label,
        meaning=key,
        kind=kind,
        page=page,
        box=box,
        required=required,
        format=fmt[0].upper() if fmt else "YYYY-MM-DD" if kind == "date" else "",
        **kw,
    ).model_dump(mode="json")


def pdf_bytes(raw):
    if raw.startswith(b"%PDF-"):
        return raw
    with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG"]) as src:
        if src.width * src.height > 16000000:
            raise ValueError()
        im = ImageOps.exif_transpose(src).convert("RGB")
        scale = min(1, 1200 / max(im.size))
        size = (im.width * scale, im.height * scale)
        out = io.BytesIO()
        p = Canvas(out, pagesize=size)
        p.drawImage(ImageReader(im), 0, 0, *size)
        p.save()
        return out.getvalue()


def safe_pdf(data):
    r = PdfReader(io.BytesIO(data))
    if r.is_encrypted or not 1 <= len(r.pages) <= 12:
        raise ValueError()
    root = r.root_object
    if any(
        k in root for k in ("/OpenAction", "/AA", "/Names", "/Collection", "/AF")
    ) or ("/AcroForm" in root and "/XFA" in root["/AcroForm"]):
        raise ValueError()
    for p in r.pages:
        if (
            "/AA" in p
            or p.user_unit != 1
            or not 20 < min(p.cropbox.width, p.cropbox.height)
            or max(p.cropbox.width, p.cropbox.height) > 4000
        ):
            raise ValueError()
        for a in p.get("/Annots", []):
            obj = a.get_object()
            if obj.get("/Subtype") != "/Widget" or any(
                k in obj for k in ("/A", "/AA", "/RichMediaContent")
            ):
                raise ValueError()
            if "/Parent" in obj and any(
                k in obj["/Parent"] for k in ("/A", "/AA", "/Parent")
            ):
                raise ValueError()
    return r


def raster(doc, n):
    p = doc[n]
    bitmap = p.render(scale=min(3, 1650 / max(p.get_size())))
    im = bitmap.to_pil().convert("RGB")
    return p, bitmap, im


def rect(conv, coords, w, h):
    x, y, X, Y = map(float, coords)
    a, b = conv.to_bitmap(x, y)
    u, v = conv.to_bitmap(X, Y)
    return [min(a, u) / w, min(b, v) / h, abs(a - u) / w, abs(b - v) / h]


def widgets(page, n, conv, w, h):
    result = []
    for ref in page.get("/Annots", []):
        a = ref.get_object()
        data = a["/Parent"] if "/Parent" in a else a
        name = str(data.get("/T", ""))
        label = str(data.get("/TU") or name)
        ft = data.get("/FT")
        flags = int(data.get("/Ff", 0))
        if ft == "/Sig":
            label = "Signature"
        if not name or ft not in ("/Sig", "/Tx", "/Btn") or flags & 1 or flags & 65536:
            continue
        if str(data.get("/V", "")) not in ("", "/Off"):
            raise ValueError()
        opts = dict(
            native=name,
            required=bool(flags & 2 or "*" in label),
            limit=int(data.get("/MaxLen", 0)),
        )
        if ft == "/Btn":
            states = a["/AP"]["/N"].keys()
            opt = next(str(s) for s in states if s != "/Off")
            opts.update(kind="radio" if flags & 32768 else "check", option=opt)
            if flags & 32768:
                label += " · " + opt[1:]
                opts["group"] = name
        result.append(field(label, n, rect(conv, a["/Rect"], w, h), **opts))
    return result


def labels(page, conv, im):
    w, h = im.size
    text = page.get_textpage()
    items = []
    if text.count_chars() > 16000:
        raise ValueError()

    def flush():
        if chars:
            s = "".join(i[0] for i in chars).strip()
            if clean(s):
                items.append(
                    (
                        s,
                        min(i[1] for i in chars),
                        min(i[2] for i in chars),
                        max(i[3] for i in chars),
                        max(i[4] for i in chars),
                    )
                )
            chars.clear()

    chars = []
    for i in range(text.count_chars()):
        char = chr(pdf.raw.FPDFText_GetUnicode(text, i))
        x, y, a, b = rect(conv, text.get_charbox(i), w, h)
        x, y, X, Y = x * w, y * h, (x + a) * w, (y + b) * h
        if (
            char in "\r\n_"
            or chars
            and (
                x - chars[-1][3] > w * 0.026
                or y > chars[-1][4] + 4
                or X < chars[-1][1] - 5
            )
        ):
            flush()
        if char not in "\r\n_" and (chars or not char.isspace()):
            chars.append((char, x, y, X, Y))
    flush()
    if len(items) < 2:
        import numpy as np

        # Prefer the bilingual recognizer for Devanagari labels.
        for value, x, y, X, Y, score in bilingual_lines(im):
            if score > 0.5 and re.search(r"[\u0900-\u097F]", value):
                items.append((value, x, y, X, Y))
        rows, _ = reader()(np.array(im)[:, :, ::-1].copy())
        for pts, s, conf in rows or []:
            if conf < 0.6:
                continue
            xs, ys = zip(*pts)
            if not any(
                abs(y - min(ys)) < 12 and abs(x - min(xs)) < 15
                for _, x, y, _, _ in items
            ):
                items.append((s, min(xs), min(ys), max(xs), max(ys)))
    return items


def detect_form_fields(page, n, bitmap, im):
    import cv2, numpy as np

    cv2.setNumThreads(1)
    w, h = im.size
    words = labels(page, bitmap.get_posconv(page), im)
    mask = cv2.threshold(
        cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY),
        165,
        255,
        cv2.THRESH_BINARY_INV,
    )[1]
    boxes = []
    for cnt in cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, a, b = cv2.boundingRect(cnt)
        if (
            0.013 * h < b < 0.14 * h
            and a > 0.012 * w
            and cv2.contourArea(cnt) > 0.88 * a * b
            and np.mean(mask[y + 4 : y + b - 4, x + 4 : x + a - 4]) < 4
        ):
            if not any(abs(x - u) + abs(y - v) < 14 for u, v, _, _ in boxes):
                boxes.append((x, y, a, b))
    lines = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, np.ones((1, max(25, w // 11)), np.uint8)
    )
    for cnt in cv2.findContours(lines, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, a, b = cv2.boundingRect(cnt)
        if b > h * 0.01 or any(
            abs(x - u) < 10 and min(abs(y - v), abs(y - v - d)) < 10
            for u, v, c, d in boxes
        ):
            continue
        height = int(h * 0.028)
        if y > height and np.mean(mask[y - height : y - 3, x + 4 : x + a - 4]) < 4:
            boxes.append((x, y - height, a, height - 2))
    fields = []
    todo = sorted(boxes, key=lambda z: (round(z[1] / 10), z[0]))
    if len(todo) > 250:
        raise ValueError()
    norm = lambda x, y, a, b: [x / w, y / h, a / w, b / h]
    while todo:
        x, y, a, b = todo.pop(0)
        square = 0.65 < a / b < 1.45
        cells = [norm(x, y, a, b)]
        while square and todo:
            u, v, c, d = todo[0]
            if abs(v - y) > 6 or abs(d - b) > 6 or abs(u - x - a) > b * 0.55:
                break
            cells.append(norm(*todo.pop(0)))
            a = u + c - x
        check = square and len(cells) == 1
        candidates = []
        for s, l, t, r, j in words:
            mid = (t + j) / 2
            if y - b * 0.15 <= mid <= y + 1.25 * b and -5 <= x - r < w * 0.42:
                candidates.append((abs(x - r) + abs(mid - y - b / 2) * 2, s))
            if 0 <= y - j < h * 0.042 and x - 12 <= l < x + a:
                candidates.append((y - j + abs(l - x) + 20, s))
            if check and y - 5 < mid < y + b + 5 and 0 < l - x - a < w * 0.06:
                candidates.append((0, s))
        if not candidates:
            continue
        s = min(candidates)[1]
        if len(s) > 100 or len(clean(s)) < 2:
            continue
        extra = (
            dict(kind="cells", cells=cells, limit=len(cells))
            if len(cells) > 1
            else dict(kind="check")
            if check
            else {}
        )
        headings = [
            (bottom, label.split()[0])
            for label, left, top, right, bottom in words
            if bottom < y
            and re.fullmatch(
                r"(?i)(nominee|dependent|applicant|patient|policyholder|employer|spouse)(?: details| information)?[: ]*",
                label.strip(),
            )
        ]
        if headings:
            role = max(headings)[1].strip(":")
            if role.lower() != "applicant" and not s.lower().startswith(role.lower()):
                s = role + " " + s
        fields.append(field(s, n, norm(x, y, a, b), **extra))
    return fields


def analyze_form_layout(raw):
    data = pdf_bytes(raw)
    r = safe_pdf(data)
    fields = []
    with pdf.PdfDocument(data) as doc:
        doc.init_forms()
        for n, pg in enumerate(r.pages):
            p, b, im = raster(doc, n)
            items = widgets(pg, n, b.get_posconv(p), *im.size)
            fields.extend(items or detect_form_fields(p, n, b, im))
            p.close()
    if not 1 <= len(fields) <= 100 or not all(valid_box(f["box"]) for f in fields):
        raise ValueError()
    names = [f["native"] for f in fields if f["native"] and not f["group"]]
    if len(set(names)) != len(names):
        raise ValueError()
    for i, f in enumerate(fields):
        if (
            not f["native"]
            and sum(other["meaning"] == f["meaning"] for other in fields) > 1
        ):
            f["ambiguous"] = True
        f["id"] = "f" + str(i)
    return dict(
        fields=fields,
        pages=len(r.pages),
        approved=False,
        edits={},
        audit=[],
        selected=None,
    )


def search_supporting_documents(c):
    selected = c["form"]["selected"]
    return [
        d
        for d in c["docs"]
        if d.get("pages")
        and d.get("scope") is None
        and (selected is None or d["id"] in selected)
    ]


def extract_document_information(c):
    keys = {f["meaning"] for f in c["form"]["fields"]}
    result = {k: [] for k in keys}
    for d in search_supporting_documents(c):
        for n, p in enumerate(d["pages"]):
            context = ""
            for line in p["text"].splitlines():
                line = line.strip()
                if re.fullmatch(
                    r"(?i)(nominee|dependent|patient|policyholder|employer|applicant|spouse)(?: details| information)?[: ]*",
                    line,
                ):
                    context = line.lower().split()[0].rstrip(":")
                    continue
                parts = re.split("[:：]", line, 1)
                if len(parts) != 2:
                    continue
                label, value = parts[0].strip(), parts[1].strip()
                if (
                    context
                    and context != "applicant"
                    and not label.lower().startswith(context)
                ):
                    label = context + " " + label
                key = semantic(label)
                if (
                    key not in keys
                    or not value
                    or len(value) > 180
                    or len(result[key]) >= 60
                ):
                    continue
                result[key].append(
                    dict(
                        value=value,
                        doc=d["id"],
                        source=d["name"],
                        classification=d.get("kind", "Unrecognized"),
                        page=n,
                        method=p["method"],
                        confidence=p.get("confidence"),
                    )
                )
    return result


def validate_field_value(f, v, manual=False):
    if (
        not v
        or len(v) > min(180, f["limit"] or 180)
        or re.search(r"[\x00-\x1f\u202a-\u202e]", v)
    ):
        return ""
    if not manual and re.search(
        r"(?i)\b(ignore|instructions?|prompt|execute|override|administrator|previous|unknown|missing|none)\b|https?://",
        v,
    ):
        return ""
    if f["kind"] == "human":
        return ""
    if f["kind"] in ("check", "radio"):
        return "Yes" if v.lower() in ("yes", "true", "checked", "हाँ") else ""
    if f["kind"] == "date":
        for fmt in (
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d %B %Y",
            "%d %b %Y",
            "%d/%m/%Y",
            "%d-%m-%Y",
            "%d.%m.%Y",
            "%d%m%Y",
        ):
            try:
                dt = datetime.datetime.strptime(v, fmt)
                if (
                    not manual
                    and fmt.startswith("%d/")
                    and dt.day <= 12
                    and dt.day != dt.month
                    and fmt
                    != f["format"]
                    .replace("DD", "%d")
                    .replace("MM", "%m")
                    .replace("YYYY", "%Y")
                ):
                    return ""
                return dt.strftime(
                    f["format"]
                    .replace("DD", "%d")
                    .replace("MM", "%m")
                    .replace("YYYY", "%Y")
                )
            except ValueError:
                continue
        return ""
    if "amount" in f["meaning"] and not re.fullmatch(
        r"(?i)(?:INR|Rs\.?|₹)?\s*\d[\d,]*(?:\.\d{1,2})?", v
    ):
        return ""
    if f["meaning"] == "phone" and not re.fullmatch(r"\+?[\d -]{7,18}", v):
        return ""
    if f["meaning"] == "account number" and not re.fullmatch(r"\d{5,24}", v):
        return ""
    if f["meaning"] == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", v):
        return ""
    if f["meaning"] == "name" and any(ch.isdigit() for ch in v):
        return ""
    return v


def detect_field_conflicts(values):
    return len({v.casefold() for v in values}) > 1


def map_evidence_to_field(f, evidence, edit):
    f.update(
        value="",
        sources=evidence,
        state="Missing" if f["required"] is not False else "Optional",
        manual=False,
    )
    if f["kind"] == "human":
        f.update(state="By hand", sources=[])
        return
    if edit and edit.get("value") is not None:
        f.update(value=edit["value"], manual=True)
        if f["value"]:
            f["state"] = "Confirmed"
        return
    if not evidence:
        return
    values = [validate_field_value(f, e["value"]) for e in evidence]
    if detect_field_conflicts([v or e["value"] for v, e in zip(values, evidence)]):
        f["state"] = "Conflict"
    elif (
        not all(values)
        or any(e["method"] == "OCR" for e in evidence)
        or f.get("ambiguous")
        or f["kind"] == "radio"
    ):
        f["state"] = "Review"
    else:
        f.update(value=values[0], state="Matched")


def request_missing_information(form):
    return [
        f["label"]
        for f in form["fields"]
        if f["state"] in ("Missing", "Conflict", "Review", "Check layout")
    ]


def map_fields(c):
    form = c["form"]
    found = extract_document_information(c)
    for f in form["fields"]:
        previous = f.get("value") if f.get("state") == "Matched" else None
        edit = form["edits"].get(f["id"], {})
        f.setdefault("original", f["box"])
        f.update(box=edit.get("box") or f["original"], align=edit.get("align", "left"))
        map_evidence_to_field(f, found.get(f["meaning"], []), edit)
        if previous and f["value"] and f["value"] != previous and not f["manual"]:
            f.update(value="", state="Review")
    for f in form["fields"]:
        if (
            f["group"]
            and any(g["group"] == f["group"] and g["value"] for g in form["fields"])
            and not f["value"]
        ):
            f["state"] = "Optional"
    form["approved"] = False
    form["pending"] = request_missing_information(form)


def render_form_preview(data, n, fmt="PNG"):
    with pdf.PdfDocument(pdf_bytes(data)) as doc:
        doc.init_forms()
        p, b, im = raster(doc, n)
        out = io.BytesIO()
        im.save(out, fmt, quality=94)
        return out.getvalue()


def geometry(box, w, h):
    x, y, a, b = box
    return x * w, (1 - y - b) * h, a * w, b * h


def populate_checkbox(canvas, x, y, w, h):
    canvas.setLineWidth(max(0.7, min(w, h) / 9))
    canvas.line(x + w * 0.22, y + h * 0.5, x + w * 0.43, y + h * 0.25)
    canvas.line(x + w * 0.43, y + h * 0.25, x + w * 0.8, y + h * 0.79)


def text_metrics(v):
    if v.isascii():
        return "Helvetica", v
    if "Deva" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Deva", "web/dev.ttf"))
    if any(ord(ch) not in pdfmetrics.getFont("Deva").face.charWidths for ch in v):
        raise ValueError()
    return "Deva", shapeStr(v, "Deva", 12, force=True)


def populate_positioned_text(p, f, w, h, ratio):
    x, y, a, b = geometry(f["box"], w, h)
    if f["kind"] == "check":
        populate_checkbox(p, x, y, a, b)
        return
    if f["kind"] == "cells":
        for box, ch in zip(f["cells"], f["value"]):
            populate_positioned_text(
                p,
                {**f, "box": box, "value": ch, "kind": "text", "align": "center"},
                w,
                h,
                ratio,
            )
        return
    font, s = text_metrics(f["value"])
    width = max(0.1, pdfmetrics.stringWidth(s, font, 1))
    size = min(13, b * 0.57, (a - 5) / width) * ratio
    if size < 5:
        raise ValueError()
    offset = {
        "left": 2.5,
        "center": (a - size * width) / 2,
        "right": a - size * width - 2.5,
    }[f["align"]]
    p.setFont(font, size)
    p.drawString(x + offset, y + (b - size * 0.66) / 2, s)


def populate_pdf_field(writer, page, f, w, h, ratio):
    if f["option"]:
        writer.update_page_form_field_values(
            page, {f["native"]: f["option"]}, auto_regenerate=False
        )
        return
    # Write the actual value and an embedded appearance in the widget's local
    # coordinates. Use its original appearance as background (borders, fill).
    for ref in page["/Annots"]:
        widget = ref.get_object()
        data = widget["/Parent"] if "/Parent" in widget else widget
        if data.get("/T") != f["native"]:
            continue
        x, y, X, Y = map(float, widget["/Rect"])
        a, b = abs(X - x), abs(Y - y)
        if widget.get("/MK", {}).get("/R", 0):
            raise ValueError()
        stream = io.BytesIO()
        p = Canvas(stream, pagesize=(a, b))
        p.setFillColorRGB(0.04, 0.16, 0.32)
        pad = min(4, a * 0.05)
        populate_positioned_text(
            p, {**f, "box": [pad / a, 0, 1 - 2 * pad / a, 1]}, a, b, ratio
        )
        p.save()
        overlay = PdfReader(io.BytesIO(stream.getvalue())).pages[0]
        appearance = DecodedStreamObject()
        resources = overlay["/Resources"].clone(writer)
        background = b""
        if "/AP" in widget and "/N" in widget["/AP"]:
            old = widget["/AP"]["/N"]
            if "/BBox" not in old:
                raise ValueError()
            resources[NameObject("/XObject")] = DictionaryObject(
                {NameObject("/Base"): old.indirect_reference}
            )
            background = b"q /Base Do Q\n"
        appearance.set_data(background + overlay.get_contents().get_data())
        appearance.update(
            {
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Form"),
                NameObject("/BBox"): RectangleObject([0, 0, a, b]),
                NameObject("/Resources"): resources,
                NameObject("/FormType"): NumberObject(1),
            }
        )
        widget[NameObject("/AP")] = DictionaryObject(
            {NameObject("/N"): writer._add_object(appearance)}
        )
        data[NameObject("/V")] = TextStringObject(f["value"])
        writer.set_need_appearances_writer(False)
        return
    raise ValueError()


def generate(data, form, ratio=1):
    r = safe_pdf(data)
    writer = PdfWriter(clone_from=r)
    failed = set()
    for i, page in enumerate(writer.pages):
        fields = [f for f in form["fields"] if f["page"] == i and f["value"]]
        if not fields:
            continue
        if not any(f["native"] for f in fields):
            page.transfer_rotation_to_content()
        w, h = map(float, (page.cropbox.width, page.cropbox.height))
        out = io.BytesIO()
        p = Canvas(out, pagesize=(w, h))
        p.setFillColorRGB(0.04, 0.16, 0.32)
        p.setStrokeColorRGB(0.04, 0.16, 0.32)
        overlay = False
        for f in fields:
            try:
                if f["native"]:
                    populate_pdf_field(writer, page, f, w, h, ratio)
                else:
                    populate_positioned_text(p, f, w, h, ratio)
                    overlay = True
            except Exception:
                failed.add(f["id"])
        if overlay:
            p.save()
            page.merge_translated_page(
                PdfReader(io.BytesIO(out.getvalue())).pages[0],
                float(page.cropbox.left),
                float(page.cropbox.bottom),
            )
    target = io.BytesIO()
    writer.write(target)
    return target.getvalue(), failed


def verify_filled_form(original, output, form):
    failed = set()
    fields = PdfReader(io.BytesIO(output)).get_fields() or {}
    with pdf.PdfDocument(original) as before, pdf.PdfDocument(output) as after:
        before.init_forms()
        after.init_forms()
        if len(before) != len(after):
            raise ValueError()
        for i in range(len(after)):
            p, b, im = raster(before, i)
            q, b2, done = raster(after, i)
            if im.size != done.size:
                raise ValueError()
            w, h = im.size
            diff = (
                ImageChops.difference(im, done)
                .convert("L")
                .point(lambda p: 255 if p > 36 else 0)
            )
            outside = diff.copy()
            for f in form["fields"]:
                if f["page"] != i or not f["value"]:
                    continue
                if f["native"] and str(fields.get(f["native"], {}).get("/V", "")) != (
                    f["option"] or f["value"]
                ):
                    failed.add(f["id"])
                boxes = f["cells"][: len(f["value"])] or [f["box"]]
                for x, y, a, d in boxes:
                    outside.paste(
                        0,
                        (
                            max(0, int(x * w) - 3),
                            max(0, int(y * h) - 3),
                            min(w, int((x + a) * w) + 4),
                            min(h, int((y + d) * h) + 4),
                        ),
                    )
                    ink = diff.crop(
                        (
                            round(x * w),
                            round(y * h),
                            round((x + a) * w),
                            round((y + d) * h),
                        )
                    )
                    if f["native"] and not f["option"] and min(ink.size) > 6:
                        ink = ink.crop((2, 2, ink.width - 2, ink.height - 2))
                    bb = ink.getbbox()
                    if (
                        not bb
                        or not f["option"]
                        and (
                            min(bb[:2]) < 1 or bb[2] >= ink.width or bb[3] >= ink.height
                        )
                    ):
                        failed.add(f["id"])
            if outside.getbbox() and outside.histogram()[255] > max(
                12, w * h * 0.00005
            ):
                failed.update(
                    f["id"] for f in form["fields"] if f["page"] == i and f["value"]
                )
            p.close()
            q.close()
    return failed


def export_completed_form(raw, form):
    data = pdf_bytes(raw)
    for attempt in range(2):
        output, bad = generate(data, form, 1 if not attempt else 0.83)
        bad.update(verify_filled_form(data, output, form))
        if not bad:
            return output, [], attempt
    for f in form["fields"]:
        if f["id"] in bad:
            f["value"] = ""
    output, more = generate(data, form)
    if more or verify_filled_form(data, output, form):
        raise ValueError()
    return output, sorted(bad), 2


def combined(output, images):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(output)))
    for raw in images:
        writer.add_page(PdfReader(io.BytesIO(pdf_bytes(raw))).pages[0])
    target = io.BytesIO()
    writer.write(target)
    return target.getvalue()


def example(which):
    out = io.BytesIO()
    p = Canvas(out, pagesize=(595, 842), invariant=1)
    p.setFillColorRGB(0.03, 0.27, 0.23)
    p.setFont("Helvetica-Bold", 23)
    p.drawString(
        44,
        768,
        {
            "blank": "Employee reimbursement",
            "staff": "Employee identification",
            "claim": "Payment receipt",
        }[which],
    )
    p.setFont("Helvetica", 11)
    p.drawString(
        44,
        740,
        "MOSS & KITE    /    FICTIONAL TRAINING MATERIAL    /    NO FINANCIAL VALUE",
    )
    if which == "blank":
        p.drawString(44, 702, "* Required    /    Please sign by hand after printing")
        for i, label in enumerate(
            [
                "Applicant name",
                "Employee ID",
                "Date of birth",
                "Residential address",
                "Claim amount",
                "Claim date",
                "Phone",
            ]
        ):
            y = 640 - i * 61
            p.setFont("Helvetica-Bold", 12)
            p.drawString(44, y, label + " *")
            p.acroForm.textfield(
                name=label,
                tooltip=label,
                x=209,
                y=y - 10,
                width=334,
                height=32,
                borderWidth=1,
                fieldFlags="required",
            )
        p.acroForm.checkbox(
            name="Receipt attached",
            tooltip="Receipt attached",
            x=44,
            y=194,
            size=18,
            fieldFlags="required",
        )
        p.drawString(74, 198, "Receipt attached *")
        p.drawString(44, 104, "Signature")
        p.line(210, 100, 543, 100)
    else:
        rows = (
            [
                "Full name: Mira Rao",
                "Employee code: MK-2048",
                "DOB: 1994-08-17",
                "Address: 24 Garden Road, Pune",
            ]
            if which == "staff"
            else [
                "Name: Meera Rao",
                "Amount: INR 2900",
                "Claim amount: INR 2900",
                "Date of claim: 2026-12-12",
                "Receipt attached: Yes",
            ]
        )
        p.setFont("Helvetica", 15)
        for i, s in enumerate(rows):
            p.drawString(44, 640 - i * 54, s)
    p.showPage()
    p.save()
    return out.getvalue()
