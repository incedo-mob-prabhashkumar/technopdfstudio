# Proposed Web Implementation Plan

**Status:** Product owner approved the separate Angular/TypeScript/CDK/PDF.js client and optional FastAPI/Pydantic adapter on 2026-12-03. Work remains gated by milestone. The native desktop stays independent, and AI/BYOK/MCP remain suspended.

## Milestones

| Phase | Scope | Exit gate |
|---|---|---|
| W0 — Service boundaries | Map UI-to-command paths; separate reusable application services from Qt handlers; inventory command schemas, file-root requirements, revisions, undo/redo, and renderer interfaces | Reviewed architecture and workflow matrix; no desktop regression; source paths and pinned commits recorded |
| W1 — Optional API adapter | Versioned FastAPI adapter around an allowlisted subset of `ToolExecutor`; create/open/inspect/list/close, revision, commands, undo/redo, download | Per-request identity and document ownership enforced; structured errors; tests for auth, ownership, revision conflicts, paths, and lifecycle; desktop remains server-free |
| W2 — Angular shell | Separate Angular app, shared design tokens, tabs, navigation, search, panels, themes, and status controls | Real running app screenshot compared with the supplied reference; controls reach real API/UI actions; no dashboard mockups |
| W3 — PDF.js and layouts | PDF.js workers, single/continuous/two-up/two-up-continuous, page navigation, zoom, coordinate mapper and HiDPI handling | Rotation, CropBox, scroll, zoom and device-pixel-ratio tests; bounded render/cache behavior; differential screenshot review |
| W4 — Creation and organization | Create, inspect, thumbnails/grid, merge, split, rotate, reorder, delete, extract, insert | Commands use the shared executor; outputs reopen and page order/boxes/text are independently checked |
| W5 — Interactive editing | Text/image overlays using authoritative engine bounds; selection, drag/resize/delete; explicit backend refusal mapping | Browser gestures issue typed commands with expected revisions; output is saved/reopened and independently validated |
| W6 — History and persistence | Undo/redo, revision display, save/download, reopen | Conflict and rollback tests; source preservation; independent PDF parse/render; browser and desktop execute equivalent operations |
| W7 — E2E, security, deployment | Playwright workflows, dependency/license review, upload/resource limits, packaging and deployment modes | Security review and clean-environment E2E; no self-hosted release until auth/isolation gates pass |
| W8 — Browser-only evaluation | Assess WASM/PDF library feasibility for separately selected basic operations | Written support matrix and performance/security evidence; no claim of offline capability before verification |
| W9 — Optional AI/MCP | Separate future authorization only | Not part of this proposal's MVP or implementation phases |

### W1 implementation slice — 2026-12-04

- Added `technopdf.api.create_app`, an opt-in factory. The desktop entry point does not import or start it. `generate_local_api_token` supplies a cryptographically random token for a local run.
- Local browser API supports streamed PDF upload/open, blank PDF creation through the existing typed executor, owned-session list/inspection, page object inventory, tool discovery, executor-backed commands, revision-checked undo/redo, download, and close.
- Every route requires a per-run bearer token. Peer address, Host and Origin are limited to loopback. Session IDs are opaque; owner checks apply to document routes. Upload streaming enforces a 256 MiB limit while writing, and instances cap sessions at eight and uploads at 10,000 pages. No client path is accepted.
- Mutations and session close require an explicit client confirmation flag which the adapter converts into a short-lived, one-use `ToolExecutor` approval bound to command arguments and document. Close also checks the expected revision. Revision conflicts and failures return stable error codes without paths or tracebacks.
- Runtime dependencies are isolated under the `web` extra. Remote/self-hosted deployment is not supported; authentication, worker isolation, resource limits and independent security review remain required before that changes.
- API tests cover token/host/origin rejection, upload and session ownership, explicit approval, stale revisions, blank creation, download and close. They require the optional `web` extra and `httpx`; run `uv sync --extra web` before the web gate.
- W1 validation on 2026-12-04: 8 API tests passed with the optional web dependencies installed; project pytest, Ruff and mypy results are recorded in `STATUS.md`. Tests inspect the generated OpenAPI schema and verify executor routing.
- W1 is complete for the local adapter. API throughput/deadline isolation and image-byte upload routes are outside this slice. W2 can consume the current lifecycle, inventory, tool and command endpoints; no self-hosted service is approved.

