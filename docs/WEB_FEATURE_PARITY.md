# Web feature parity audit

This is the complete configured-tool inventory from the user-provided reference at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793`. It records TechnoPDF web reachability, not source-code parity. The reference is AGPL-3.0 and read-only; no code or assets were copied. Product controls below are marked partial when they expose only part of the named tool.

Configured entries audited: **132**. “Not implemented” means no usable TechnoPDF web workflow was found for that catalogue entry. Python-only backend operations are called out where identified; they are not considered web features.

| Reference tool | Category | TechnoPDF web status |
|---|---|---|
| `pdf-multi-tool` | `organize-manage` | Partial — Page organization, merge/extract and basic edits only; reference tool is broader. |
| `merge-pdf` | `organize-manage` | Partial — Merge open TechnoPDF sessions into a new PDF. |
| `split-pdf` | `organize-manage` | Partial — Split explicitly selected page ranges into separate PDFs. |
| `compress-pdf` | `optimize-repair` | Partial — Recompresses streams and offers low/medium/high JPEG quality for eligible embedded images, image optimization toggle, and Info/XMP metadata removal. Searchable vector text is preserved; image DPI downsampling and the Photon raster mode are not implemented. Signed documents, forms and unsupported structures are refused. |
| `edit-pdf` | `edit-annotate` | Partial — Added text and raster images, tagged vector shape creation/edit/delete, safe external links, and standalone sticky-note annotations with viewer overlays; general source-text and arbitrary-object editing, drag-placement, rich annotations and replies remain missing. |
| `jpg-to-pdf` | `convert-to-pdf` | Partial — Web upload creates one page per PNG/JPEG/WebP/BMP/TIFF with fit/A3/A4/A5/Letter/Legal size, auto/portrait/landscape orientation, margin and scale-to-fit. SVG/HEIC and richer options are unsupported. |
| `sign-pdf` | `edit-annotate` | Not implemented in web app. |
| `crop-pdf` | `edit-annotate` | Partial — CropBox margin trimming for the current page or all pages, using explicit top/bottom/left/right PDF-point values; preserves underlying content. Visual crop selection, per-page crop boxes, destructive crop, presets and rotated-page cropping remain unsupported. |
| `extract-pages` | `organize-manage` | Partial — Extract selected pages into a new PDF. |
| `organize-pdf` | `organize-manage` | Partial — Page insert, duplicate, move, reverse, rotate and delete only. |
| `delete-pages` | `organize-manage` | Partial — Delete the current page only per action. |
| `bookmark` | `edit-annotate` | Partial: add one named outline item to a selected page; edit/import/delete/extract are not implemented, and existing outlines are refused by the safe rewrite policy. |
| `add-watermark` | `edit-annotate` | Partial: centered text watermark on selected pages with opacity, rotation, size and color; image watermarks, tiling, custom position, flattening and CJK font embedding are not implemented. |
| `table-of-contents` | `edit-annotate` | Not implemented in web app. |
| `page-numbers` | `edit-annotate` | Implemented for centered bottom labels across all pages, with custom start/prefix/suffix; broader styling and page-range selection remain missing. |
| `header-footer` | `edit-annotate` | Partial — Add optional left/center/right headers and footers on selected pages, with `{page}`, `{total}`, and `{date}` placeholders and cover-page skip. |
| `invert-colors` | `edit-annotate` | Partial — Rasterize and invert selected page appearances; pages outside the selection and page order are retained. Selected pages lose searchable text and vector editability; pages with annotations/forms/signatures are refused. |
| `background-color` | `edit-annotate` | Partial — Paint an RGB color with opacity behind selected pages while preserving the original content streams. Existing opaque white page artwork is preserved above the background and can hide it. |
| `text-color` | `edit-annotate` | Not implemented in web app. |
| `add-stamps` | `edit-annotate` | Partial — six colored text presets on selected pages, with center/top-right/bottom-right placement and opacity. Page content is permanent; image stamps and drag positioning remain unsupported. |
| `remove-annotations` | `edit-annotate` | Partial: removes every `/Annots` entry from every page, including links; does not erase content painted into the page. Unsupported/signed/form documents are refused. |
| `form-filler` | `edit-annotate` | Partial — Lists and fills standard AcroForm text, checkbox, radio, and single-choice dropdown fields, with generated appearances and revision-bound approval. Signed, XFA, scripted/calculated, rich-text, password/file-select, list-box and unsupported annotation forms are refused; flattening is not implemented. |
| `form-creator` | `edit-annotate` | Partial — Adds standard AcroForm text, checkbox, dropdown and radio widgets through page-point prompts, with bounds checks and optional defaults/required flags. Rotated or cropped pages, existing signatures, XFA, scripts/actions and non-widget annotations are refused. No drag-and-drop canvas, templates, button/date/signature/listbox fields or visual appearance customization. |
| `remove-blank-pages` | `edit-annotate` | Partial: analyzes bounded PDFium thumbnails with PDFCraft's entropy threshold mapping and removes detected pages; no automatic review list, scan-range filters or page-level results. |
| `image-to-pdf` | `convert-to-pdf` | Partial — Same bounded raster workflow as `jpg-to-pdf`; no SVG/HEIC conversion, batch PDFs, or drag reorder. |
| `png-to-pdf` | `convert-to-pdf` | Partial — Same PNG/JPEG/WebP/BMP/TIFF workflow; uploaded selection order is preserved. |
| `webp-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `svg-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `bmp-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `heic-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `tiff-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `txt-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `json-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `psd-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `word-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `excel-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `pptx-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `xps-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `rtf-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `epub-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `mobi-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `djvu-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `fb2-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `pdf-to-jpg` | `convert-from-pdf` | Partial — Selected pages export as JPEGs in a ZIP, with DPI and quality controls; layout and image count limits remain. |
| `pdf-to-png` | `convert-from-pdf` | Partial — Selected pages export as PNGs in a ZIP, with DPI control; layout and image count limits remain. |
| `pdf-to-webp` | `convert-from-pdf` | Partial — Selected pages export as WebP images in a ZIP, with DPI and quality controls; layout and image count limits remain. |
| `pdf-to-bmp` | `convert-from-pdf` | Partial — Selected pages export as BMP images in a ZIP; layout and image count limits remain. |
| `pdf-to-tiff` | `convert-from-pdf` | Partial — Selected pages export as single-page TIFF files in a ZIP; multi-page TIFF, grayscale/mono and compression choices remain unsupported. |
| `pdf-to-cbz` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-to-svg` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-to-greyscale` | `convert-from-pdf` | Partial — Selected pages rasterize with luminosity/average/lightness methods and 1–3 px/pt quality; other pages are retained. Converted pages become image-only; render-size and safe-rewrite limits apply. |
| `pdf-to-json` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-to-docx` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-to-pptx` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-to-excel` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-to-markdown` | `convert-from-pdf` | Not implemented in web app. |
| `ocr-pdf` | `organize-manage` | Not implemented in web app. |
| `alternate-merge` | `organize-manage` | Not implemented in web app. |
| `add-attachments` | `organize-manage` | Not implemented in web app. |
| `extract-attachments` | `organize-manage` | Not implemented in web app. |
| `extract-images` | `convert-from-pdf` | Not implemented in web app. |
| `edit-attachments` | `organize-manage` | Not implemented in web app. |
| `divide-pages` | `organize-manage` | Partial — Divide all unrotated pages with matching crop/media boxes into reading-order vertical/horizontal halves or 2×2/3×3 grids; complex boxes and rotated pages are refused. |
| `add-blank-page` | `organize-manage` | Not implemented in web app. |
| `reverse-pages` | `organize-manage` | Partial — Reverse all pages in the current open document through one approved, revision-checked page-order mutation; batch input and output-file naming are not provided. |
| `rotate-custom` | `organize-manage` | Partial — Selected-page ranges can be rotated by quarter turns in either direction; arbitrary angles, reset-to-zero and per-page angle maps are unsupported. |
| `rotate-pdf` | `organize-manage` | Partial — Rotate selected pages by 90°, 180°, or 270° clockwise/counterclockwise. The reference's batch input and arbitrary-angle embedding are unsupported. |
| `overlay-pdf` | `organize-manage` | Not implemented in web app. |
| `add-page-labels` | `organize-manage` | Not implemented in web app. |
| `timestamp-pdf` | `secure-pdf` | Not implemented in web app. |
| `n-up-pdf` | `organize-manage` | Not implemented in web app. |
| `grid-combine` | `organize-manage` | Not implemented in web app. |
| `combine-single-page` | `organize-manage` | Not implemented in web app. |
| `view-metadata` | `organize-manage` | Partial — Read-only JSON report covers standard Info fields (title, author, subject, creator, producer, keywords and dates), version, file size, encryption/signature status and page dimensions/rotation. XMP/custom metadata and encrypted-document details remain unavailable. The running PDFCraft action currently errors on Apply with “Metadata object is required.” |
| `edit-metadata` | `organize-manage` | Partial — Approved metadata rewrite for title, author, subject, keywords, creator and producer; preserves unspecified standard fields and updates modification date. Rewrites are refused for signed, form-based or otherwise unsupported document structures; XMP/custom fields and keyword editing beyond a comma-separated list are unsupported. |
| `pdf-to-zip` | `organize-manage` | Not implemented in web app. |
| `compare-pdfs` | `organize-manage` | Not implemented in web app. |
| `posterize-pdf` | `organize-manage` | Not implemented in web app. |
| `fix-page-size` | `optimize-repair` | Not implemented in web app. |
| `linearize-pdf` | `optimize-repair` | Not implemented in web app. |
| `page-dimensions` | `optimize-repair` | Not implemented in web app. |
| `remove-restrictions` | `optimize-repair` | Not implemented in web app. |
| `repair-pdf` | `optimize-repair` | Not implemented in web app. |
| `encrypt-pdf` | `secure-pdf` | Not implemented in web app. |
| `sanitize-pdf` | `secure-pdf` | Not implemented in web app. |
| `find-and-redact` | `secure-pdf` | Not implemented in web app. |
| `redact-pdf` | `secure-pdf` | Not implemented in web app. |
| `decrypt-pdf` | `secure-pdf` | Not implemented in web app. |
| `flatten-pdf` | `secure-pdf` | Not implemented in web app. |
| `remove-metadata` | `secure-pdf` | Partial: selected Info fields and catalog XMP removal through the shared executor; does not scrub document content, attachments, annotations, or all embedded metadata. |
| `change-permissions` | `secure-pdf` | Not implemented in web app. |
| `digital-sign-pdf` | `secure-pdf` | Not implemented in web app. |
| `validate-signature` | `secure-pdf` | Not implemented in web app. |
| `deskew-pdf` | `optimize-repair` | Not implemented in web app. |
| `pdf-booklet` | `organize-manage` | Not implemented in web app. |
| `rasterize-pdf` | `convert-from-pdf` | Not implemented in web app. |
| `markdown-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `email-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `cbz-to-pdf` | `convert-to-pdf` | Not implemented in web app. |
| `pdf-to-pdfa` | `optimize-repair` | Not implemented in web app. |
| `font-to-outline` | `optimize-repair` | Not implemented in web app. |
| `extract-tables` | `convert-from-pdf` | Not implemented in web app. |
| `ocg-manager` | `optimize-repair` | Not implemented in web app. |
| `pdf-reader` | `edit-annotate` | Not implemented in web app. |
| `ai-pdf-reflower` | `convert-from-pdf` | Not implemented in web app. |
| `citation-linker` | `edit-annotate` | Not implemented in web app. |
| `vector-extractor` | `convert-from-pdf` | Not implemented in web app. |
| `deep-sanitize` | `optimize-repair` | Not implemented in web app. |
| `booklet-folding-simulator` | `organize-manage` | Not implemented in web app. |
| `pdf-to-slide` | `convert-from-pdf` | Not implemented in web app. |
| `form-logic-designer` | `edit-annotate` | Not implemented in web app. |
| `eink-optimizer` | `optimize-repair` | Not implemented in web app. |
| `cert-cryptor` | `secure-pdf` | Not implemented in web app. |
| `passport-id-composer` | `organize-manage` | Not implemented in web app. |
| `annotation-exporter` | `convert-from-pdf` | Not implemented in web app. |
| `batch-watermark-remover` | `optimize-repair` | Not implemented in web app. |
| `smart-data-redactor` | `secure-pdf` | Not implemented in web app. |
| `bookmarks-auto-generator` | `edit-annotate` | Not implemented in web app. |
| `batch-barcode-injector` | `edit-annotate` | Not implemented in web app. |
| `signature-ink-optimizer` | `edit-annotate` | Not implemented in web app. |
| `dead-link-debugger` | `optimize-repair` | Not implemented in web app. |
| `interactive-toc-generator` | `edit-annotate` | Not implemented in web app. |
| `global-invoice-parser` | `convert-from-pdf` | Not implemented in web app. |
| `pdf-deskew-aligner` | `optimize-repair` | Not implemented in web app. |
| `pdf-two-column-reflower` | `edit-annotate` | Not implemented in web app. |
| `pdf-page-resizer-uniform` | `organize-manage` | Not implemented in web app. |
| `handwriting-ink-contrast-booster` | `optimize-repair` | Not implemented in web app. |
| `pdf-spine-bookbinder` | `edit-annotate` | Not implemented in web app. |
| `pdf-signature-anchor-helper` | `secure-pdf` | Not implemented in web app. |
| `pdf-lossless-slicer` | `organize-manage` | Not implemented in web app. |
| `pdf-scratchpad-canvas` | `edit-annotate` | Not implemented in web app. |
| `photo-tiling-prepress` | `organize-manage` | Not implemented in web app. |

