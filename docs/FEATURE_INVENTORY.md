# PDFCraft to TechnoPDF feature inventory
## Scope and evidence

This inventory compares source inspected at PDFCraft `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6` and craft-libs `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844` with the current Python workspace. The source trees are read-only. Rust tests were inspected but not run; native Python E2E evidence is feature-scoped in `docs/E2E_TEST_REPORT.md`. A source implementation or test is evidence of upstream presence, not of Python parity.

Status labels are deliberately separate:

- **Python E2E verified:** named native workflows are documented per phase in `docs/E2E_TEST_REPORT.md`; unlisted workflows remain unverified.
- **Python UI + backend tested:** functionality is present in the native UI and Python operations/tests, but this review did not observe that particular action in a native workflow.
- **Backend-only:** service/operation implementation and automated tests exist, but no reachable native UI action was found.
- **UI-only:** a control or workflow exists, but no working backend operation was found behind it.
- **Partial / contract only:** only part of the backend/UI/dispatch path exists, or only schemas/interfaces exist.
- **Missing:** no corresponding Python feature was found.
- **Not audited:** source evidence is not yet deep enough to classify behavior safely.

## Parity matrix

| Feature group | Pinned Rust implementation and evidence | Current Python state | Classification |
|---|---|---|---|
| Native application, tabs, open/close, render, navigation, zoom, thumbnails | `ui-egui/src/{canvas,editing,platform}`; `tests/it/{viewer,view,ui}.rs`; `render/src/raster.rs` | PySide6 window, pypdfium2 renderer, navigation and tabs; tests in `tests/test_ui.py` and `tests/test_render.py` | Python UI + backend tested; narrow native open/edit smoke only |
| Geometry and coordinate transforms | `geom/src/{lib.rs,perspective.rs,quad_points.rs}` with inline tests | `pdf/geometry.py`; `tests/test_geometry.py` converted source assertions; P3 canvas maps supported image hit/gesture geometry using page fractions and device-independent widget size | Python geometry backend and offscreen canvas interactions are tested; native rotation/crop/zoom/HiDPI matrix remains incomplete |
| Page rotate/delete/reorder, merge/split/extract | `organize/src/{lib.rs,import/combine.rs,import/copy.rs,boxes.rs}`; `automation/tests/it/page_actions.rs`; `ui-egui/src/{panels/organize_panel.rs,canvas/organize.rs}` | `pdf/operations.py`; Organize menu; operation/UI tests | Python UI + backend tested; rotate Save As/reopen, merge, split, extraction, reorder and delete have native E2E evidence; no full upstream parity claim |
| Revision/session lifecycle, undo/redo | `engine/src/{session.rs,history.rs,session/editing.rs,session/save.rs}`; `engine/src/tests.rs` | `sessions.py`, history, shared executor commands; `tests/test_sessions_executor.py` | Session history and supported page/content edits are implemented and tested; native undo/redo observed for pages, added text/image; broader history parity not claimed |
| Shared typed command execution and approval | `automation/src/{tools.rs,dispatch.rs,error.rs}`; engine command catalog; hostile-argument integration tests | `tools/{executor,commands,registry}.py`; page rotate/delete/reorder/history and merge/split/extract/search/text/image export dispatch through ToolExecutor | Implemented for currently exposed UI actions; individual native E2E evidence remains incomplete |
| Document creation: blank pages, text, images | `create/src/{lib.rs,extract.rs,upright_image.rs,text_font.rs,tests.rs}`; `automation` `doc_create`; UI `workflows/create_ui.rs`; `tests/it/create.rs` | P1/P2 services and File/Organize UI; bounded Helvetica WinAnsi text and PNG/JPEG input; creation/session tests and native evidence in E2E report | Partial; native create/save/reopen verified; no font/source parity claim |
| Shapes, tables, backgrounds and rich page layout | The inspected `create` API exposes blank/text/image creation; no general table or shape-authoring API was identified there. Mark/background functions live in `edit` | No authoring canvas or creation service | Missing; proposed scope must define feature semantics before implementation |
| Existing text selection/edit/replace/add/delete/style/layout | `edit/src/text/**`, `edit/src/added/**`, `content`; automation text tools; `ui-egui/src/tools/{edit_text_ui.rs,edit_text_tool.rs,replace_ui.rs,content_ui.rs}`; edit/engine tests | TechnoPDF-added tagged text can be listed, replaced and moved as one block. A source-authored line can be mouse-selected and replaced when it is an isolated WinAnsi Courier run or a simple font with explicit widths, equal character/space counts and equal measured advance; source-authored dragging and general style/layout are unsupported | Real Qt mouse events cover tagged-block drag preview/commit/cancel, undo/redo, Save As, close/reopen, extraction/render and source hash. Fresh native Windows clicks on two visible added-text blocks reported “No text run at that point”; native text dragging and persistence remain unverified and P3 remains open |
| Existing image/object selection and transforms | `edit/src/{images.rs,objects.rs,objects/clip.rs,added/**}`; automation object tools; `ui-egui/src/tools/{object_ui.rs,content_ui.rs}` and canvas selection | A supported isolated image draw can be click-selected, moved, resized, rotated, replaced with a bounded PNG/JPEG, or deleted through revision-checked session commands | QtTest mouse events cover click selection, outside deselection, move/resize gesture dispatch, 50–200% zoom, portrait/landscape, scrolled pages and simulated DPR 1.5/2.0; rotate/replace/delete remain covered by service/offscreen UI tests. Direct native Windows interaction remains unverified; arbitrary object editing remains unsupported |
| Font metrics, shaping, encoding, fallback and embedding | `fonts/src/{pdf.rs,shaping.rs,source_shaping.rs,embedding.rs,plan.rs,script.rs,shaped_text.rs}`; font tests and embedded craft-font build inputs | No general Python font engine or font embedding boundary; P2 creation uses Base-14 Helvetica WinAnsi and constrained P3 source text editing uses Courier or explicit widths | General shaping/fallback/embedding is missing; substantial dependency/license/asset review required |
| Annotations, comments, links, stamps, markup and shapes | `annot/src/{create.rs,modify.rs,appearance.rs,draw.rs,links.rs,types.rs}`; `ui-egui/src/tools/comments/**`; `annot` tests and UI integration tests | No annotation backend or UI; rewrites refuse documents containing several unsupported semantic structures | Missing |
| Watermarks, headers/footers, backgrounds, Bates | `edit/src/apply.rs`; automation document marks and Bates commands; UI prepare/mark workflows | No implementation | Missing |
| Crop/page boxes, page size, labels, bookmarks, attachments, transitions, templates | `organize/src/**`; UI organize/pages/bookmark/attachment panels; organize and automation integration tests | No corresponding operations or UI | Missing |
| AcroForms: read, fill, create/edit fields, values, appearances, calculations and ordering | `forms/src/**`; automation `forms.rs`; UI `panels/fields.rs`, `tools/forms_ui.rs`; `forms/src/tests.rs` | No form reader/editor; current rewrite guard refuses forms | Missing |
| Visual Fill & Sign | `ui-egui/src/tools/fill_sign/**`, `tools/fill_sign.rs`; image/text signatures are visually distinct from digital signatures | No signing UI/feature | Missing |
| Cryptographic signatures, validation, certificates, incremental signing, timestamps/LTV | `sign/src/**`, `sign/README.md`; UI sign panels/dialogs; `sign/tests/it/**` | No signing/validation; signed documents are refused for rewrite | Missing; requires dedicated incremental-write and signature-preservation design |
| Redaction and sanitization | `redact/src/{lib.rs,inter*,verify/**,sanitize.rs}`; UI redact workflows; hostile, operator, pattern, and verification tests | No redaction marks or removal; no sanitizer | Missing; must be a fail-closed independently verified milestone |
| Encryption/password/permissions | `crypt` is a facade over pinned craft-pdf cryptography; tests `crypt/tests/it/**`; exact transitive source needs separate audit before port | Password-protected read-only text/render path is partial; encrypted rewrites are blocked | Partial read-only support; write/encryption feature missing |
| Optimization, size reduction, object cleanup, hidden information | `optimize/src/**`, `redact::sanitize`; UI optimize workflow; hostile/image tests | No optimizer | Missing |
| OCR, accessibility, tagging, preflight, compare, measurement, print and color workflows | Upstream crates `ocr`, `a11y`, `preflight`, `compare`, `measure`, `print`; UI panels/tools and corresponding tests | No such product workflows | Missing |
| Create PDF from images/text and convert Office to PDF | `create` APIs and UI workflows; `office.rs` invokes installed LibreOffice with time/resource bounds; automation `doc_create_multiple`; optional LO tests | No creation or conversion workflow | Missing; Office conversion requires optional external LibreOffice and is not an open-source Python dependency |
| Export PDF content to DOCX/RTF/HTML/Markdown/PPTX | `export/src/{as_docx.rs,as_rtf.rs,as_html.rs,as_markdown.rs,pptx.rs}` plus pinned craft-libs format crates; reflow semantics documented | Exports page text and raster images only | Missing for structured conversions |
| Batch/Bates, JavaScript/XFA scripting, portfolio/3D/media and advanced document operations | Automation tool catalog includes these families; concrete modules across automation and relevant crates; UI/test presence varies by feature | No equivalent implementations | Missing / requires feature-specific source audit before any claim |
| AI, BYOK and MCP | Separate proposed TechnoPDF features; these are not required for conventional PDF editing | Dependencies/config declarations exist; no agent or MCP runtime modules | Missing; explicitly suspended and out of this phase plan |

