# Native desktop end-to-end baseline

## Native MVP image gestures and text insertion (2026-12-03)

- Created a disposable one-page Letter PDF and PNG image under `_mvp_ui_fixture/` and opened the PDF in the native Windows application.
- Organize → Add Image to Current Page inserted a visible image. At 100% zoom the page was clipped vertically and a click outside the displayed page reported “No supported image at that point.” After Fit Page, Select Supported Image by Click selected the inserted image; dragging its body moved it, dragging the lower-right handle resized it, and Organize → Delete Selected Image removed it after confirmation.
- Organize → Add Text to Current Page inserted visible “MVP native text”; the status bar reported “Add Text complete.”
- These are direct native UI observations on the disposable in-memory document. No Save As or saved-output reopen was performed in this pass; those persistence checks are covered by the real-PDF Qt integration workflow below. The earlier coordinate-mapping miss on `p3edited.pdf` is superseded for image gesture verification by this successful fitted-page interaction.
- Full automated suite on this workspace: **115 passed**. Ruff check passed, Ruff format check passed (66 files), and mypy passed (21 source files).

## MVP native selection check (2026-12-03)

- Launched the workspace TechnoPDF Studio entry point through the Windows app surface and opened the existing `p3edited.pdf` fixture. The native window showed its single rendered page, thumbnails, and the Organize editing actions.
- Enabled **Select Supported Image by Click**. The computer-use coordinate action did not land on the image within the canvas; the app reported “No supported image at that point.” A second coordinate attempt was blocked by a target-window mapping error.
- No edit was committed and no output was written. This is a failed verification attempt, not evidence of a product selection defect or a successful native image-edit workflow. The service/offscreen Qt tests remain the available evidence for the supported selection path.
- Result: the earlier click-selection attempt failed due to the page being clipped and is superseded by the later successful fitted-page gesture check above. Native save/reopen remains open. The initial automated run had 102 passed; the current workspace run has 115 passed.

## P3 Qt mouse-event and persistence recovery (2026-12-03)

- Added-text drag coverage now exercises a real `_PageCanvas` mouse press/move/release sequence. `test_canvas_drag_moves_added_text_with_preview_cancel_history_and_save_reopen` verifies live preview, one committed revision, unchanged neighboring and source-authored text, Escape cancellation, undo/redo, a second move at 130% zoom, native Save As action, close/reopen, pypdf extraction/bounds, PDFium rendering and unchanged source hash.
- The paired service test verifies `text_transform_added` moves only the matching TechnoPDF-tagged text block, preserves other content and rejects stale handles and unsupported page geometry. This does not support dragging source-authored text.
- A fresh native Windows attempt on the previous selection path created two visible added-text blocks and enabled Organize → Select Text to Move/Replace by Click. Both clicks reported “No text run at that point”; no drag or save/reopen succeeded. The handler was changed to hit-test TechnoPDF-tagged blocks before requiring generic extracted text runs. The regression test removes generic text-run inventory and confirms added text can still be selected and dragged. A fresh native retest could not be completed because CUA rejected clicks as outside the app window. Native status after the fix is therefore unverified, not passed.
- Final automated checks after the fix: full pytest **117 passed**; Ruff check passed; Ruff format check passed (66 files); mypy passed (21 source files); manifest JSON and `git diff --check` passed. `uv build --offline` passed and produced the sdist and wheel.

- Reproducible Windows launch command: `.venv\Scripts\technopdf-studio.exe p3edited.pdf` (the native attempt in this session launched the same project entry point through the Windows app surface).