## Studio shell comparison — 2026-12-04

The user-run reference at `http://localhost:3000/en/studio/` was inspected in a browser with a local sample PDF. Its studio shell includes document tabs, undo/redo, print/export, a searchable Studio Toolbox with All/Featured/Favs/Recent views and six category filters, a PDF.js canvas, and per-tool configuration drawers. TechnoPDF now mirrors the toolbox/navigation pattern for 38 actions that already have real local executor/API paths. Favorite and recent filters are session-only. Categories without implemented TechnoPDF commands show an explicit empty state. The 132 catalogue rows above remain the feature implementation tracker; matching shell UI does not imply all tools work.

## Link annotation workflow — 2026-12-04

Added a clean-room TechnoPDF link-placement action to the Annotate toolbox and edit toolbar. It creates a standard PDF `/Link` annotation in a caller-entered rectangle and supports only `http`, `https`, and `mailto` URI actions. The loopback API enforces page bounds, finite dimensions, a 2048-character URI limit, session ownership, revision checks, and executor approval. Safe URI links are preserved by subsequent TechnoPDF rewrites; other annotation types and executable or named actions continue to fail closed. The Objects panel lists discovered URI links and their bounds. This does not provide drag-to-select placement, link editing/removal, or the full PDFCraft edit tool.