## Upstream implementation map

Primary Rust ownership is layered, not a single editor crate:

| Layer | Relevant crates/modules |
|---|---|
| UI and user workflows | `apps/pdfcraft`; `ui-egui/src/{commands.rs,commands/catalog.rs,canvas/**,panels/**,tools/**,workflows/**}` |
| PDF session/history | `engine/src/{document.rs,session.rs,history.rs,commands.rs,session/**}` |
| Object model and syntax | `model`, `cos`, `filters`, `content`, `geom` |
| Creation, editing and organization | `create`, `edit`, `organize`, `fonts` |
| Semantic features | `annot`, `forms`, `xfa`, `xfdf`, `sign`, `redact`, `crypt`, `optimize`, `a11y`, `ocr`, `preflight`, `compare`, `measure`, `print` |
| Headless commands | `automation/src/{tools.rs,dispatch.rs,documents.rs,content.rs,forms.rs,comments.rs,assemble.rs,...}` |
| Export and interoperability | `export`; `create/src/office.rs` (LibreOffice process boundary) |

Upstream evidence reviewed for this milestone includes the creation/edit/font/annotation/form/sign/redact/optimize/organize/engine/automation source paths and representative crate/UI/integration test files cited above. Tests were inspected, not executed. Cargo execution remains separately blocked in prior status by an uncached pinned `egui` Git dependency.

