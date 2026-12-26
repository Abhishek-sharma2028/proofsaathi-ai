# Synthetic evaluation

Run python evaluate.py. A single local pass over fictional English PDFs. Readable titles use training aliases. These numbers measure regression behavior on controlled layouts only. Rendering, extraction, classification and planning are timed, including cold OCR of a blank scan. The queue, HTTP, database, package assembly and user actions are excluded.

| Measure | Observed |
| --- | --- |
| Readable title classification | 42/42 |
| Labeled field accuracy | 168/168 |
| Missing evidence detection per case | 11/11 |
| Conflict precision | 3/3 |
| Conflict recall | 3/3 |
| Replacement decisions | 2/2 |
| Readiness agreement | 11/11 |
| Upload count baseline agreement | 4/11 |
| Mean time per case | 198.4 ms |
| Cost | Unmeasured |

End-to-end recovery and task completion are tested separately in tests/journey.py. No real-world rate has been measured.

| Case | Expected % | Actual % | ms |
| --- | --- | --- | --- |
| Complete | 100 | 100 | 78.1 |
| Missing receipt | 75 | 75 | 56.6 |
| Wrong type | 75 | 75 | 75.1 |
| Duplicate invoice | 75 | 75 | 75.2 |
| Name mismatch | 75 | 75 | 74.9 |
| Date mismatch | 75 | 75 | 54.9 |
| Unreadable | 75 | 75 | 1549.5 |
| Incorrect replacement | 75 | 75 | 64.0 |
| Correct replacement | 100 | 100 | 55.2 |
| Embedded instructions | 100 | 100 | 50.2 |
| Reference mismatch | 75 | 75 | 48.7 |