Phases are gated sequentially and may be split. Do not implement the whole web application in one change.

### W2 implementation slice — 2026-12-04

- Created a separate Angular 22 client with Angular CDK, in-memory API token handling, draggable session tabs, workspace navigation, command search, collapsible Properties/Pages panels, light/dark toggle, and responsive document-first shell.
- Added the loopback-only `technopdf-local-api` command. It binds to `127.0.0.1`, uses one worker, disables request access logs, creates a random per-run bearer token, and displays that token once in the local console. This remains an opt-in local developer workflow, not a desktop server or remote deployment mode.
- Browser workflow used the real API: connected, created a blank one-page PDF after the UI confirmation, observed its tab/properties/status, then closed it after confirmation. The session was removed. Empty state and no-render placeholder clearly identify the pending PDF.js phase.
- Production Angular build passed. A browser visual check found and fixed icon paths that did not match the copied licensed asset set; a subsequent screenshot showed the shell with valid icons. No screenshot was archived and no exact pixel-parity claim is made.
- W2 shell is complete. W3 PDF.js and page layouts are next; W2 does not claim PDF preview or browser editing.

### W3 implementation slice — 2026-12-04

- Added PDF.js 6.x browser rendering with a separately loaded worker and the package's CMaps, standard fonts, WASM and ICC data. The viewer uses PDF.js page viewports for page geometry, bounded HiDPI canvases, two concurrent render tasks, visibility-based rendering and an eight-canvas retention limit. Loading and render tasks are cancelled on replacement/destruction; XFA is disabled and preview is capped at 1,000 pages while download remains available.
- Added single, continuous, two-up and two-up continuous layouts, spread-aware navigation, direct page selection, fit-width and zoom. Continuous scroll updates the current page from viewport overlap. The shell adapts to narrow screens and hides Properties by default there.
- Validation: `npm run build` passed (initial bundle 399.87 kB; PDF.js lazy chunk 446.90 kB); `npm audit --omit=dev` found 0 vulnerabilities. Browser E2E against the local API loaded a six-page PDF, rendered page 1, scrolled continuous mode to page 3, switched layouts, navigated two-up mode to page 5, zoomed to 110%, fitted the page, and closed the session. Screenshot review found and fixed continuous-scroll current-page tracking and narrow-screen overflow. The rotated/nonzero-CropBox fixture was created but the browser file-picker bridge could not load it; geometry cases, DPR variation, screenshot comparison and automated browser coverage remain open. No full W3 acceptance or PDFCraft parity claim is made.
- PDF.js is a reader integration only. Browser editing, save/reopen, and broader security/dependency review remain open.

## Web feature breadth benchmark