## Current Python end-to-end evidence

| Workflow | Observed evidence | Remaining gap |
|---|---|---|
| Open native viewer and render multipage PDF | Day 3/Day 4 status records native open and observed page rendering | Repeatable screenshot/evidence bundle and complete navigation/zoom/error-state script |
| Rotate selected page, Undo, Redo, Save As/reopen | Native Save As output reopened in a second tab; pypdf confirms 3 pages and page 2 `/Rotate=90`; source hash unchanged | Evidence is for the documented rotation fixture, not every page operation |
| Merge/split/extract/reorder/delete/search/export | Native merge, split, extraction, reorder, deletion, search, text export and PNG export were observed; outputs were independently inspected where recorded above | Split/image destination-folder selection needs repeatable explicit-path evidence; screenshots and full action logs are not consistently captured |
| Blank/text/image creation and page text/image insertion | `technopdf.pdf.creation`, typed file/session commands, File/Organize native menus | P1/P2 creation scope implemented; Helvetica WinAnsi only for text; PNG/JPEG images; native evidence recorded in `docs/E2E_TEST_REPORT.md` |
| Existing content inventory/edit, annotation, forms/sign/redact | Read-only text-run/image-draw inventory is available. Added text supports bounded replacement and tagged-block movement; a constrained isolated source-authored WinAnsi line is replaceable for Courier or explicit-width simple fonts when its advance is preserved. A unique image draw in an isolated stream supports selected move/resize/delete/rotation/replacement within its refusal matrix. General source text movement/style edits, annotations, forms, signatures and redaction remain unavailable. | Service/executor and real Qt event coverage exists for added-text movement and the supported P3 matrix. The latest native Windows click test failed to hit either visible added-text block. Native P3 text selection/drag/save-reopen remains open; later feature groups remain not started |


## Automation catalog index

The pinned `crates/automation/src/tools.rs` contains 181 distinct literal tool identifiers matching the catalog constructor. This index is a catalog inventory only; it does not assert that the current Python app implements them or that each tool has native UI.

