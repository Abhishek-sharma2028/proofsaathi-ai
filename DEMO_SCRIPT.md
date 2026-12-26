# ProofSaathi AI demonstration

[Published 102-second cut](https://abhishek-sharma2028.github.io/proofsaathi-ai/) · [Live app](https://proofsaathi-ai.onrender.com) · [Repository](https://github.com/Abhishek-sharma2028/proofsaathi-ai)

The 102-second animated walkthrough uses real application screens, synthetic documents, Indian English narration and illustrated cursor actions. At 0:18 Read checklist imports an office PDF. At 0:54 Checklist preview compares the current and proposed list without saving. These two scenes use on-screen explanations with music. Below is a longer optional live narration, timed for 2 minutes 55 seconds.

| Time | Shot | Narration |
| --- | --- | --- |
| 0:00–0:20 | Home, then sample button | Four attachments can still leave you one receipt short. Someone has to compare forms, chase a correction and check what comes back. For an employee waiting on reimbursement, that last step matters. |
| 0:20–0:45 | Try sample case. Open Documents and show the three ingested PDFs | ProofSaathi reads a fictional checklist and uploads three example documents. You can also supply your own checklist. Every case has an isolated workspace and each claim stays with its owner. |
| 0:45–1:15 | Open Activity and Evidence graph. Inspect the name fields. Use corrected form | A local classifier identifies the pages. The agent compares reference, name and date. Mira and Meera disagree, and there is no payment receipt. A corrected application brings readiness to three of four. |
| 1:15–2:00 | Approve a receipt request. Open portal. Choose Incorrect file. Switch to owner Activity. Return and choose Correct file | The owner controls communication. This upload-only link expires in 24 hours. An itinerary arrives instead of the receipt. Watch the agent keep the task open and replan. The same link accepts another attempt. This time the receipt carries the right evidence. The agent closes the request. |
| 2:00–2:25 | Review package, inspect index and audit, approve and download | All four mandatory items now match. The agent orders the evidence, excludes the itinerary and superseded form, and prepares a PDF. The owner makes the final review decision. |
| 2:25–2:45 | Show timeline and architecture diagram | The FastAPI worker persists checkpoints and retries failed reads. PDFium and local OCR feed a trained title classifier. Deterministic checks keep document text separate from tool execution. The browser receives state changes over server-sent events. |
| 2:45–2:55 | Show live URL and repository | ProofSaathi closes the loop on paperwork while keeping responsibility for actual decisions with people. Try the sample yourself. |

## Recording

Use a fresh profile, warm up the free host and close unrelated windows. Use fictional files only. Never show secrets, link fragments or private tabs. With the local server running, install Playwright's video dependency using python -m playwright install ffmpeg. Run python tests/journey.py --record. The resulting data/demo.webm captures the actual workflow. For a new take adjust tests/caption.py to the real timing before exporting. Review every scene, check duration and confirm that the public page plays signed out before replacing the submitted link.
