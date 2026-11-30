# Native desktop end-to-end baseline

## Scope

This is an incremental native end-to-end report, not full product acceptance. It records actual native interactions performed and the remaining per-feature evidence gaps. No Rust tests were executed in this phase.

## Observed native workflow

- Launched the native PySide6 application with a temporary three-page PDF.
- Opened the document and observed page thumbnails and page count.
- Selected page 2 and used Organize → Rotate Selected Pages.
- Observed the tab dirty marker and “Rotate Pages complete”.
- Used Undo and Redo; the dirty state toggled as expected.
- On a second three-page fixture, rotated page 2 and used native Save As to `p0saveasoutput.pdf`.
- Reopened the saved output in a second native document tab; the app reported `Opened E:\aiproj\codex\technopdf\p0saveasoutput.pdf`.
- Independently inspected the saved file with pypdf: 3 pages and page 2 `/Rotate=90`. Source SHA-256 remained `f67106d98d821fee42f3f32c5a8e1037b1eae412f6b217d1d068d296dd53b41b`; output SHA-256 was `c6afa970a16d1d02f715af441d6005f3e288efa9ef895d5291318a63a250fc11`.
- Exercised Organize → Merge PDFs using two files in the native Windows file picker, saved the output, and observed it reopen in a second tab with 3 pages. The first attempt exposed a callback type mismatch after writing the output (`ToolResult` was read as `OperationResult`); the callback was fixed and regression coverage added in `test_merge_action_opens_executor_result`. The repeated native workflow completed successfully.
- Independently checked the repeated merge output: 3 pages; page boxes and order match the 2-page and 1-page inputs. Input hashes: `p0-left.pdf` `97c260ea6dd65faf017acd368db9689fba34588e77ea3f9fc8b64f7e5cdbc2f4`, `p0-right.pdf` `fa5afd59dae17bd262ee5ffd69d1ea7ea00fd81dec985cbe857ab8de43bbb553`. Output `p0mergedfixed.pdf` SHA-256: `8f69db9704a419be740cc93a5f5f393c3f30d38522fef67af1881131608641ad`.
- The first fixture used for rotate/undo/redo/discard was independently checked as 3 pages with rotations `[0, 0, 0]` after discard.

These checks verify one edit/history workflow and one merge workflow. They do not verify every existing action natively.

### P1 creation and page operations (2026-11-30)

- Implemented `create_blank_pdf`, `insert_blank_page`, and `duplicate_pages`, with safe atomic output, bounded dimensions/count, executor dispatch for edits, and native New Blank PDF / Organize actions.
- Automated verification: focused `tests/test_operations.py tests/test_sessions_executor.py tests/test_ui.py -q` (35 passed before adding the executor integration case); full `pytest -q` (77 passed); Ruff check/format and mypy passed. Tests inspect generated page boxes, inserted/duplicated page order, source preservation, and executor undo/redo.
- Native File > New Blank PDF created and opened `p1create.pdf` as one Letter portrait page. Organize > Insert Blank Page changed 1 → 2 pages; Duplicate Selected Pages changed 2 → 3. Ctrl+Z returned to 2; Ctrl+Y restored 3.
- Native Save As wrote `p1edited.pdf`; File > Open reopened it in a second tab. The UI reported `Opened E:\\aiproj\\codex\\technopdf\\p1edited.pdf`, displayed `Page 1 / 3`, and showed three thumbnails plus a rendered page.
- Independent pypdf inspection confirms `p1create.pdf` has one 612×792 pt page and `p1edited.pdf` has three 612×792 pt pages. PDFium reopened and rendered all three pages. Source SHA-256 remained `b37a58fb510237b6b60b1e610deecd3eb013ff71836b831faf66958f83affbe3`; saved output SHA-256 is `1c1ff870b8f82fd492c3cc996d6e09856e92562044e8415b513aa975dd87a13a`.

### P2 text and image creation (2026-11-30)

- Native File > Create PDF from Text created `p2text.pdf`; the page rendered the entered text.
- Native Organize > Add Text to Current Page appended “Added text native check”. Add Image to Current Page selected `p2image.png` and placed the image on the page. Both appeared in the live page view.
- Save As wrote `p2added.pdf`. File > Open reopened it in a second native tab; the app rendered both added objects.
- Independent pypdf inspection confirms one page with both text strings and `/TPImage`; PDFium independently reopened and rendered the output at 306×396 pixels.
- Source `p2text.pdf` SHA-256 remained `3c8fddc79e5db7220c35073f61fd59221f5a3e8de1a69a5a38e0758a9d0e7363`; output `p2added.pdf` SHA-256 is `eb1cdc07909cf15e00e0dbf54af692738809ab28f5e1f87605938c1cbbeebfe4`.
- Limits: plain text uses Base-14 Helvetica/WinAnsi; image creation supports bounded PNG/JPEG only and flattens transparency to white. No full upstream font or creation parity claim.

### P3 added-content editing (2026-11-30)