- **accessibility:** `accessibility_autotag_apply`, `accessibility_autotag_form_fields`, `accessibility_autotag_preview`, `accessibility_check`, `accessibility_figures`, `accessibility_find_untagged`, `accessibility_fix`, `accessibility_layout_table_to_blocks`, `accessibility_mark_tag_artifact`, `accessibility_move_tag`, `accessibility_report`, `accessibility_review_html`, `accessibility_review_load`, `accessibility_review_record`, `accessibility_review_save`, `accessibility_set_alt`, `accessibility_set_tag_property`, `accessibility_tag_content`, `accessibility_tags`
- **action:** `action_list`, `action_run`
- **attachment:** `attachment_add`, `attachment_delete`, `attachment_edit`
- **bookmark:** `bookmark_delete`, `bookmark_move`, `bookmark_rename`, `bookmark_set_page`
- **command:** `command_batch`, `command_list`, `command_run`
- **comment:** `comment_delete`, `comment_edit`, `comment_image_preview`, `comment_list`, `comment_lock`, `comment_mark`, `comment_popup`, `comment_reply`, `comment_set_status`
- **comments:** `comments_hide`, `comments_summarize`
- **content:** `content_delete`, `content_list`, `content_update`
- **doc:** `doc`, `doc_audit_space`, `doc_backdrops`, `doc_background`, `doc_batch`, `doc_bates_multi`, `doc_close`, `doc_combine`, `doc_compare`, `doc_compare_mark`, `doc_compare_report`, `doc_convert_colours`, `doc_create_multiple`, `doc_export_all_images`, `doc_export_data`, `doc_export_images`, `doc_export_office`, `doc_export_text`, `doc_fix_hairlines`, `doc_flatten`, `doc_import_data`, `doc_info`, `doc_initial_view`, `doc_inspect`, `doc_list`, `doc_open`, `doc_open_revision`, `doc_optimize`, `doc_printer_marks`, `doc_reduce`, `doc_remove_marks`, `doc_revisions`, `doc_set_info`, `doc_split`, `doc_unprotect`, `doc_watermark`
- **edit:** `edit_redo`, `edit_undo`
- **fill:** `fill_sign_date_format`
- **form:** `form_actions`, `form_calculation_order`, `form_delete_field`, `form_detect_fields`, `form_fields`, `form_merge_data`, `form_reset`, `form_set_actions`, `form_set_image`, `form_set_script`, `form_tab_order`
- **image:** `image_edit`, `image_hit`, `image_save`
- **js:** `js_advance`, `js_document_scripts`, `js_enabled`, `js_page`, `js_run`, `js_set_document_script`
- **layer:** `layer_set`
- **link:** `link_add`, `link_delete`, `link_edit`, `link_list`, `link_open`, `link_run_javascript`
- **links:** `links_from_urls`, `links_remove`
- **measure:** `measure_area`, `measure_distance`, `measure_export`, `measure_info`, `measure_list`, `measure_perimeter`, `measure_scale`, `measure_snap`
- **model:** `model_add`, `model_render`
- **object:** `object_copy`, `object_list`, `object_move`, `object_paste`
- **ocr:** `ocr_dictionary`, `ocr_recognize`, `ocr_recognize_files`, `ocr_review_apply`, `ocr_status`, `ocr_words`
- **page:** `page`, `page_delete`, `page_duplicate`, `page_enhance_camera`, `page_enhance_scan`, `page_extract`, `page_images`, `page_insert_blank`, `page_insert_file`, `page_move`, `page_number`, `page_render`, `page_replace`, `page_reverse`, `page_rotate`, `page_template_set_hidden`, `page_template_spawn`, `page_templates`
- **pdfa:** `pdfa_convert`, `pdfa_verify`
- **print:** `print_color_profiles`, `print_readiness`
- **printer:** `printer_options`
- **printers:** `printers`
- **redact:** `redact_clear`
- **render:** `render_preview`
- **sign:** `sign_document`, `sign_id_create`, `sign_keychain_ids`, `sign_list`, `sign_trust`, `sign_windows_ids`
- **stamp:** `stamp_custom`
- **standards:** `standards_remove_id`
- **text:** `text_edit`, `text_edit_layout`, `text_extract`, `text_find`, `text_font_files`, `text_font_import`, `text_fonts`, `text_lines`, `text_paragraphs`, `text_prepare`, `text_replace`, `text_script`, `text_word_count`
- **view:** `view_reading_colors`