### Sticky note annotations — 2026-12-04

Compared PDFCraft's `edit-pdf` note tool and annotate settings. Added a typed `sticky_note_add` executor/API command that creates standard `/Text` PDF annotations with bounded contents, author, and one-based page-point placement. The web toolbox and Edit toolbar expose the flow; PDF.js annotation data drives a keyboard-accessible sticky-note icon and expandable note text on the canvas. The shared rewrite policy preserves standalone notes and validated external URI links, but refuses actionable, threaded, popup, and other annotation structures.

Engine tests verify PDF serialization, placement geometry with a non-zero MediaBox origin, content length/control-character/bounds validation, and preservation through a subsequent text rewrite. The API test covers explicit approval, revision history, downloaded/reopened annotation fields, and invalid content, but could not complete because Windows asyncio's TestClient loopback socket-pair initialization hangs in this restricted runner. Browser UI reached the note dialog and sent the request, but the already-running API on port 8817 returned `command_not_found`; its `/api/v1/tools` list confirmed it is a stale server without `sticky_note_add`. Restart the API from this checkout to verify the new route. Angular production build passes; existing bundle/Sass size warnings remain.

Parity is partial: placement currently uses a page-point prompt instead of drag placement; replies, rich styles, editing/deletion, and separate comment management are unavailable. The PDF.js overlay makes notes readable in this web viewer, while the standard `/Text` entry remains interoperable with other PDF viewers.