The user identified `E:\tools\pdfcrafy\pdfcraft` as the target web product. Read-only inspection of its working tree at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793` found an app-centered PDF studio, a searchable tool drawer/catalogue, multi-document state, undo/redo, client-side PDF processors, and a workflow editor marked Beta. Its README advertises 90+ tools; the current `src/config/tools.ts` contains 132 configured slugs, `src/lib/pdf/processors/` contains 120 files, and `src/components/tools/` contains 122 directories. These are repository inventory counts, not proof that every listed feature is complete or release-tested. Representative merge/split, OCR, redaction, and feature-component tests exist; the tool inventory is broader than those tests.

The reference is licensed AGPL-3.0. It remains read-only and no source code, assets, or processor implementations are copied into this Apache-2.0 project. Its documented browser-only WASM/pdf-lib processing model also differs from TechnoPDF's approved Angular frontend over the shared local Python engine. Use the reference for product categories and workflow expectations; implement each supported behavior through TechnoPDF's own typed services and verify it independently.

### Current web capability map against the reference

| Reference workflow family | TechnoPDF web status |
|---|---|
| Open/read, page navigation, zoom and layouts | Implemented reader slice; rotation/CropBox and DPR browser evidence remains open (W3). |
| Blank creation and download | Connected to the local API. |
| Page insert, duplicate, reorder, rotate and delete | Web controls now call the existing approval-checked session executor and refresh the rendered document; browser E2E and independent output checks remain to be recorded. |
| Undo/redo and added text | Web controls now call revision-checked history and `text_add`; manual coordinate entry is used, not canvas placement. Browser E2E and independent output checks remain open. |
| Merge, split, extract, text search/export, PDF/image conversion | Python file commands exist, but there is not yet a web upload/output workflow for them. |
| Existing text/image selection, transforms and replacement | Bounded Python services exist; browser selection/gesture UI and image upload contract are not implemented. |
| Annotations, forms, signatures, redaction, encryption, OCR, accessibility, optimization and Office conversion | Not implemented in the TechnoPDF web workflow; these require individual backend, security, interoperability, and license gates. |

The benchmark is a staged breadth target, not a promise to reproduce its catalogue in one milestone. Every product control must have a working executor/service path and a documented support boundary; no catalogue placeholder is treated as a finished feature.

### W6 reference-style toolbox and navigation — 2026-12-04

Inspected the user-run `http://localhost:3000/en/studio/` instance: it presents a searchable Studio Toolbox with All/Featured/Favorites/Recent views, category filters, document tabs, undo/redo, export controls, and per-tool settings drawers. TechnoPDF now has a responsive toolbox panel with search, category/shortcut filters, in-memory favorite/recent lists, and 20 cards mapped to existing working commands. Home/Organize/Edit/Convert/Secure now select their corresponding properties/pages/objects/convert/security panels. The Convert panel exposes extract, split, merge, find, text/PNG export and download using visible in-app input and confirmation dialogs. The Secure panel says explicitly that protection tools are not implemented. This maps the studio shell and currently supported workflows; it does not reproduce all 132 tools or their backend behavior.

Validation: Angular production build passes; live browser check confirmed toolbox filtering/favorites, workspace panel changes, in-app extraction input, and the menu-created PDF flow. Sass component stylesheet budget warning remains (13.49 kB versus 12 kB warning threshold); CSS for the larger toolbox is in the shared stylesheet. No AGPL source or asset was copied.

### W4/W5 first web action slice — 2026-12-04

- Added web actions for blank-page insertion, current-page duplication, one-step page reordering, 90-degree rotation, deletion, added text, undo/redo, and download/save. Page/content mutations use existing API endpoints backed by the shared typed `ToolExecutor`, fetch the latest revision before dispatch, and reload the authoritative session PDF afterward. Mutations and history changes require user confirmation.
- Added confirmed merge of 2–8 open sessions in tab order and page extraction into a new session. Both resolve only server-owned current session paths, check expected revisions, keep source sessions/files intact, enforce the API aggregate page cap, and dispatch existing `doc_combine`/`page_extract` executor commands. The UI accepts unique one-based page numbers and ranges for extraction.
- `npm run build` passed (initial bundle 407.90 kB; PDF.js remains a 446.90 kB lazy chunk). Focused local API tests: `pytest tests/test_api.py -q` **10 passed**, verifying approval, revision and source-preservation behavior for merge/extract and reopening outputs. Full Python suite: **143 passed**; Ruff check/format and mypy (26 source files) passed. Browser UI E2E and standalone output inspection remain open. This is not W4/W5 completion; split/export, image upload/gestures, object inspection and native/browser parity remain open.

## Proposed dependency groups

- Angular, Angular CDK, TypeScript and Playwright for the client and browser E2E.
- PDF.js and its worker for browser display only; rendering does not make PDF edits persistent.
- FastAPI and Pydantic for the optional Python adapter and contract generation.
- Existing Python PDF libraries, sessions, executor, and operation contracts for all authoritative mutations.

Pin versions only after W0 dependency and license review. Keep all new packages out of the desktop installation unless a desktop capability requires them.

## Risks and gates

- **Repository policy conflict:** current `AGENTS.md` forbids browser frontend and FastAPI. Explicit policy amendment is a W1 prerequisite.
- **Session ownership:** `DocumentSessionManager` is process-wide and has no principal/tenant field. Add a server-side owner map before remote use; never trust a client-supplied document UUID as authorization.
- **File commands:** current file command models carry paths and approved roots. A web client must send bytes or opaque upload IDs; the server derives controlled temporary paths and roots.
- **Command surface:** do not expose every internal tool. Maintain an explicit web allowlist; enforce policy in the executor on every request.
- **Large/hostile PDFs:** parser isolation, CPU/memory/time limits and cleanup require design and testing before remote deployment.
- **PDF.js fidelity:** its browser render is not the authoritative edit geometry. Use engine-provided object bounds and document supported/refused structures.
- **Generated contracts:** add compatibility checks so the TypeScript client cannot silently drift from Pydantic schemas.

