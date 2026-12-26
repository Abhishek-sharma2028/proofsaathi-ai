# Security and privacy

Use fictional documents only on the public demonstration. This is a hackathon deployment. No claim of regulatory compliance, production isolation or suitability for protected personal data is made.

## Boundaries

- A random 256-bit bearer cookie grants access to the current workspace. It is HttpOnly, SameSite=Lax, secure over HTTPS and held for seven days by the browser. The database stores its SHA-256 digest. This is anonymous session authentication. No account recovery, identity verification or multi-device login is offered. Cookie theft grants access. Cookie expiry is browser-enforced.
- Owner endpoints look up the case against the digest before reading or changing files. Upload tokens are independent random secrets, scoped to one requirement and valid for 24 hours. They travel in URL fragments and a private header. Only a requirement label, sample indicator, expiry and generic request status are exposed. Anyone who receives a link can use it. Recipient names document consent, not identity. Revoke the link if misdirected. Success locks further uploads. Do not include sensitive values in labels.
- No email, claim submission, third-party inference or arbitrary execution tools are configured. A local SVM and OCR engine read untrusted text. The planner compares labeled values and selects from a closed set of actions. The frontend escapes dynamic strings. The checklist package embeds rendered supporting pages. Form exports preserve PDF structure and use additional validation as described below. Parsing uses a separate process with a time limit, not a hardened sandbox.
- Only same-origin frontend requests are supported. Mutation requests require X-Relay and reject cross-site fetch metadata. No permissive CORS. CSP, private/no-store responses, no-referrer and disabled access logs reduce exposure. Infrastructure providers may retain request metadata.
- Files, extracted text and case JSON are in the same private SQLite or PostgreSQL database. No application-level field encryption. Database operators can access data and bearer links. Inactive cases are purged by the running worker after seven days. Delete an entire case to remove its file rows and audit trail. Removing an individual document keeps historical events. Copies previously downloaded or shared are outside the service.
- 10 cases per browser, 400 total, 18 files and 25 MB input per case, 5 MB and 12 pages per document, 16 megapixels per source image, five recipient attempts. In-memory rate limits are per client IP per minute, reset on restart and may affect shared networks. Hash deduplication is per case. The worker retries a failed read once. A single deployment instance is required.

## Before real use

Add authenticated accounts, server-side revocation, audited permissions, encrypted storage with key rotation, stronger queue isolation and quotas, malware scanning, durable backups, operational monitoring and legal/privacy review. Validate OCR on representative data. Confirm each field against the original and retain original signatures separately. Rendering loses digital signature validity and may affect accessibility. Preview is accessible before approval, so the gate controls the approved export only.

Report issues privately through the repository owner's GitHub contact channels. Do not post documents, tokens, session cookies or database credentials in issues. Rotate compromised credentials at the provider and refresh deployment secrets. Keep local .env and data outside version control.

## Smart Form Filling

Case checks cover original forms, page images, edits, reports and combined packages. Recipient links cannot call owner form tools. Form mapping reads owner-uploaded evidence only. Do not include real private data in the public demo. The source PDF remains unmodified in a separate row. A completed PDF retains much of the original structure. The parser rejects several active features, encrypted files and non-widget annotations. This is not a full PDF sanitizer. Treat originals and exports as untrusted and open only trusted files. OCR and parsing run in a process with a timeout, not a dedicated memory or network sandbox.

The decision log and field report can include original and manually entered values. Deleting evidence does not erase prior decisions. Remove the form or delete the case to delete those rows. Database backups, storage media, browser downloads and previously shared files cannot be securely erased by this app. A credential-pattern scan is a limited check, not a guarantee about all secrets. Rotate any credential disclosed outside the local environment.
