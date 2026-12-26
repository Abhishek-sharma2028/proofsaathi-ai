# Smart Form Filling

## Owner workflow

Start from the home page without a checklist or attach one blank form to an existing case. A separate document checklist can be imported or revised at any point. Form approval requires resolution of the detected gaps and 100% mandatory checklist coverage if a checklist exists. The checklist's own approval remains separate. Neither measure predicts reimbursement or eligibility.

1. Upload a blank PDF, JPG or PNG up to 5 MB and 12 pages. A case can have one active blank. Keep a local copy when replacing it.
2. Use Add documents to add evidence or select existing owner files. Newly uploaded owner files join the selection. Files received through restricted links are evaluated for their requested checklist item only.
3. Click an overlay or a field row to open the evidence. Each candidate links to the source page. Green shows a mapped or confirmed value, amber asks for review, red flags a gap or conflict, and grey marks optional or reserved areas.
4. Check for undetected fields, confirm spelling and dates, edit the values and adjust printed field positions as percentages of the displayed page. Undo and redo work for individual value edits in the current browser view. Reloading preserves saved decisions and resets the undo stack.
5. Download a clearly named draft at any time after successful rendering. Approve to unlock a reviewed PDF and optional combined package. PNG and JPEG export the current page. JSON reports describe field evidence, missing values and decisions. Handle them like the documents themselves.

## Processing and verification

- FastAPI checks case ownership. Blank bytes and reviewed output use separate keys in the existing private files table. Additive case JSON stores fields, normalized boxes, widget names, optional flags, suggested values, evidence, the last 200 edit decisions and verification state. There is no destructive migration.
- The layout reader prefers standard PDF widgets. On pages without widgets it combines PDF text coordinates or bilingual OCR with OpenCV contours, line detection and spatial label matching. Coordinates are relative to the visible page. Each scan is rendered with bounded dimensions. Screen zoom never changes the export.
- The existing classifier and extraction worker read evidence. A bounded mapper compares normalized aliases, role context and exact custom labels. Only candidate values for detected keys enter the form state. Evidence works best with one labeled value per line, such as Employee code followed by a colon and the value. OCR values need confirmation. No generative model supplies missing details. The sample uses the same APIs and extraction tools.
- Conflicting, ambiguous or invalid values stay blank. A manual edit takes precedence over subsequent mapping. Review new evidence for any change to a previous decision. The worker persists progress and discards stale results by version. New evidence or edits revoke approval and regenerate output. The Activity tab streams committed events.
- Native text uses real widget values and embedded appearances. Other pages use positioned PDF content with adaptive sizing. Noto Sans Devanagari and HarfBuzz handle Hindi values. The verifier renders the original and result with PDFium, checks widget values and pixel differences in the intended regions and looks for changes outside them. A failed placement gets a smaller type retry. Persistent failures are withheld and flagged. A render failure pauses the form for explicit retry.
- Page comparisons are placement checks. They cannot guarantee that the inferred label, identity, glyph or selection is correct. A user must review every page. Human signature and declaration areas must be handled separately.

## Limits

Standard text widgets, simple checkboxes, basic native radio groups, clean lines, rectangular boxes, simple cell runs and readable typed text work best. Pages with a mixture of widgets and printed fields prioritize widgets. Complex tables, nested fields, handwriting, unknown scripts, unusual date conventions, rotated text, perspective photos, poor contrast, vertical text and unlabeled areas may be missed or misinterpreted. Box editing applies to simple printed fields. There is no arbitrary field creation, general table reconstruction, photograph insertion, electronic signing or automatic filing. A standalone unknown label can be reviewed manually. Hindi OCR, mixed-language extraction and translated controls are partial. Known active PDF features, non-widget annotations, encrypted forms, XFA and populated fields can lead to rejection. Detection is capped at 100 fields. Combined exports allow 36 readable supporting pages and 20 MB of page images. They use rendered supporting pages, not original attachments. Use only fictional records in this public demo.

## Operations

The same Docker service runs one web process and a single isolated parsing worker. The Render build uses runtime.txt. Run the existing migration twice against a disposable database when testing upgrades. The app requires DATABASE_URL on Render. Check /health, then test an owner upload, reload and export. Verify the model file, web/dev.ttf and tessdata assets are in the build. Run the tests in README.md. For rollback, redeploy the previous working commit 8ccd2df on the existing service without replacing PostgreSQL. Pause writes to form cases during rollback because that version cannot refresh form outputs. Restore the form-aware version and explicitly recheck affected cases before export.

Source assets include [Noto Sans Devanagari](https://github.com/google/fonts/tree/main/ofl/notosansdevanagari), instantiated at regular weight, with [OFL](web/OFL.txt), and [Tesseract fast Hindi and English weights](https://github.com/tesseract-ocr/tessdata_fast) with their [license](tessdata/LICENSE).
