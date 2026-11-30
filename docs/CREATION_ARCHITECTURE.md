# Creation architecture and migration plan
## Source findings

The pinned `crates/create/src/lib.rs` exposes blank-page, plain-text and image-based document creation. `create/README.md` describes bounds, pagination, image decoding, embedded/override resolution, color profiles and failure behavior. It does not expose a general arbitrary table or shape layout API in the reviewed surface. `create/src/office.rs` delegates Office input to installed LibreOffice; it is an optional process dependency, not a bundled Rust PDF implementation. The UI creation flow is in `ui-egui/src/workflows/create_ui.rs` and `create_multiple_ui.rs`; engine file/session wrappers write the resulting document. Automation exposes `doc_create` and `doc_create_multiple`.

The font crate provides font planning, script shaping, metrics, glyph coverage and font embedding. The font build uses separately supplied font assets; the project must not copy fonts without license/provenance approval. Upstream `export` converts PDF content into semantic/reflowed DOCX, RTF, HTML, Markdown and PPTX; this is distinct from Office-to-PDF and is not layout-preserving.

Current Python provides bounded text and PNG/JPEG creation through `technopdf.pdf.creation`, plus executor-backed page text/image insertion and native Qt dialogs. Text uses Base-14 Helvetica with CP1252/WinAnsi; unsupported scripts/code points are refused. Image creation currently supports bounded PNG/JPEG input, applies EXIF orientation, and flattens transparency onto white. Text-created pages use Letter sizing; there is no Office conversion workflow. `reportlab` is not used; pypdf primitives are sufficient for this scoped feature set.

## Implemented architecture and remaining limits

- `technopdf.pdf.creation` is a pure service layer with bounded inputs and typed executor requests. It creates and appends PDF content without owning Qt widgets.
- Page text/image insertion uses managed session revisions and the shared executor; File and Organize menu actions expose creation/add workflows. Save As writes a separate copy by default.
- Represent page size in points with standard presets plus bounded custom dimensions; normalize portrait/landscape and all public pages as one-based. Make blank pages, images, and plain text the first supported sources.
- Use pypdf/pikepdf for page-tree integration and a vetted open-source drawing/layout library only after evaluating license, output compatibility, font behavior and package size. Do not add ReportLab or any other package before that review. Prefer no new dependency if PDF primitives suffice for the scoped operations.
- Treat text, image bytes and font files as untrusted and bounded. Validate dimensions, pixel count, decompression, page count, and output parse/render before committing. Keep Office conversion isolated behind a local LibreOffice availability check, timeout, output-size cap, private staging folder and no silent network/provider fallback.
- Define a separate native canvas interaction model for text/images/shapes/tables; first release may make simple creator forms and page previews without claiming a full desktop publishing system.

## Proposed phase sequence

| Phase | Scope | Required acceptance |
|---|---|---|
| C0 | Shared command path, Save As/reopen recovery and baseline E2E harness | Native dialogs exercised; independent parser/render; source hash preservation; screenshot and machine-readable report |
| C1 | New blank PDF, standard/custom sizes, portrait/landscape, add/insert/duplicate pages, save/reopen, history | UI reachable; page tree and boxes verified independently; undo/redo and failure rollback |
| C2 | Create from text and images; add text/image to an existing page | Unicode/font limitations explicit; image alpha/orientation/resolution cases; output opens and renders |
| C3 | Shapes, tables, backgrounds and richer typography only after layout/data model decision | Accessible canvas controls; geometry/text/image output assertions; clipping and overflow behavior defined |
| C4 | Optional Office-to-PDF via detected LibreOffice | Missing-dependency UX, bounded subprocess, macro/link settings, timeout/oversize tests, offline behavior and no overwrite |
| C5 | Semantic PDF export to office/web formats (separate project scope) | Reflow limitations, conversion fidelity, licensing and supported data map |

## P2 evidence and boundaries

- Unit tests cover pagination, extracted text, output page boxes, PNG alpha, bounds refusal, input hash preservation, executor reachability and undo/redo (`tests/test_creation.py`).
- Native File > Create PDF from Text created and rendered `p2text.pdf`; native Organize > Add Text and Add Image placed both objects on that page. Save As produced a one-page copy that independently parses with the original and added text plus `/TPImage`. The original SHA-256 remained `3c8fddc79e5db7220c35073f61fd59221f5a3e8de1a69a5a38e0758a9d0e7363`.
- The native Save As filename dialog retained its selected basename while keystrokes appended; the observed output file is `p2text_copy.pdfp2added.pdf`. Its PDF content is valid. Record this as a native dialog UX defect to fix and re-test; do not treat intended filename selection as passed.
- P2 does not claim PDFCraft font parity, full Unicode, rich text, arbitrary image formats, or source-level parity.