Validation: API test created a link, read it back from the object inventory, rejected `javascript:` and verified the annotation survived a later text edit. In the live browser, the link action completed and PDF.js exposed an accessible external-link overlay with the expected URL and `_blank` target. New tagged rectangles, ellipses and lines expose move/resize/delete; the browser moved a rectangle and updated its bounds, then deleted it. Full suite: **150 passed**; Ruff check/format and mypy passed; Angular production build passed (451.18 kB initial total; 446.90 kB lazy PDF.js chunk). App stylesheet still exceeds the 12 kB Sass budget by 1.49 kB. Older tagged shapes without saved style metadata can be deleted but cannot be moved or resized. This advances the editor slice; the 132-tool catalogue remains incomplete.


## View Metadata runtime comparison — 2026-12-04

In the user-run reference at http://localhost:3000/en/studio/, View Metadata opened a summary drawer and its Apply Changes action returned Metadata object is required. The panel displayed a one-page count while the PDF.js viewer showed two pages. TechnoPDF's read-only metadata endpoint and panel show actual parser-derived metadata and per-page dimensions, and can download JSON. It does not write to or revise the PDF. Full XMP/custom metadata and encrypted inputs are not included.


## Edit Metadata workflow — 2026-12-04

Added an approved, revision-checked metadata rewrite with Title, Author, Subject, Keywords, Creator and Producer inputs in the Properties panel. The operation retains unspecified standard Info fields, updates ModDate, preserves the input bytes and uses the same safe rewrite refusal policy as other pypdf operations. Browser E2E updated title and keywords on a blank test PDF; the panel reread the values and displayed ModDate. API tests verified approval gating, a single revision and downloaded/reopened values. Full pytest: **178 passed**; Ruff, mypy and Angular production build passed. Signed/form/unsupported structures continue to be refused; XMP editing is unsupported.


