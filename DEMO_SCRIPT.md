# ProofSaathi AI judge walkthrough

[Watch the 2:37 cut](https://abhishek-sharma2028.github.io/proofsaathi-ai/) · [Try the app](https://proofsaathi-ai.onrender.com) · [Source](https://github.com/Abhishek-sharma2028/proofsaathi-ai)

The first 102 seconds use the existing animated walkthrough with Indian English narration, on-screen examples and music. The new section uses a local Chrome recording, a cursor overlay, explanatory captions, the existing instrumental bed and the rendered output from the recorded case.

| Time | What to demonstrate |
| --- | --- |
| 0:00–0:40 | Mira needs reimbursement. Import the office checklist, inspect the four lines, and upload evidence. |
| 0:40–1:04 | Show the spelling mismatch and missing receipt. Preview a checklist change before saving. |
| 1:04–1:42 | Approve the recipient link. Try an itinerary, then the right receipt. Review and download the matched package. |
| 1:42–1:56 | Open Smart Form Filling, choose Try sample form and Add sample evidence. Six of eight fields fill automatically. |
| 1:56–2:11 | Compare the original and result. Open Applicant name. Review the two page links and confirm Mira Rao from the employee card. |
| 2:11–2:21 | Enter 0000000000 as a fictional phone number. The worker renders and rechecks placement. |
| 2:21–2:37 | Approve the form. Download the PDF and combined package. Show agent activity and the blank signature line. |

For a live technical explanation, point to Activity. The durable FastAPI worker uses local OCR for scans and a trained classifier for evidence titles. A rule-based mapper checks labeled values against the detected fields. PDFium renders the output for comparison. The owner decides what to submit. No external submission occurs.
