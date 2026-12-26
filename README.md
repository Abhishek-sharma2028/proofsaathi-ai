# ProofSaathi AI

**The autonomous agent that gets stuck paperwork moving again.**

[Try the live app](https://proofsaathi-ai.onrender.com) · [Watch the 2:37 demo](https://abhishek-sharma2028.github.io/proofsaathi-ai/) · [Evaluation](EVALUATION.md) · [Security](SECURITY.md)

A reimbursement can arrive with four attachments and still be missing a receipt. An employee may spend days exchanging corrections, only to find that the replacement is the wrong file. ProofSaathi keeps the checklist, evidence, disagreements and requests together. It rechecks new evidence and assembles only matched pages for a person to review.

This is an administrative preparation tool. It does not verify authenticity, decide eligibility, send claims or promise approval. Use synthetic material on the public hackathon instance. Free hosting may take a minute to wake up. The demonstration database expires January 25, 2027.

![ProofSaathi home](docs/home.png)

## Smart Form Filling

An employee can have the right evidence and still need to copy the same details into another PDF. ProofSaathi finds blank fields, proposes values with page references, and asks the owner to resolve gaps before approval.

**Try the [live workspace](https://proofsaathi-ai.onrender.com) → Smart Form Filling → Try sample form → Add sample evidence.** Select Applicant name and compare both spellings. Confirm Mira Rao from the employee card. Enter 0000000000 as the fictional phone number. Compare both pages, approve and download the actual filled PDF or the three-page combined package. Signatures stay blank.

You can also upload the [blank form](https://proofsaathi-ai.onrender.com/samples/blank), [employee card](https://proofsaathi-ai.onrender.com/samples/staff) and [receipt](https://proofsaathi-ai.onrender.com/samples/claim) separately. **Add documents** accepts scans, files and a subset of this case's owner uploads. All owner uploads are included by default. Check the selection before sharing a package. Recipient files remain scoped to their original request. The supporting pages in a form package reflect your selection and can include conflicting evidence. The separate checklist package uses only matched items.

Use **Add checklist → Read checklist → Preview changes → Confirm checklist** for an optional document list. Existing checklist cases have a Smart Form Filling tab. Adding evidence reruns the agent and clears approval. Manual decisions survive until you reset them. Form completion and mandatory document coverage are separate measures.

![Form review](docs/form-review.png)

[Phone layout](docs/form-mobile.png) · [Form benchmark](FORM_EVALUATION.md) · [Technical limits and deployment notes](FORMS.md)

## Scan a paper document

Open **Upload files → Scan document** in a case or use **Scan document** on a recipient link. Allow camera access, frame one page, then capture it. Rotate or retake the photo before selecting **Upload scan**. For a paper checklist, use **Scan checklist → Read scan** when creating or editing a case. Review the extracted lines before saving.

Live camera access needs HTTPS or localhost. You can also select a photo if the browser cannot open the camera. Only the confirmed JPEG is sent for OCR. Run python tests/camera.py with BASE_URL set to a running app to test using a synthetic Chrome camera.

## Try the recovery loop

1. Choose **Try sample case**. The service reads a fictional Moss & Kite checklist and three generated PDFs. Each browser gets an isolated case. No provider key or signup is needed.
2. Open **Evidence graph**. Compare the names on the identification and application. Click a source to inspect its page. The discrepancy and missing receipt leave two of four items verified.
3. Return to **Overview** and choose **Use corrected form**. This submits a new PDF. Check that readiness rises to 75%.
4. Choose **Request file** on Payment receipt. Confirm the fictional recipient and create the link. Open the portal in a new tab, or copy the message to try another browser. No mail is sent.
5. Choose **Incorrect file**. The portal uploads a travel itinerary. Watch the activity log replan while the receipt stays missing. Choose **Correct file** on the same link.
6. Return to the case, close the request dialog and open **Review package**. Inspect the PDF. Approve and download. The final export includes the review record. The itinerary and superseded application are excluded.

![Evidence and open issues](docs/workspace.png)

[Mobile screenshot](docs/mobile.png) · [Example checklist PDF](https://proofsaathi-ai.onrender.com/example/list)

## Read checklist and preview changes

Use **Create a case → Read checklist** with the [example PDF](https://proofsaathi-ai.onrender.com/example/list). Compare the original extracted lines with the editable list. The importer removes recognizable checklist headings, example disclaimers and bullet prefixes. Review all suggested items before saving.

Try a what-if check after correcting the name in the sample. Open **Edit checklist**, add Bank statement on a new line and choose **Preview changes**. The same evidence engine checks the proposed requirements against existing documents. Three files can still be used. The new statement and the receipt are missing, so readiness would change from 75% to 60%. Close the dialog to leave the case untouched. Confirming instead revokes active links and resets approval. A preview cannot change existing links or exports.

## Bring a checklist

Start a case with a title and category. Use one document title per line, in package order. Prefix optional titles with a question mark. Read checklist imports carefully and remove unrelated lines before confirming. The template is an example. No official requirements are assumed. Put the authoritative identity record first. Enter shared reference and service date only if every document must carry them. Use a clear title first, followed by labeled lines such as **Name**, **Reference**, **Service date** or **Amount**, each followed by a colon and value. For example, use the heading *Payment receipt* with a numeric amount. Append “(signature required)” to a title to require a labeled signature or signed-by field. Check signatures visually.

The classifier recognizes employee identification, application forms, itemized invoices, payment receipts, itineraries and bank statements. Unfamiliar checklist items use normalized exact title matching. There is no general-purpose understanding of arbitrary forms. Date, name and reference checks compare normalized strings. Absent or unrecognized labels, incomplete scans and OCR errors require human attention. The first verified evidence in checklist order anchors comparisons. The newest satisfactory matching file wins. The planner cannot identify an incorrect anchor independently.

## Execution model

~~~mermaid
flowchart TD
  U[Owner or upload-only recipient] --> A[FastAPI authorization and validation]
  A --> D[(SQLite or PostgreSQL case state and private bytes)]
  D --> W[Single durable worker]
  W --> R[PDFium and bilingual Tesseract]
  A --> F[Blank form and original bytes]
  F --> L[AcroForm widgets or OCR and OpenCV layout]
  L --> E[Semantic keys and source page references]
  R --> E
  E --> B[Validate, detect conflicts and apply owner decisions]
  B --> O[Widget values or positioned overlays]
  O --> Q[Render, compare and retry once at smaller size]
  Q -->|Needs review| B
  Q -->|Human review| X[Form and selected supporting pages]
  R --> M[Local SVM and field parser]
  M --> V[Checklist matching and conflicts]
  V -->|Gap| T[Resolution task or revised request]
  T --> H[Owner approves link and manually shares]
  H -->|New evidence| A
  V -->|Mandatory items verified| P[ReportLab bundle]
  P --> G[Human approval and review record]
  W -->|Checkpoints and event log| D
  D -->|Version events over SSE| U
~~~

The agent is a bounded state machine. It dispatches Python tools according to persisted state. Each step reads the next unprocessed document, verifies the case when the queue empties, or builds an ordered package. It waits for missing evidence or owner approval instead of polling a language model. The case row stores a versioned JSON aggregate including checklist, fields, evidence links, tasks, status, request approvals and audit events. The files table holds private BLOBs or BYTEA. Each completed step commits atomically. Stale parser results are discarded on version change. Startup scans for unfinished runs. Old links and approvals are invalidated on checklist changes or document removal.

- **Inference** uses local English and Hindi Tesseract LSTM models for sparse or scanned pages and an original character n-gram TF-IDF linear SVM trained on short title aliases. The exported weights in model.json keep scikit-learn out of production. Run python train.py to reproduce the model. For a larger development host, set PROOFSAATHI_OCR=rapid to use RapidOCR ONNX for evidence pages. The default avoids loading two OCR engines on the 512 MB free service. No hosted LLM is connected. Extracted strings cannot instruct the planner.
- **Evidence** includes labeled values, document ID, page text and rendered image, extraction method and OCR recognition score where available. Readiness counts mandatory items with matching evidence. An exact hash blocks repeated files and repeated page content raises a warning.
- **Delivery** uses same-origin FastAPI, vanilla JavaScript, locally bundled icons and fonts, HTTP file uploads, private links and an SSE version stream. English and partial Hindi UI are included, with Hindi request drafts. Field parsing targets English. No mail credentials, sponsor services or external inference calls are necessary.

## Run locally

Use Python 3.12 from the repository root. With uv installed, the following commands work on Windows, Linux or macOS.

~~~sh
uv venv --python 3.12
uv pip install -r requirements.txt
uv run --no-project --offline python -m uvicorn app:app --host 127.0.0.1 --port 8787 --no-access-log
~~~

Alternatively activate a Python 3.12 virtual environment, install with pip and run python -m uvicorn app:app --port 8787 --no-access-log. Open [localhost](http://127.0.0.1:8787). Linux needs libgl1, libglib2.0-0 and libgomp1. The UI is ready to serve without a Node build.

~~~sh
docker build -t proofsaathi .
docker run --rm -p 127.0.0.1:8787:8787 -v relay-data:/srv/data proofsaathi
~~~

The default local DB is data/private.db. DB overrides the SQLite path. DATABASE_URL selects PostgreSQL instead. The server reads process environment variables only. It does not load .env. Never inject the deployment API key into the app. See [.env.example](.env.example). Schema migration 1 runs on startup with idempotent DDL. Back up before upgrades and use a single worker and instance. GET /health checks database access.

## Deployment

Build a Docker web service from the repository root. On Render, use the **Free** plan with one instance, an internal PostgreSQL URL in DATABASE_URL and a free PostgreSQL database in the same region. Disable external database access and storage autoscaling. Use /health as the health check. Port binding follows PORT. The Render environment refuses to start without PostgreSQL. The live service uses manual deployments. Database files are independent of the container. [Render free limits](https://render.com/docs/free) include idle sleep and a 30-day database lifetime. Preserve or migrate needed data before expiry. Use synthetic cases only.

## Tests and measured results

Activate the development virtual environment. Install Chrome and start the server before the browser test.

~~~sh
python -m pytest -q
python evaluate.py
python evaluate_forms.py
python tests/journey.py
python tests/form_journey.py
python tests/camera.py
~~~

Set BASE_URL to target a live instance. Tests create isolated synthetic cases and update screenshots. The deployment passed the browser journey at 1360×900 and 390×844 in fresh Chrome contexts, including a separate recipient, recovery, approval, seven-page PDF download and checklist revision. A separate live PNG upload exercised OCR. The local suite passed 36 tests, including page ordering by pixel comparison, restart recovery, authorization, OCR and invalid input. One Starlette HTTP test-client deprecation warning remains.

Readiness matched 11/11 synthetic fixtures versus 4/11 for upload counting. The benchmark uses training aliases. See [measured timings and caveats](EVALUATION.md). No real-world accuracy, monetary savings, claim outcomes or provider cost is inferred.

## Scope and maintenance

See [API guide](API.md), [privacy boundaries](SECURITY.md), [recording script](DEMO_SCRIPT.md), [organizer checks](HACKATHON_COMPLIANCE.md) and [submission checklist](SUBMISSION.md). The public deployment is a hackathon build. It has anonymous sessions, limited OCR resources, no email transport, no general semantic verifier and no enterprise account recovery. The checklist PDF uses rendered pages and built-in Latin fonts for summaries. For larger deployments separate the worker with database leases, move binaries to private object storage, add tenant accounts and evaluate layouts and languages with consented datasets.

Participant names and team details have not been provided. Original code is [MIT licensed](LICENSE). Bundled [Lucide](web/LICENSE), [Inter](web/inter-license.txt) and [Instrument Serif](web/serif-license.txt) retain their own licenses. PDFium, RapidOCR, ONNX Runtime and other Python packages are installed under their respective upstream licenses.