## Remove Metadata workflow — 2026-12-04

Compared the reference `remove-metadata` catalogue, processor and Studio dispatch. Added a Properties and Toolbox workflow to select and remove standard PDF Info fields, creation/modification dates and catalog XMP using an approval-gated, revision-checked shared executor command. Tests confirmed field/XMP removal, page retention and source-byte preservation. Browser E2E first wrote recognizable test metadata, removed the selected fields through the Properties panel, then observed all standard fields shown as empty and revision 2. Full pytest: **180 passed**; Ruff check/format, mypy (26 source files), and Angular production build passed; Sass warning remains at 13.49 kB vs 12 kB.

Parity is partial: metadata in page content, attachments, annotations or other embedded structures is not scrubbed. The PDFCraft component advertises date removal but its source processor only clears six Info fields; TechnoPDF explicitly removes dates and optional catalog XMP. Signed, form-bearing and otherwise unsupported documents are refused by the shared rewrite policy.


## Remove Blank Pages workflow — 2026-12-04

Compared the reference `remove-blank-pages` configuration, PDF.js rendering and processor. Added a configurable threshold action that renders each page to a bounded PDFium thumbnail, computes grayscale Shannon entropy using the reference `(100 - threshold) * 0.02` limit, then removes matching pages through the shared safe page rewrite. The API requires approval and revision checks. It refuses to remove every page.