## Approval boundary

The platform extension is approved for incremental local product delivery. Remote deployment is not approved by the local API implementation and remains gated on authenticated ownership, worker isolation, resource limits and review.


### W4 breadth check and next web slice — 2026-12-04

The complete reference slug inventory is recorded in `docs/WEB_FEATURE_PARITY.md`. It shows the current app is a narrow functional slice, not full catalogue parity. Added API-backed split-range outputs, text search/export, 150 DPI PNG page export in a bounded ZIP, plus clear reconnection when the per-run API process/token is no longer valid. Focused API artifact tests and Angular build passed; browser UI verification for these prompt-driven commands and the remaining W4 output workflows is still open. Continue in vertical slices from existing typed operations, followed by image upload/editing, with independent artifact checks for each. Security-sensitive reference entries such as digital signing, encryption, forms and redaction require their own backend and review gates.


### W5 image and shape action slice — 2026-12-04

Connected the PDF open control to a clear loopback-connection state, added bounded PNG/JPEG uploads through the shared `image_add` command, exposed a page object inspector with guarded image transform/delete actions, and added tagged rectangle/ellipse/line vector content through `shape_add`. Existing image operation refusal behavior remains in force for ambiguous or unsupported page structures. Browser E2E verified opening a PDF, inserting an image, moving it from x=72 to x=90 (inspector bounds updated), adding an ellipse and listing both objects. The transform dialog has an explicit accessible label. Full pytest passed (148 tests) with loopback access; Ruff check/format and mypy passed; Angular production build passed with a Sass budget warning. This is a partial editor slice and does not satisfy the 132-tool benchmark.

### W5 continued — links and tagged shape editing — 2026-12-04

Added a PDF `/Link` annotation placement workflow with a visible rectangle editor, HTTP/HTTPS/mailto allowlist, page bounds, confirmation and session revision checks. Safe external links survive supported TechnoPDF rewrites and appear as keyboard-accessible, safe-target PDF.js overlays in the same workspace. The page object inspector now exposes move/resize/delete for newly added tagged shapes, preserving saved stroke/fill/line-width metadata; legacy tagged shapes lacking those saved styles can be deleted but do not expose transform. Arbitrary source-authored shapes and unsupported PDF annotation actions remain refused.

Source behavior was inspected in PDFCraft's studio command/options files at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793`; no AGPL source/assets were copied. Full `pytest -q`: **150 passed** (loopback enabled); Ruff check/format and mypy passed; Angular production build passed (451.18 kB initial total; 446.90 kB lazy PDF.js chunk) with existing 13.49 kB / 12 kB Sass warning. Browser E2E verified link creation/listing/overlay target and shape add/move/delete with updated object bounds. The user-facing parity audit still lists unsupported PDFCraft workflows.

### W7 — Page-number workflow — 2026-12-04

Inspected the reference `page-numbers` catalogue entry and studio options at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793`. Added a clean-room, typed shared-engine operation that writes centered bottom page-number text to every page in one atomic mutation. The web flow accepts a start number and optional prefix/suffix, then uses fixed Helvetica sizing and margin. Rotated/complex coordinate spaces, page-range selection, custom styling and preview are not supported.

Service and focused API tests pass, including approval gating, one revision, download/reopen and extracted page labels. Live browser E2E applied `Page 4 demo`; the refreshed object inspector showed the tagged text and bounds. Full pytest: **153 passed**; Ruff check/format and mypy pass; Angular production build passes. This remains partial PDFCraft `page-numbers` support only.

### W8 — Images-to-PDF web workflow — 2026-12-04

Compared PDFCraft's `jpg-to-pdf`, `image-to-pdf`, and `png-to-pdf` catalogue entries and image-to-PDF settings at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793`. Added a separate multipart API route that validates approved PNG/JPEG/WebP/BMP/TIFF uploads, enforces count and byte limits, writes temporary inputs under managed local storage, and dispatches `doc_create_images` through the typed executor. The Angular toolbox supports multiple selected files, A3/A4/A5/Letter/Legal or fit-to-image sizing, automatic/portrait/landscape orientation, margins, DPI and scale-to-fit; output opens as a new session. No PDFCraft code or assets were copied.