- Added real Qt mouse press/move/release interaction tests on `_PageCanvas`; they deliver events to the widget instead of calling the selection or gesture handlers directly. Image selection and outside-click deselection passed at 50%, 100%, 150% and 200% zoom for portrait and landscape pages, with scrollbar offsets at higher zoom. Pixmap device-pixel ratios 1.5 and 2.0 passed using device-independent widget coordinates. Rotated pages and nonzero CropBox origins fail with the explicit supported-geometry refusal and do not select or mutate content.
- The integrated real-PDF Qt workflow selected an image, resized it by mouse drag, verified revision change, undo and redo, selected and replaced an isolated Courier WinAnsi source line on a separate page, invoked the actual Save As QAction/handler with a controlled dialog result, closed the tab and reopened the saved output through `MainWindow.open_path`.
- Independent checks after reopen: pypdf finds two pages and the replacement `VWXYZ` (not `ABCDE`); content inventory reports the image bounds `(40, 480, 140, 560)` on page 2; PDFium renders the page at 612×792; the original source SHA-256 is unchanged. The Save As handler's output and atomic session behavior are exercised without bypassing it.
- `docs/evidence/p3/qt-image-selected.png`, `qt-image-resized.png`, `qt-text-selected.png`, and `qt-saved-reopened.png` are window captures from this Qt integration run. They are application-widget captures, not Windows desktop screenshots.
- The earlier coordinate mismatch is not enough to explain the new native text-selection failure: the pointer was visibly over each text block, but selection still failed. The Qt tests verify the application-side local-coordinate path and added-text drag behavior. They also caught and fixed two genuine defects: outside-click deselection was missing, and tab close removed the working revision before closing PDFium's file handle.
- Result: Qt selection/edit/save/reopen and tagged added-text dragging are verified. Native text dragging is not verified and the current manual attempt fails at hit testing; MVP remains in progress. Latest gate totals are recorded in `STATUS.md` after rerun.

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

## Native Windows UI shell check — 2026-12-03

- Launched the workspace app with the existing `p3-textmove-mvp.pdf` fixture through `python -m technopdf`.
- Accessibility inspection confirmed the compact Menu/Home/Open header, movable PDF tab, Read/Edit/Convert/E-Sign navigation, command search, narrow tool rails, lower-edge page/zoom controls, and the single-page selector.
- Opened the Home surface and confirmed it exposes Open PDF, New Blank PDF, Create from Text, and Create from Images. Opened the Properties inspector and page thumbnails rail. No document operation was invoked; the fixture was not modified or saved.
- Reviewed the live application screenshot against the supplied PDFCraft reference. The document tabs now occupy a separate top row with Home and Open; compact workspace navigation is below. Continuous/two-up modes and icon treatment still differ. This is a shell slice, not a visual parity claim. The live screenshot was not archived as a repository artifact.
- Automated regression gates: full suite **122 passed**; Ruff check/format and mypy passed. Other native Windows workflows remain unverified.
- A later read of the live window unexpectedly showed an unsaved Insert Blank Page dialog. No further interaction or save was performed; this state was not caused by the read-only screenshot/AX calls as far as the available evidence shows.


## Native multipage reading — 2026-12-03

Launched `.venv/Scripts/python.exe -m technopdf docs/evidence/reading-2026-12-03/reading-fixture.pdf`. Through CUA selected Two-page, observed rendered page 1 and page 2 side by side; selected Continuous and scrolled the canvas, observing page 2 below page 1. Tab remained clean with six pages. SVG tool icons visibly rendered. Initial unmaximized window extended below screen; maximized before controlling the lower-edge selector. An element click lacked input geometry; fresh screenshot coordinates were used. No Insert Blank Page or Text Position dialog appeared in this controlled sequence. Their earlier cause remains unresolved.

Offscreen Qt tests separately cover all four modes, cover pairing, spread navigation, single-page return, stale render handling, indicator reentrancy, exclusive selection and delayed-command page/revision capture. Additional real-PDF inspector test changes font size, deletes added text, undoes, saves and independently reopens the output while preserving source bytes. These automated checks do not establish native Windows text-property UI completion.

## Native editing retest availability — 2026-12-04

- Attempted to launch `.venv\Scripts\technopdf-studio.exe p3-textmove-mvp.pdf`. Windows reported the TechnoPDF process with a nonzero main-window handle, but the available CUA window inventory exposed only ChatGPT, Podman Desktop and Chrome. `getApp` rejected the Windows handle because it was absent from that inventory.
- No native UI action was sent and no document was saved or changed. Native text-selection and text-property/save workflow remain unverified in this pass. The real-PDF offscreen Qt tests remain the current evidence; they are not substituted for native Windows evidence.