Engine/API tests verify rendered blank-page removal, content-page retention, source-byte preservation, approval and revision. Browser E2E opened a two-page file with one blank page, ran Remove Blank Pages at the default threshold 99 and observed one remaining page plus “Removed 1 blank page.” Full pytest: **183 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass warning remains 13.49 kB vs 12 kB. Partial support: there is no per-page candidate review, scan-range or margin filtering, and sparse/light scans can be mistaken for blank pages; undo is available only during the current session.


## Add Bookmark workflow — 2026-12-04

Compared PDFCraft's `bookmark` configuration, BookmarkProcessor and Studio title/page controls. Added a typed `bookmark_add` command and Toolbox workflow that writes one standard PDF outline item to a caller-selected one-based page through the shared, approval-gated executor. Engine/API tests reopen the output, verify the outline title and destination, enforce approval and revision checks, preserve source bytes, and verify refusal for existing outlines and invalid targets. Browser E2E created a blank PDF, added “Browser E2E Bookmark” to page 1, confirmed it and observed the success state. Full pytest: **186 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass warning remains 13.49 kB vs 12 kB.

## Remove Annotations workflow — 2026-12-04

Compared PDFCraft's `remove-annotations` config, `RemoveAnnotationsProcessor.process` and Studio dispatch. The reference processor removes the entire page `/Annots` array; its drawer checkbox and narrower comment/highlight/link controls do not change that behavior. Added `annotations_remove` through the typed shared executor, approval-gated API and Toolbox. It removes all annotation objects from every page and warns that painted page content is retained.

Engine/API tests verify comments and links disappear while page content, page count and original source bytes remain, and enforce approval/revision behavior. Browser E2E added a clickable `https://example.com` link to a blank PDF, ran Remove Annotations and observed the success status with the link overlay gone. Full pytest: **188 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass warning remains 13.49 kB vs 12 kB. Partial support: annotations are removed globally, without page selection or category selection; signed, form-bearing and other unsupported documents are refused.

## Add Watermark workflow — 2026-12-04

Compared PDFCraft's `add-watermark` config and `WatermarkProcessor.process`. The processor supports text/image marks, page selection, position, opacity, rotation, repeat tiling and optional flattening. The Studio tool-options component has no dedicated watermark control case; processor defaults are text, centered, 48 pt, gray, opacity 0.3 and rotation -45 degrees. Added `watermark_add` as an approval-gated shared command and Toolbox flow for centered text marks on selected one-based pages, with opacity, rotation, font size and RGB color controls.

Engine/API tests reopen output and verify text on selected pages, ExtGState opacity, rotation operators, source preservation, invalid-input refusal, approval and one revision. Browser E2E created a two-page PDF, added “TEST MARK” only to page 2 at 60% opacity, 0° rotation, 24 pt and red, observed the success status and rendered red text on page 2. Full pytest: **194 passed**; Ruff check/format, mypy (26 files) and Angular production build passed; Sass warning remains 13.49 kB vs 12 kB. Partial support: image marks, tiling, custom position, flattening and remote CJK font embedding are not implemented.

Parity is partial: edit, import, delete, extraction and nested outline controls are not implemented. The shared rewrite currently refuses PDFs with existing outlines or other unsupported catalog/page structures rather than discarding them.

## Header & Footer workflow — 2026-12-04

Compared PDFCraft's `header-footer` tool configuration, Studio drawer controls, dispatch, and `HeaderFooterProcessor`. Added an approval-gated shared `header_footer_add` mutation with six text positions, selected one-based pages, font size, margin, optional cover-page skip, and `{page}`, `{total}`, `{date}` placeholders. The Toolbox and editing toolbar expose the workflow. Header/footer content is written as Helvetica page content through the safe rewrite path; existing unsupported page/document structures are refused.