Engine and API tests verify PNG/JPEG/WebP/BMP/TIFF decoding, per-image orientation, bounded margins, overflow refusal without output, multipart confirmation, and rejection of non-images. Live browser verification selected two PNGs and later one each of WebP/BMP/TIFF; the studio created and rendered the resulting two-page and three-page PDFs. Full pytest: **160 passed**; Ruff check and format, mypy (26 files), and Angular production build pass. Angular build retains the configured Sass budget warning: `app.scss` is 13.49 kB against 12 kB. `uv lock --check` resolves 109 packages. Partial gaps include SVG/HEIC conversion, batch PDF mode, drag reorder, and richer layout/quality controls. Full 132-tool parity remains open.

### W9 — Reverse-pages web workflow — 2026-12-04

Inspected the reference `reverse-pages` catalogue entry, Studio processor dispatch and `ReversePagesPDFProcessor` at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793`. It reverses the full page sequence and refuses a one-page document. TechnoPDF now exposes a searchable Reverse pages action and editor-toolbar button, confirming the whole-document mutation and using its existing `page_move` typed executor command and revision-checked API. The selected viewer page tracks its prior content after reversal.

The API test verifies approval, a single revision, exact reversed extracted text after download/reopen, and source-file preservation. Browser E2E opened a three-page text PDF, used the toolbox action, confirmed the reorder, and observed the viewer on page 3 of 3 (the previous page 1 content). Full pytest: **161 passed**; Ruff, format and mypy passed; Angular production build passed. This supports one open document at a time; batch input and separate output-file naming remain gaps, and the 132-entry catalogue remains incomplete.

### W10 — Selected-page rotation — 2026-12-04

Inspected PDFCraft's `rotate-pdf` processor and `rotate-custom` options at the pinned web commit. Added a searchable toolbox and editor-toolbar workflow for unique one-based page lists/ranges and clockwise/counterclockwise quarter turns (±90°, ±180°, ±270°). It uses the existing revision-checked `page_rotate` typed command. The reference supports arbitrary angles by embedding pages; TechnoPDF refuses those and preserves PDF page objects by rotating only in 90° increments.

The API test verifies approval, exactly one revision, only selected pages rotated, unchanged text and byte-for-byte source preservation after download/reopen. Live browser E2E rotated pages 1 and 3 of a three-page PDF by −90°; the success state appeared and the viewer had no errors. Full pytest: **162 passed**; Ruff, format, mypy, `uv lock --check`, manifest JSON validation and Angular production build pass. The app stylesheet still exceeds the Sass budget by 1.49 kB. Arbitrary angle, reset-to-zero and batch-file processing remain unsupported.

### W11 — PDF-to-image formats — 2026-12-04

Inspected the reference `pdf-to-image` processor and `pdf-to-tiff` processor at the pinned commit. Added WebP, BMP and TIFF encoders beside PNG/JPEG in the existing PDFium export path. The loopback route accepts a format, page list, 36–600 DPI and quality for JPEG/WebP; ZIP entries use stable one-based page names. The toolbox now has separate PDF-to-PNG/JPEG/WebP/BMP/TIFF actions. No reference implementation or asset was copied.

Engine and API tests decode each of the five formats from exported output; API tests verify them in downloadable ZIPs. Browser E2E ran PDF to WebP for two pages at 150 DPI and quality 92, downloaded the ZIP and independently decoded both 1275×1651 entries as WebP. Full pytest: **165 passed**; Ruff, formatting, mypy, lock and manifest checks pass; Angular production build passes with the existing 13.49 kB vs 12 kB Sass budget warning. Partial gaps: no multi-page TIFF, grayscale/monochrome modes, custom TIFF compression, multi-page montage layouts, or PDFCraft's other page image processing options.

### W12 — Divide pages — 2026-12-04

Compared PDFCraft's `divide-pages` tool, processor and Studio dispatch. Added a shared, approval-gated session operation with vertical and horizontal halves plus 2×2 and 3×3 reading-order grids. Each output page is a copy with section CropBox/MediaBox, retaining vector content. The operation refuses rotated pages and pages whose crop and media boxes differ, and caps the expanded page count.

Operation tests pass for all four layouts and verify page counts, extractable vector text, section boxes and source preservation. The API integration test verifies unapproved refusal, one revision, 2×2 output and download/reopen. Angular production build passes with the existing Sass warning (13.49 kB vs 12 kB). Browser E2E selected grid-2x2 on a blank PDF and observed four output pages. A user-provided demo containing an AcroForm was safely refused; the API response now reports the backend refusal reason. Partial gaps: the action modifies one open PDF in place; rotated/cropped pages, batch inputs and separate output download are unsupported.

### W13 — Crop PDF margins — 2026-12-04

Inspected PDFCraft's crop-pdf tool configuration, CropProcessor coordinate mapping, and Studio margin controls. Added an approved page_crop command through the shared session executor. It applies top/bottom/left/right PDF-point margins to the selected one-based pages by adjusting CropBox, leaving MediaBox and underlying content intact; rotated pages and zero-area crops are refused. The Angular Toolbox and editor toolbar expose a current-page/all-pages workflow with bounds validation and confirmation. Visual drag crop and destructive rasterization are not included.

Operation tests cover asymmetric margins, MediaBox/content preservation, source preservation, rotated-page refusal and empty-area refusal. API integration verifies approval and downloaded/reopened CropBoxes. Browser E2E created a blank document, applied a 20-point all-side margin to its current page, confirmed it and observed the modified-document state. Full pytest: **174 passed**; Ruff check/format and mypy (26 files) pass; Angular production build passes with the existing 13.49 kB vs 12 kB Sass budget warning. The reference's visual cropper, independent crop settings per page, presets and destructive mode remain unsupported.

### W14 — View PDF metadata — 2026-12-04

Compared PDFCraft's iew-metadata catalogue configuration, drawer options, Studio dispatch and edit-metadata processor. In the running reference, the tool drawer showed only a limited summary (and a page-count mismatch versus PDF.js); Apply Changes returned Metadata object is required. Added a read-only /metadata endpoint using the shared inspect_pdf engine adapter. It returns standard Info fields, PDF version, file size, encryption/signature status and per-page dimensions/rotation. The Angular Toolbox/Properties panel displays these values and downloads a JSON report; inspection does not change the document revision.

API/engine tests verify Info metadata and page geometry and ensure inspection leaves revision 0 unchanged. Browser E2E opened a blank PDF, displayed the metadata fields and page dimensions, and triggered metadata JSON download. Full pytest: **176 passed**; Ruff check/format, mypy (26 files), and Angular production build passed. The existing Sass budget warning remains (13.49 kB vs 12 kB). Partial gaps: XMP/custom metadata and encrypted-document metadata are not exposed.

### W15 — Edit PDF metadata — 2026-12-04

Inspected PDFCraft's dit-metadata config and EditMetadataPDFProcessor, which supports title, author, subject, keywords, creator and producer and updates ModDate. Added metadata_set through the typed shared executor and an approval-gated revision-checked API command. The web Properties panel provides editable fields and applies them through a transactional rewrite; unspecified fields are retained and original input bytes remain unchanged. The viewer refreshes from the updated session and reads the new metadata back.

Engine/API tests verify that changed fields are written, unspecified metadata is retained, ModDate is set, the API refuses missing approval, exactly one revision is created, downloaded output reopens correctly, and source bytes remain unchanged. Browser E2E changed title/keywords on a blank test PDF and observed the new values plus ModDate in the metadata panel. Full pytest: **178 passed**; Ruff check/format, mypy and Angular production build pass. This is partial parity: no XMP/custom metadata editing, and unsupported/signed/form PDFs are refused.

### W16 — Remove PDF metadata — 2026-12-04

Inspected PDFCraft's `remove-metadata` configuration, `RemoveMetadataProcessor`, field checkboxes and Studio dispatch. The upstream processor exposes eight flags but only clears six Info fields; it does not remove dates or catalog XMP. Added `metadata_remove` with selectable title, author, subject, keywords, creator, producer, creation date, modification date and catalog XMP options through the typed shared executor, confirmation and revision-checked API. The Properties panel and Toolbox expose the same controls.

Engine/API tests verify removal, catalog XMP deletion, page retention, approval gating, one revision, downloadable output and source-byte preservation. Browser E2E wrote recognizable test metadata, removed it through the Properties panel and observed standard Info values empty with revision 2. Full pytest: **180 passed**; Ruff check, Ruff format, mypy (26 files), and Angular production build pass. Sass stylesheet budget warning remains (13.49 kB vs 12 kB). Partial support: content streams, attachments, annotations and other embedded metadata are not scrubbed; signed/form/unsupported PDFs are refused.

### W17 — Remove blank pages — 2026-12-04

Compared PDFCraft's `remove-blank-pages` config, PDF.js render/entropy code and Studio dispatch. The processor's effective behavior uses a grayscale Shannon entropy threshold; margin-size and scan-scope controls shown in its drawer are not consumed by the processor. Added a threshold action using bounded 512-pixel PDFium thumbnails and the source mapping `max(0.01, (100 - threshold) * 0.02)`. Matching pages are deleted through the shared safe rewrite; the operation refuses to remove every page and uses API approval/revision checks.

Engine/API tests verify a blank page is removed while text content stays, the source bytes remain unchanged, approval is enforced and a single revision is created. Browser E2E opened a two-page fixture with one blank page, used the Toolbox action at threshold 99 and observed one page remaining. Full pytest: **183 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass budget warning remains 13.49 kB vs 12 kB. Partial support: there is no candidate review, explicit scan ranges or page-level results; sparse/light scans may be classified as blank; undo lasts only for the open session.

### W18 — Add PDF bookmark — 2026-12-04

Compared PDFCraft's `bookmark` config, BookmarkProcessor and Studio title/page controls. Added `bookmark_add`, which creates one standard outline item at a caller-selected one-based page through the typed shared executor, API approval and revision checks. The pypdf rewrite uses the existing unsupported-structure guard and refuses documents with existing outlines.

Engine/API tests reopen the output and verify outline title/destination, source-byte preservation, invalid target rejection, existing-outline refusal, approval and revision. Browser E2E created a blank PDF, added a bookmark through the Toolbox and observed the success state. Full pytest: **186 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass budget warning remains 13.49 kB vs 12 kB. Partial support: edit/import/delete/extract, hierarchy and multi-item editing are not implemented.

### W19 — Remove Annotations — 2026-12-04

Compared PDFCraft's `remove-annotations` config, processor and Studio dispatch. The reference processor drops the complete page `/Annots` array, regardless of the narrower options exposed in its drawer. Added `annotations_remove` through the shared typed executor, API approval/revision checks and Toolbox. The action removes all annotations from all pages and retains painted page content.

Engine/API tests confirm comments and URI links disappear, the page content and source bytes remain, and approval/revision checks apply. Browser E2E inserted an external link and removed it through the Toolbox; the success message appeared and the link overlay disappeared. Full pytest: **188 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass warning remains at 13.49 kB vs 12 kB. It does not select pages/categories; signed, form-bearing and unsupported documents are refused.

### W20 — Add text watermark — 2026-12-04

Compared PDFCraft's `add-watermark` config and `WatermarkProcessor.process`. Its processor supports text/image inputs, page selection, position, opacity, rotation, tiling and optional raster flattening. The Studio options component provides no dedicated `add-watermark` drawer case, so processing defaults to centered text, 48 pt, gray, 0.3 opacity and -45 degrees. Added an approval-gated `watermark_add` command and Toolbox flow with page ranges, opacity, rotation, size and hex color controls.

Engine/API tests reopened output and verified selected-page behavior, text, ExtGState opacity, rotation matrix, original-byte retention, invalid-input rejection and approval/revision. Browser E2E created a two-page PDF and added “TEST MARK” to page 2 only at 60% opacity, 0°, 24 pt and red; the status and rendered text were confirmed. Full pytest: **194 passed**; Ruff check/format, mypy (26 files) and Angular production build pass; Sass budget warning remains 13.49 kB vs 12 kB. Image watermarks, tiling, custom position, flattening and CJK embedding remain unsupported.
