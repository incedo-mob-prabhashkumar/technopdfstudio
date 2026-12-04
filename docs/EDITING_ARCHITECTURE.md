# Editing architecture and migration plan
## Source findings

Pinned PDFCraft (`65eaacb6bf057daedf9e48f0fe203f14bcd08fe6`) has a multi-layer content editor. `crates/edit/src/text/blocks.rs`, `text/rewrite.rs`, `text/regions/styled.rs`, and `text/editor.rs` discover editable text and rewrite supported blocks. `objects.rs`, `objects/clip.rs`, and `images.rs` cover editable objects, copy/paste, and image transforms. `added/{types,layout,store}.rs` models new text and image objects. `apply.rs` applies document/page marks. `crates/content` re-exports the pinned craft-pdf content-stream parser/serializer. The edit crate depends on COS, content, fonts, model, annotations, Unicode bidi/segmentation, and geometry support.

The UI includes text edit/layout, replacement, content/object tools, canvas selection, and formatting panels under `ui-egui/src/tools/**`, `panels/edit.rs`, and `panels/format_text_ui.rs`. Automation exposes corresponding typed commands. Representative tests in `edit/src/tests.rs` cover preserving shared stream tokens, refusing clipped text without mutation, object/image transforms and font-specific reopening. Engine tests cover edit transaction/history. The source has explicit refusal cases; availability in Rust does not imply all PDFs are editable.

Current Python supports replacement and bounded body-drag movement for explicitly tagged TechnoPDF-added text blocks. `text_transform_added` binds to the tagged block UUID and a revision-checked session command; the canvas previews movement and commits one operation on release, with Escape/outside release cancellation. Source-authored text remains replacement-only under its documented WinAnsi support matrix. Image transforms operate on uniquely resolved draws whose stream is exactly `q cm Do Q` with positive axis-aligned scale; `image_transform_selected` binds the operation to an exact-file inventory handle and refuses stale handles, combined/shared page streams, rotated/skewed/flipped matrices, or rotated/cropped page geometry. Text bounds are approximate and currently only zero-rotation page geometry is supported for movement. The automated real-widget drag, undo/redo and Save As/reopen tests pass; a fresh native Windows attempt visibly failed text hit testing, so native interactive behavior remains an open gate. Forms, clipping and complex/shared resource support remain unsupported.

## Proposed architecture

1. **Document analysis model:** add bounded, immutable page content inventories with stable session/revision-qualified object handles. Distinguish extracted text spans, editable text blocks, image XObjects, inline images, form XObjects, annotations, and unsupported/ambiguous content.
2. **Coordinate layer:** use one documented page-space convention, explicitly transform between PDF user space, crop box, inherited rotation, displayed canvas, and device pixels. Selection must return stable geometry tied to a revision; stale handles fail.
3. **Editing service:** implement typed commands outside Qt handlers. Start with added text and images; then safe movement/resize/delete; then constrained existing text-block replacement and style edits; then additional object types. Each command validates supported fonts, clipping, resource sharing, transforms and references before changing a copy-on-write document revision.
4. **Content stream writer:** preserve unrelated operators, graphics/text state and shared resources. For unsupported syntax, Type3/custom encodings, vertical writing, clipping, shared streams, or malformed resources, refuse without committing. Never simulate replacement with a white rectangle.
5. **Font subsystem:** inspect the exact pinned craft-libs font/shaping dependencies and license/assets; define font discovery, glyph coverage, shaping, encoding, embedding, subset behavior and fallback before promising typography parity.
6. **Interactive Qt canvas:** keep selection tools and overlays on the UI thread; parse/render/edit work runs in workers. Canvas tools only produce typed commands. On successful commit, invalidate render/layout/selection caches; on failure preserve document and redo state.
7. **Revision/history/save:** every mutation produces validated output and one atomic history entry, with explicit page/object budgets. Save As writes to a new destination by default. Signed documents require an incremental-write/signature decision and cannot use generic full rewrite.

## Feature sequence and acceptance

| Phase | Scope | Required acceptance |
|---|---|---|
| E1 | Document/content inventory and coordinate-aware selection of supported text/image objects | Real PDFs across rotation/crop/resource sharing; stable revision handles; no mutation |
| E2 | Add text and images; move/resize/rotate/delete added objects | Reopen in independent viewer; verify geometry, extraction, image pixels; undo/redo and source hash unchanged |
| E3 | Replace/add/delete supported existing text blocks and basic font/size/color edits | Exact supported-font matrix; text extraction and rendering; refusal fixtures for clipping, forms, vertical/custom fonts, shared resources; no white-box masking |
| E4 | Existing image selection, move/resize/rotate/replace/delete | Content-stream/resource sharing fixtures; pixel and object-tree checks; no collateral changes |
| E5 | Broader font shaping/embedding and complex scripts | Pinned-source behavior, license audit, glyph coverage, shaping and independent viewer tests |

Each phase requires upstream source/test mapping, executable Python tests, native Qt E2E evidence, independent output validation and a feature-matrix update before the next phase.