Engine/API tests reopen the output and verify placeholders, page selection, cover skipping, approval/revision checks, and preservation of the source bytes. Browser E2E connected to the local API, created a two-page document, submitted header/footer fields and page range, enabled cover-page skip, and observed “Headers and footers added.” in the live Studio. Full-suite validation is recorded in `docs/STATUS.md`. Support remains partial: no custom fonts/colors, independent headers/footers per page, or image marks; date formatting follows the local API host locale. The reference Studio drawer currently sends flat fields to a processor that reads nested fields, so its own drawer action may yield no content; TechnoPDF accepts the intended six fields explicitly.

## Preset Stamps workflow — 2026-12-04

Compared PDFCraft's `add-stamps` catalogue entry, drawer choices and `StampsProcessor`. Implemented a working `stamp_add` command for CONFIDENTIAL, APPROVED, DRAFT, URGENT, FINAL and VOID, with selected one-based pages, center/top-right/bottom-right placement and opacity. The stamp is bordered Helvetica Bold content painted into the PDF, so it prints and remains after save. The shared rewrite safety checks refuse documents with unsupported structures.

Engine/API tests verify selected-page text, expected geometry, opacity, approval/revision behavior, download/reopen, invalid options and original-byte preservation. Browser verification and full quality gates are recorded in `docs/STATUS.md`. This is partial parity: image stamp input and arbitrary drag positioning are unavailable. The reference Studio drawer emits `{stamp, position, opacity}`, while its processor expects a `stamps` array; its current drawer path therefore does not construct the processor's required input. The reference processor also omits the drawer's URGENT/VOID presets, which TechnoPDF supports explicitly.

## Page Background Color workflow — 2026-12-04

Compared PDFCraft's `background-color` catalogue, default options and `BackgroundColorProcessor`. Added an approval-gated `background_add` operation and Studio action with a hex RGB color, selected one-based pages and opacity. It prepends a PDF graphics stream so the color is behind the existing content, rather than rasterizing/rebuilding the document. The reference defaults to `#FDF6E2` at 0.8 opacity over all pages and reconstructs every page; its `mode: replace-white` drawer option is not read by the processor.

Engine/API tests inspect prepended stream ordering, transparency, selected pages, rendering, approval/revision and source-byte preservation. Browser E2E connected to the API, applied opaque red to a blank PDF through the Toolbox, and visually confirmed the red PDF.js page and success status; no console errors were reported. Full pytest: **203 passed**; Ruff, format, mypy, manifest validation and Angular production build passed, with the existing Sass budget warning. This is partial support: rotated or cropped pages are refused; pre-existing opaque page artwork remains above the new fill and can hide it; no per-page color or replace-white removal workflow is provided. TechnoPDF exposes 41 executable actions against the 132-entry reference catalogue.

## Invert Colors workflow — 2026-12-04

Compared PDFCraft's `invert-colors` config and `InvertColorsProcessor`. Added approval-gated `invert_colors` for page selection and render scale. PDFium renders selected pages; Pillow inverts every visible RGB pixel; pypdf replaces only selected pages with image XObjects, normalizes selected page boxes to displayed dimensions, and retains the order and vector content of unselected pages. The action explicitly warns that selected pages become image-only and that unsupported annotation/form/signature documents are refused.

Engine/API tests verify visual inversion, selected-page behavior, retained unselected text/page count, image-only replacement, source-byte preservation, approval/revision and downloaded/reopened output. Browser E2E created a blank PDF, accepted the rasterization warning, inverted page 1 at scale 0.5 and visually confirmed a black PDF.js page with the success message; no console errors were reported. Full pytest: **206 passed**; Ruff, format, mypy (26 files), manifest validation and Angular production build passed with the existing Sass budget warning. TechnoPDF exposes 42 executable actions against the 132-entry reference catalogue. Partial support: forms, annotations, signatures, or unsafe catalog structures are refused; selected pages are not searchable and vector objects aren't individually editable, and global rendering is bounded to 100 selected pages, 25 million pixels per page and 80 million pixels per command. The reference also rasterizes content and defaults to scale 3, but its subset path creates output pages only for selected pages, omitting the rest of the source document; TechnoPDF retains those pages.
