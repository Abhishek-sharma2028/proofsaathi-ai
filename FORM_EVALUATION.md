# Form benchmark

Run python evaluate_forms.py from the repo root. Four held-out fictional layouts permute five hand-labelled targets. Each uses two generated text PDFs, a near-name conflict, a missing phone, a nominee distractor and an issue date. No template IDs go to the detector. This small, developer-authored benchmark is not an estimate of real-world accuracy.

| Layout | Detections | Correct values after review | Elapsed |
|---|---:|---:|---:|
| offset | 5 | 5 | 0.288 s |
| stacked | 5 | 5 | 0.137 s |
| lines | 5 | 5 | 0.150 s |
| scan | 5 | 5 | 0.552 s |

Local median 0.219 s including evidence parsing, field detection, simulated human answers, rendering and verification. Timings include cold model loads and exclude network and human delay.

- Detected 20/20
- Mapped 20/20
- Extracted 16/16
- State 20/20
- Conflict 4/4
- Missing 4/4
- Placed 20/20
- Recovery 8/8
- Completed 4/4

Detection requires one center in the expected region. Mapping checks the exact canonical key. Extraction compares the full candidate set for nonempty targets. State checks every initial decision. Conflict and missing are positive-case recall. Placement requires the expected final value and changed pixels inside the independently drawn target without a verification rejection. Recovery measures resolving known missing and conflicting entries with supplied answers. Completion requires all five placements and no outstanding flags. No human transcription quality, handwriting or broad layout generalization is measured.