- Opened `p2added.pdf` in the native app. Organize > Add Text created “P3 editable text”; Organize > Edit Added Text replaced it with “P3 revised text”. Organize > Move/Resize Added Image changed the standalone `/TPImage` placement. Ctrl+Z restored the prior image geometry; Ctrl+Y restored the new geometry.
- Saved as `p3edited.pdf` and reopened it in a second native tab. The app rendered the page with the revised text and the resized/moved image.
- Independent pypdf inspection confirms one page, retained earlier content, “P3 revised text”, and image matrix `[96, 0, 0, 64, 150, 100]`. PDFium rendered 612×792 pixels; the image’s blue pixel bounds are x=158–237, y=636–683. Source `p2added.pdf` SHA-256 `eb1cdc07909cf15e00e0dbf54af692738809ab28f5e1f87605938c1cbbeebfe4` is unchanged; output SHA-256 is `a7b10f4a91fd873dd2d771c15af4b5843e81d57eff6959d4067bd8de988ff69f`.
- Follow-up canvas selection test after the HiDPI coordinate correction is **unverified**: the Windows common file dialog stopped accepting captured-window input before the PDF could be loaded. The earlier native edit/save/reopen test above predates this correction and does not prove selection outline alignment.
- A real-PDF Qt integration test now invokes Organize > Inspect Page Content, verifies extracted source text and the read-only limitation are shown, and confirms the document session revision does not change. This is automated/offscreen Qt evidence, not a fresh native Windows interaction; see `tests/test_ui.py::test_inspect_page_content_action_shows_real_revision_inventory`.
- Automated real-PDF Qt test `tests/test_ui.py::test_supported_image_canvas_click_selects_unrotated_source_image` verifies the selection outline maps the clicked image bounds. `tests/test_creation.py::test_page_content_inventory_lists_text_and_image_with_revision_scoped_handles` routes move/resize through `image_transform_selected`, checks updated geometry, and confirms stale handles refuse without output. Native Windows E2E for this generalized selection/transform workflow remains unverified.
- This verifies only TechnoPDF-added Helvetica/WinAnsi text and a standalone image placement. It does not verify coordinate-aware canvas selection or source-authored text/image editing.

## Existing automated evidence (from project status)

For executor-backed file-command wiring and the merge callback regression, `pytest -q` passed (68 tests), Ruff check and format passed, and mypy passed for 20 source files in the existing Python 3.12 environment. Native Save As/reopen covers rotation and native merge is now verified. Individual native runs for split, extraction, search, text export, image export, delete and reorder remain outstanding. `uv` resolver refresh and pinned Rust differential tests remain blocked by unavailable cached registry/Git dependencies, as recorded in STATUS.md.

## Required next E2E suite

For each supported UI workflow: capture screenshot(s), identify the action and input fixture, record source/output SHA-256, reopen output independently, validate page tree/text/images/annotations as appropriate, render in PDFium, and verify source bytes unchanged. Include create/save/reopen, open/edit/save-as/reopen, text/image edits, annotations, forms, undo/redo, merge/split/export, encrypted and malformed input, and signed-document refusal/preservation cases as features are introduced. A feature is E2E-complete only when backend, native UI, saved output, independent validation and source-preservation assertions all pass.

### Native search and text export (2026-11-30)

- Opened the three-page `p0-actions.pdf` fixture in the native app. View → Search Text for `BETA` returned `Page 2: BETA`.
- Organize → Export Text completed through the native save dialog. Independently read `p0-export.txt`: `ALPHA`, `BETA`, and `GAMMA` appear in page order.
- Source SHA-256: `9D25D88A41138C088EB24942BD1320630657E4EAF3774A05921523887FC9E508`; unchanged during these read/export operations.
- Native image export completed as PNG at 150 DPI; `revision-000_page_0001.png` independently decoded as 625×1042.
- Native split with blank ranges produced three one-page PDFs containing `ALPHA`, `BETA`, and `GAMMA` in order. Native extraction of selected page 2 opened a one-page output containing `BETA`.
- Native page reorder completed with sequence `3,2,1`; `p0-reorder.pdf` independently contains `GAMMA`, `BETA`, `ALPHA`. Native deletion changed the UI from three pages to two; `p0-delete.pdf` independently contains `GAMMA`, `ALPHA`. Source remains three pages in original order.
- Split and image outputs landed beside the source during this run, but I could not establish that the folder chooser accepted the intended directories. Repeat folder selection through explicit navigation before treating destinations as verified.

## Native Windows check — selected image rotation (2026-11-30)

- Launched TechnoPDF Studio from the workspace Python 3.12 virtual environment; the native window and File/Edit/View/Organize menus were visible.
- Attempted to open the existing workspace fixture `p3edited.pdf` through File > Open. The Windows common dialog exposed the file-name field in its accessibility tree, but automation input was not accepted by the control. The dialog was canceled without opening or modifying a PDF.
- Result: native selection, rotation dialog and save/reopen are **not verified** in this run. The corresponding real-PDF offscreen Qt dialog cancel/success test and service/executor PDF output checks pass. This native attempt does not replace the existing successful native P3 workflow for added text and image move/resize.
- Follow-up 2026-11-30: relaunched the native app and retried opening `p3edited.pdf` by navigating the common dialog to the workspace and entering the fixture name. The common dialog continued to ignore filename input; it was canceled and no document was changed. Native image rotation/replacement remain unverified.
