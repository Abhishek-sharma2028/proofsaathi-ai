"""Caption the original 102-second Playwright capture. Retiming required for a new take."""

import subprocess, imageio_ffmpeg as ff
from pathlib import Path

lines = [
    (0, "A missing receipt can stall a reimbursement. Who follows up?"),
    (5, "The sample uploads three fictional PDFs against four requirements."),
    (10, "Two items need attention. One name conflicts and a receipt is missing."),
    (14, "The evidence graph links each finding to the actual page."),
    (19, "A corrected form resolves the name conflict. The receipt is still missing."),
    (23, "Only the owner can approve a request. No email is sent."),
    (28, "A private link lets the recipient upload evidence for one requirement."),
    (
        33,
        "This upload is a travel itinerary. The agent rejects it and keeps the request open.",
    ),
    (39, "The activity log records the failed check and the revised plan."),
    (44, "The same link now receives a payment receipt."),
    (49, "The agent checks its title, amount, name, date and reference."),
    (54, "All four items match. The agent assembles the PDF for human review."),
    (59, "The owner reviews the evidence and approves the download."),
    (65, "The PDF includes the checklist, audit trail and four verified attachments."),
    (71, "Complete paperwork still needs a human decision."),
]


def ts(n):
    return "00:%02d:%02d,000" % (n // 60, n % 60)


Path("data/demo.srt").write_text(
    "".join(
        f"{i + 1}\n{ts(n)} --> {ts(lines[i + 1][0] if i + 1 < len(lines) else 76)}\n{s}\n\n"
        for i, (n, s) in enumerate(lines)
    ),
    encoding="utf8",
)
subprocess.run(
    [
        ff.get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-y",
        "-i",
        "data/demo.webm",
        "-vf",
        "pad=1360:990:0:0:0x102e30,subtitles=data/demo.srt:force_style='FontName=Arial,Fontsize=7,MarginV=9,Outline=0,Shadow=0,Alignment=2'",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "21",
        "-preset",
        "veryfast",
        "-movflags",
        "+faststart",
        "data/captioned-rehearsal.mp4",
    ],
    check=True,
)
