"""Fixed synthetic challenge set. Layouts and expected values independent of detector."""

import io, time, statistics
from collections import Counter
from pathlib import Path
from PIL import Image, ImageChops
from reportlab.pdfgen.canvas import Canvas
import forms, engine

# Printed label, expected normalized key, state, expected final value, known candidates
truth = [
    ("Applicant Name", "name", "Conflict", "Asha Bedi", ["Asha Bedi", "Asha B."]),
    ("Employee Code", "employee id", "Matched", "B-731", ["B-731"]),
    ("Date of Birth", "dob", "Matched", "1991-11-17", ["1991-11-17"]),
    ("Mobile number", "phone", "Missing", "0000000000", []),
    ("Account Holder", "account holder", "Matched", "Saira Bedi", ["Saira Bedi"]),
]


def evidence(lines, i):
    buf = io.BytesIO()
    p = Canvas(buf, pagesize=(420, 640))
    for n, s in enumerate(lines):
        p.drawString(35, 560 - 42 * n, s)
    p.save()
    return dict(engine.read(buf.getvalue())[0], name=f"proof{i}", id=str(i))


def make(specs, style):
    out = io.BytesIO()
    p = Canvas(out, pagesize=(560, 765))
    targets = []
    p.setFont("Helvetica-Bold", 17)
    p.drawString(32, 710, "Test request   /   Fictional")
    p.setFont("Helvetica", 14)
    for n, j in enumerate(specs):
        y = 622 - 98 * n
        x = 42 if style == "stacked" else 183 + 16 * (n % 2)
        p.drawString(42, y + 39 if style == "stacked" else y + 9, truth[j][0])
        if style == "lines":
            p.line(x, y, 490, y)
        else:
            p.rect(x, y, 490 - x, 30)
        targets.append((x / 560, (765 - y - 30) / 765, 490 / 560, (765 - y) / 765))
    p.save()
    raw = out.getvalue()
    if style == "scan":
        raw = forms.render_form_preview(raw, 0)
    return raw, targets


def run():
    totals = Counter()
    times = []
    log = []

    def score(k, v):
        totals[k] += int(bool(v))
        totals[k + "_total"] += 1
        return v

    for style, order in [
        ("offset", [0, 4, 2, 3, 1]),
        ("stacked", [2, 1, 3, 4, 0]),
        ("lines", [3, 0, 4, 1, 2]),
        ("scan", [4, 0, 3, 1, 2]),
    ]:
        start = time.perf_counter()
        raw, targets = make(order, style)
        docs = [
            evidence(
                [
                    "Staff record",
                    "Employee ID: B-731",
                    "Name: Asha Bedi",
                    "DOB: 1991-11-17",
                    "Nominee name: Rani",
                ],
                0,
            ),
            evidence(
                [
                    "Bank statement",
                    "Full name: Asha B.",
                    "Bank account holder name: Saira Bedi",
                    "Date of issue: 2026-11-08",
                ],
                1,
            ),
        ]
        form = forms.analyze_form_layout(raw)
        c = dict(form=form, docs=docs)
        forms.map_fields(c)
        ok = len(form["fields"]) == len(order)
        pairs = []
        for j, (left, top, right, bottom) in zip(order, targets):
            label, key, state, target, values = truth[j]
            match = [
                f
                for f in form["fields"]
                if left < f["box"][0] + f["box"][2] / 2 < right
                and top < f["box"][1] + f["box"][3] / 2 < bottom
            ]
            f = match[0] if len(match) == 1 else {}
            score("detected", bool(f))
            score("mapped", f.get("meaning") == key)
            if values:
                score(
                    "extracted",
                    sorted(x["value"] for x in f.get("sources", [])) == sorted(values),
                )
            score("state", f.get("state") == state)
            if state in ("Conflict", "Missing"):
                score(state, f.get("state") == state)
                if f:
                    form["edits"][f["id"]] = {"value": target}
            pairs.append((f, target, state))
        forms.map_fields(c)
        out, bad, _ = forms.export_completed_form(raw, form)
        before, after = [
            Image.open(io.BytesIO(forms.render_form_preview(x, 0))) for x in [raw, out]
        ]
        diff = ImageChops.difference(before, after).convert("L")
        for (f, value, state), box in zip(pairs, targets):
            region = diff.crop(tuple(round(a * b) for a, b in zip(box, diff.size * 2)))
            placed = (
                f.get("value") == value
                and f.get("id") not in bad
                and region.getextrema()[1] > 70
            )
            score("placed", placed)
            if state in ("Conflict", "Missing"):
                score("recovery", placed)
            ok = ok and placed
        score("completed", ok and not form["pending"])
        times.append(time.perf_counter() - start)
        log.append(
            f"| {style} | {len(form['fields'])} | {sum(f.get('value') == v for f, v, _ in pairs)} | {times[-1]:.3f} s |"
        )
    report = [
        "# Form benchmark",
        "",
        "Run python evaluate_forms.py from the repo root. Four held-out fictional layouts permute five hand-labelled targets. Each uses two generated text PDFs, a near-name conflict, a missing phone, a nominee distractor and an issue date. No template IDs go to the detector. This small, developer-authored benchmark is not an estimate of real-world accuracy.",
        "",
        "| Layout | Detections | Correct values after review | Elapsed |",
        "|---|---:|---:|---:|",
        *log,
        "",
        f"Local median {statistics.median(times):.3f} s including evidence parsing, field detection, simulated human answers, rendering and verification. Timings include cold model loads and exclude network and human delay.",
        "",
    ]
    for k in totals:
        if not k.endswith("_total"):
            report.append(f"- {k.title()} {totals[k]}/{totals[k + '_total']}")
    report += [
        "",
        "Detection requires one center in the expected region. Mapping checks the exact canonical key. Extraction compares the full candidate set for nonempty targets. State checks every initial decision. Conflict and missing are positive-case recall. Placement requires the expected final value and changed pixels inside the independently drawn target without a verification rejection. Recovery measures resolving known missing and conflicting entries with supplied answers. Completion requires all five placements and no outstanding flags. No human transcription quality, handwriting or broad layout generalization is measured.",
    ]
    print("\n".join(report))
    Path("FORM_EVALUATION.md").write_text("\n".join(report) + "\n", encoding="utf8")


if __name__ == "__main__":
    run()
