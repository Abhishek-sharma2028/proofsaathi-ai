# API guide

The single origin serves static files at /web and the application shell at /. Request GET / before any mutations and retain the relay cookie. HTTPS is required on Render. Send X-Relay with value 1 for all writes. JSON request bodies use application/json. For each upload use multipart/form-data with one field named file. Do not send the link token to another host.

| Endpoint | Behavior |
| --- | --- |
| GET /health | Database liveness |
| GET /api/cases | Browser-owned summary list |
| POST /api/cases | Create from confirmed checklist. Returns case with id and version |
| POST /api/import | Read one checklist into candidate text lines for review |
| POST /api/sample | Read the synthetic checklist and ingest three files |
| GET /example/{which} | Fictional PDF for list, fix, wrong or right |
| GET /api/c/{id} | Full owner state including events, links, rows, docs and pages |
| DELETE /api/c/{id} | Delete the case and its file rows |
| POST /api/c/{id}/upload | Owner evidence ingestion, triggers processing |
| POST /api/c/{id}/checklist | Replace requirements and optional index array using current version. Revokes all links |
| DELETE /api/c/{id}/docs/{did} | Remove a document and its page images, retain audit history, replan |
| GET /api/c/{id}/events?version=N | SSE integer version notices. Fetch current case on change. EventSource reconnects automatically |
| POST /api/c/{id}/act | Versioned action. Pass op, version and any relevant index, recipient and hindi boolean |
| GET /api/c/{id}/file/{key} | JPEG using document ID followed by zero-based page, package for preview or download for approved PDF |
| GET or POST /api/drop/{id}/{index} | Require X-Link containing the upload secret. Read minimal status or upload replacement |

Example JSON to create a case

~~~json
{
  "title": "Studio expenses",
  "category": "Reimbursement",
  "requirements": ["Application form", "Payment receipt", "Travel itinerary"],
  "optional": [2],
  "reference": "",
  "date": "",
  "recipient": "Studio accounts"
}
~~~

The optional date is formatted YYYY-MM-DD. Actions are pause, resume, approve, request, revoke or followup. For request, send the zero-based requirement index and a nonempty confirmed recipient. Form a share URL using the app origin and /#drop/{caseId}/{index}/{secret}. No automatic delivery is performed. Do not log case responses. A followup drafts another message without extending expiry.

HTTP errors normally have a detail string. 403 indicates a denied action, 404 an unavailable case or file, 409 a stale version, duplicate or unavailable operation, 410 an expired or invalid link, 413/422 size or input validation, 429 rate or case limits and 503 capacity problems. Refetch the current version before retrying. A successful upload means queued for analysis. Check the event stream and status for verification. A Paused case can be resumed by the owner.

## Owner-only form endpoints

| Method and path | Purpose |
| --- | --- |
| POST /api/forms | Create a case without mandatory checklist items |
| GET /samples/blank, /samples/staff, /samples/claim | Public fictional fixture PDFs |
| POST /api/c/{cid}/form?version=N | Upload multipart file as the single blank form |
| POST /api/c/{cid}/upload | Add evidence and queue a fresh comparison |
| POST /api/c/{cid}/review | Send version and changes keyed by field ID. Each edit supports value, optional normalized box [x,y,width,height] and align. A null edit clears the override. Send selected document IDs to limit evidence. Send approve true on a separate request for final review. |
| GET /api/c/{cid}/form/{kind}?page=0 | original, before, after, png, jpeg, pdf, report, missing or package. Page numbers are zero-based. Package requires owner approval. |
| DELETE /api/c/{cid}/form?version=N | Remove form bytes, decisions and output while keeping evidence |

Read the case via GET /api/c/{cid}. While form.queued is true wait for the version event, then refetch. Check form.error and form.pending before presenting results. Review writes require the latest version. A stale version returns 409.
