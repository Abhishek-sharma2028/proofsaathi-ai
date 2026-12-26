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
| Mean time per case | 56.0 ms |
| Cost | Unmeasured |

End-to-end recovery and task completion are tested separately in tests/journey.py. No real-world rate has been measured.

| Case | Expected % | Actual % | ms |
| --- | --- | --- | --- |
| Complete | 100 | 100 | 61.4 |
| Missing receipt | 75 | 75 | 33.7 |
| Wrong type | 75 | 75 | 45.8 |
| Duplicate invoice | 75 | 75 | 47.0 |
| Name mismatch | 75 | 75 | 46.4 |
| Date mismatch | 75 | 75 | 45.8 |
| Unreadable | 75 | 75 | 151.4 |
| Incorrect replacement | 75 | 75 | 45.4 |
| Correct replacement | 100 | 100 | 45.9 |
| Embedded instructions | 100 | 100 | 47.3 |
| Reference mismatch | 75 | 75 | 46.0 |
