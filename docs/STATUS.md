# Status

## Current expanded roadmap status (2026-11-30)

### MVP boundary (clarified 2026-12-03)

MVP covers P0–P3: offline viewer/navigation, page operations, blank/text/image creation, text/image insertion, undo/redo, safe Save As, and bounded editing of TechnoPDF-added text plus supported isolated image draws. General text styling, annotations, forms, signatures, redaction, conversion, AI/BYOK and MCP are outside MVP. P0–P2 are complete. P3 remains open because the current native text-selection attempt fails, the full native editing/save-reopen matrix is incomplete, and source-authored text editing remains intentionally limited. Native Windows image gestures and text insertion passed on a disposable PDF; the newer text drag command is covered by real Qt widget events but its fresh native workflow failed hit testing. Details are in `docs/E2E_TEST_REPORT.md`.

- P0 functional recovery: complete.
- P1 blank PDF and page operations: complete.
- P2 text/image creation and page insertion: complete.
- P3 content editing: in progress; TechnoPDF-added text replacement and tagged-block movement, source-authored line replacement for fixed-width Courier or simple WinAnsi fonts with explicit metrics, and supported image move/resize/delete/rotation/replacement route through revision-bound commands. Added text can be selected and body-dragged in the canvas; real-PDF Qt tests cover preview, commit, cancel, history and save/reopen. The native text click path currently reports “No text run at that point” on two visible blocks; native drag/save/reopen evidence remains open. Source text replacement requires one isolated stream, equal character count/space count, matching measured advance, and unrotated matching page boxes. General text/style editing and broader image transforms remain unsupported.
- Native P4–P8: not started. Optional Angular web feature slices are tracked separately; Day 5 AI/BYOK and Day 6 MCP remain suspended.
- Implemented-feature check: see [IMPLEMENTED_FEATURE_AUDIT.md](IMPLEMENTED_FEATURE_AUDIT.md) for service/executor/UI/test/native-evidence classification of every currently implemented feature group.

### MVP scope and current verification (2026-12-03)

- MVP is limited to P0–P3 as defined in `docs/PLAN.md`; P4–P8 are later scope, while the required release quality and packaging gates still apply before a release-ready claim.
- Current workspace checks are being rerun for this P3 text movement change; final results are recorded below after the run.
- Native Windows: on disposable `_mvp_ui_fixture/mvp-test.pdf`, added an image, fitted the page, selected it, moved/resized it with canvas drags, deleted it, and added visible text. For the new text movement, two visible added-text blocks were clicked with Select Text to Move/Replace enabled; both attempts reported “No text run at that point.” No native text drag or saved-output validation completed. P3 and MVP remain in progress.

### P3 canvas and close/reopen recovery (2026-12-03)

- Diagnosis: the earlier native selection miss is best explained by Windows desktop automation coordinate mapping. The observed pointer did not consistently match the requested point. Read-only specialist review found the application maps widget-local Qt event coordinates against the rendered pixmap's device-independent size. Actual Qt widget mouse events now select images across 50%, 100%, 150% and 200% zoom, portrait and landscape pages, and scrolled views; simulated pixmap DPR 1.5 and 2.0 cases also pass. Rotation and nonzero CropBox origins are explicitly refused by the current support contract. The true native desktop click path remains unverified.
- Real-widget tests exposed two actual defects and both are fixed: clicking outside an existing selection now clears its outline while an inside press retains it for a drag; tab close now closes PDFium before deleting the session's temporary revision, avoiding Windows file-lock cleanup failures.
- Added `test_canvas_resize_text_edit_save_as_close_reopen_real_pdf`: mouse selection, resize press/move/release, revision update, undo/redo, supported source-authored Courier line selection/replacement on a separate page, real `save_as_action`, tab close, app reopen, independent pypdf extraction/image-bound inspection, PDFium render, and original source SHA-256 preservation. Save dialog return is deterministic; the production Save As handler remains in use.
- Added Qt evidence captures under `docs/evidence/p3/`: selected image, resized image, selected text, and saved/reopened output. These are captures from the actual Qt integration window and are not represented as Windows desktop screenshots.
- Focused P3 canvas tests: **13 passed**. Full pytest: **115 passed**; Ruff check, Ruff format check (66 files), mypy (21 source files), JSON manifest parse, and `git diff --check` passed. After approval to let uv write its interpreter cache outside the workspace, `uv build --offline` passed and produced `dist/technopdf_studio-0.1.0.tar.gz` and `dist/technopdf_studio-0.1.0-py3-none-any.whl`.
- P3 remains in progress for native text-drag retest, native save/reopen evidence and the source-authored text support/refusal matrix. Added-text movement is covered by a real-widget Qt drag test and a service test. Native added-image gestures and text insertion have direct Windows evidence; real-widget Qt tests cover integrated save/reopen. General source text styling/layout, arbitrary objects, broad crop/rotation support, and hostile-PDF corpus coverage remain out of this MVP slice.

### P3 tagged added-text movement (2026-12-03)

- Added `text_transform_added` to the typed session executor. It moves exactly one UUID-tagged TechnoPDF text stream by bounded `dx`/`dy`, refuses stale/ambiguous handles, unsupported stream shapes and page overflow, and publishes a single revision-bound history operation.
- The native canvas can select a tagged added-text block, preview a body drag, and commit on release; Escape or release outside the canvas cancels. Source-authored text remains replacement-only.
- `test_app_added_text_moves_as_one_tagged_block_and_preserves_other_content` and `test_canvas_drag_moves_added_text_with_preview_cancel_history_and_save_reopen` pass. The UI test uses Qt mouse press/move/release and verifies neighbor/source text and image retention, cancellation, undo/redo, a second drag at 130%, Save As, close/reopen, extraction, PDFium render and original source hash.
- The prior native build failed to select text because generic extracted-text runs were required before tagged-block hit testing. The order is fixed; a regression test deliberately hides generic text runs and verifies the click/drag still succeeds. Native retest was blocked because CUA clicks fell outside the app window, so P3/MVP stay open until a fresh native pass.
- Final checks after the UI fix: full pytest **117 passed**; Ruff check passed; Ruff format check passed (66 files); mypy passed (21 source files); migration manifest JSON valid; `git diff --check` passed with expected Windows line-ending notices. `uv build --offline` passed and rebuilt the sdist and wheel.

### Reference-inspired native workspace shell (2026-12-03)

- Added a dark default workspace, Read/Edit/Convert/E-Sign mode strip, tool search field, and a left action rail wired to text/image selection and text/image insertion. Existing File/Edit/View/Organize menus remain available. Convert and E-Sign are labeled as outside current MVP; no unsupported feature behavior is implied.
- Added `test_workspace_shell_exposes_reference_modes_and_interactive_tool_rail` for mode labels, selected Read mode, dark default and action wiring. Full pytest **118 passed**; Ruff, format, mypy and diff checks passed.
- This is a shell improvement, not a visual clone of the shared reference. The reference's two-page spread and right comments/bookmarks rail are not implemented. Fresh native visual verification remains open because the Windows desktop bridge could not target the new window.

## Day 1 — Repository analysis and Python foundation

**State:** Complete; at Day 1 closure the viewer milestone had not started.

### Agents and skills used

- Primary engineering lead: `.agents/skills/python-source-port/SKILL.md`, `.agents/skills/parity-testing/SKILL.md`, and `.agents/skills/security-license-review/SKILL.md` workflows applied to implementation and evidence.
- `rust_repository_analyst` (read-only): `rust-source-analysis` and `parity-testing`; read the pinned Git objects and reported exact geometry tests plus adjacent model/session/tool contracts. No files changed.
- `security_license_auditor` (read-only): `security-license-review`; reviewed the pinned license and notice files, resolved dependencies policy, and distribution exclusion guardrails. No files changed.
- No concurrent edits were delegated; all project edits were made by the primary agent.

### Upstream source analyzed

PDFCraft source was read using `git show`/`git ls-tree` at `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6`. The craft-libs pin was confirmed from that revision's `Cargo.toml` and `Cargo.lock` as `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844`; all craft-libs notice and license material was read from that pinned Git object, not the newer checked-out branch. Both reference worktrees remain unchanged.

Analyzed geometry files:

- `references/pdfcraft:crates/geom/src/lib.rs` — `PageRect` normalization and quarter-turn rotation normalization.
- `references/pdfcraft:crates/geom/src/perspective.rs` — four-point projective transform solving, finite checks, Gaussian elimination with partial pivoting, convex quadrilateral validation and reading-order normalization.
- `references/pdfcraft:crates/geom/src/quad_points.rs` — complete `/QuadPoints` grouping, finite binary32 range validation, binary32 rounding, invalid-group skipping, and partial-tail dropping.
- Adjacent contracts were checked in `crates/model/src/lib.rs`, `crates/engine/src/document.rs`, `crates/engine/src/session.rs`, and `crates/automation/src/{lib.rs,tools.rs,dispatch.rs,error.rs}`.

### Python files created

- `src/technopdf/__init__.py`
- `src/technopdf/errors.py`
- `src/technopdf/config.py`
- `src/technopdf/pdf/__init__.py`
- `src/technopdf/pdf/geometry.py`
- `src/technopdf/pdf/models.py`
- `src/technopdf/pdf/interfaces.py`
- `src/technopdf/tools/__init__.py`
- `src/technopdf/tools/registry.py`
- `src/technopdf/py.typed`
- `tests/test_geometry.py`
- `tests/test_foundation.py`

Other Day 1 artifacts: `pyproject.toml`, `uv.lock`, `.gitignore`, `.github/workflows/ci.yml`, root `LICENSE`, `licenses/policy.toml`, `licenses/dependency-audit.csv`, `licenses/dependency-audit.md`, and exact-pinned PDFCraft/craft-libs license and attribution copies under `licenses/upstream/`. `README.md` and `migration/manifest.json` were updated. The Python package uses `src/` layout and explicitly excludes `references/` from source distribution inputs.

### Algorithms and contracts implemented

- Ported all three source geometry modules: `PageRect.new` with binary32 storage semantics; `Rotation.from_degrees` with Euclidean modulo; `Homography.from_points`/`apply` with the source's 8-equation system, max-absolute partial pivoting and finite/degeneracy checks; `order_quad` with normalized centroid-angle ordering, top-left rotation, convexity/area checks; and `usable_quads` with binary32 rounding and whole-group rejection.
- Converted all 15 inline upstream geometry tests into Pytest cases with the upstream names and assertions represented in `tests/test_geometry.py`.
- Added minimal immutable `PdfDocumentInfo`/`PdfPageInfo` summary types. They intentionally do not model the complete upstream PDF object/page tree or `Document` state.
- Defined `PdfDocumentReader`, `PdfDocumentWriter`, `PageRenderer`, and `DocumentSession` protocols; these are boundaries only and do not provide PDF operations yet.
- Defined transport-neutral `ToolSpec`, `ToolResult`, handler and registry protocols. Dispatch, schema validation and approval enforcement remain future work.
- Added typed expected-failure classes and a TOML configuration loader with safe defaults and disabled-by-default AI transfer consent.

### Dependencies and environment

- Host default Python: 3.11.6. Installed and used uv-managed CPython 3.12.13; `uv` is 0.11.7. The runtime/cache were redirected to the permitted temp directory because default Codex user cache paths returned access denied.
- `uv sync --locked --all-extras` resolved 107 locked packages and installed 104 applicable packages on Windows; three platform-conditional packages are not installed on this host. Direct runtime dependencies include PySide6, pypdf, pikepdf, pypdfium2, Pillow, keyring and the official MCP SDK. OpenAI/Gemini/Deep Agents/LangGraph integrations are declared in the optional `ai` extra. `uv.lock` pins the resolved dependency set.
- The canonical PySide6 package is used: the Essentials-only distribution failed to load QtCore/QtWidgets DLLs on Windows because the package initializer was absent. A direct `PySide6.QtWidgets` import succeeded after restoring the canonical distribution. It currently brings Qt WebEngine transitively; the application does not use it or implement a browser frontend.

### Verification — actual results

- `uv sync --all-extras` — passed; resolved 107 packages and synchronized the environment.
- `uv run pytest -q` — passed: **22 passed** (15 converted upstream geometry cases, one additional binary32 edge case, and 6 foundation cases).
- `uv run ruff check .` — passed: **All checks passed**. Ruff is configured to exclude the read-only `references/` trees.
- `uv run ruff format --check .` — passed: **28 files already formatted**.
- `uv run mypy src` — passed: **9 source files checked, no issues**.
- `uv run python -c "from PySide6.QtWidgets import QWidget; print('PySide6 QtWidgets import OK')"` — passed.
- `uv build` — passed for source distribution and wheel. Archive inspection found **0 reference paths** in either artifact; upstream license/notice files were present in both.
- License metadata inventory covered **107 locked distributions**. No missing license metadata remained after checking the three non-Windows conditional packages against their versioned PyPI records. See `licenses/dependency-audit.csv` and `licenses/dependency-audit.md`.
- The initial Ruff run scanned upstream reference files; fixed by excluding `references/`. The Essentials-only PySide smoke test failed as recorded above; restored the canonical package and verified the Qt Widgets import. No reference repository files were changed.
- Python tests are converted source assertions; the Rust test suite and cross-runtime numeric differential harness were not run. Geometry is therefore verified against converted upstream test cases, but is not claimed as a complete crate migration.

### Migration parity status

- `migration/manifest.json` records exact source commits/paths, destination paths, strategy, implemented scope, test paths and evidence.
- `pdfcraft-geom`'s three source files and 15 corresponding assertions are implemented and passing. Parity is limited to those converted cases; there is no cross-runtime differential run, and no broader crate/module is marked fully migrated.
- Document models are foundation-only and tested for their declared Python invariants. PDF backend protocols and tool registry contracts are interface-only; neither implements behavior or claims parity.

### Security and licensing findings

- Added an SPDX-oriented allow/review/block policy. Preserve exact upstream dual-license texts, `NOTICE`, and `ATTRIBUTION.md` from the two pinned source revisions; project license is Apache-2.0.
- Dependency metadata inventory shows PySide6's `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` declaration; release should use and comply with the LGPL alternative, including Qt runtime relinking/replacement terms and notices. Bundled Qt/PDFium native binaries still need a release-specific audit.
- Deep Agents currently adds Anthropic SDK packages transitively. Application provider construction must remain allowlisted to OpenAI and Google Gemini only; those unused transitive packages are not enabled providers.
- References are explicitly excluded from source-build inputs and were confirmed absent from wheel/sdist. No upstream logos, fonts, or images were copied. A final font/icon/native-asset audit remains a release gate.
- Configuration has AI network consent false by default. Executor-level approvals, symlink-safe roots and actual document I/O are not implemented yet.

### Blockers and Day 2 readiness

- No Day 1 implementation blocker. The host itself still exposes Python 3.11 by default; local commands used the managed 3.12 interpreter through uv. CI installs Python 3.12 explicitly.
- At Day 1 closure, Day 2 was ready to begin after review: the package, pinned geometry base, protocols, Qt dependency and CI gates were in place. Day 2 was subsequently approved and completed below.

### Git diff summary

The Day 1 files were staged after review and committed locally as `ff6eee4` (`Establish Day 1 Python foundation`). No push was made.

## Day 2 — Native desktop PDF viewer

**State:** Implementation complete; stopped at the Day 2 review boundary. Day 3 was separately authorized and is recorded below.

### Delegation and source evidence

- Invoked read-only Rust Repository Analyst and Python Migration Architect agents for source/path analysis, plus PDF Engine Engineer and PySide6 Desktop Engineer for non-overlapping implementation ownership, and an independent QA/Parity Engineer for review. The renderer agent owned `src/technopdf/pdf/render.py` and `tests/test_render.py`; the desktop agent owned `src/technopdf/ui/`, `src/technopdf/__main__.py`, and `tests/test_ui.py`. The primary agent handled integration, manifest/status, launch metadata, and final gates.
- Applied `.agents/skills/{rust-source-analysis,python-source-port,pdf-engine,qt-desktop,parity-testing,security-license-review}/SKILL.md` workflows. Source agents were read-only.
- At PDFCraft commit `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6` and craft-libs pin `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844`, inspected actual viewer paths: `crates/render/src/raster.rs`, `crates/render/src/raster/pool.rs`, `crates/engine/src/open.rs`, `crates/ui-egui/src/platform/open_worker.rs`, `crates/ui-egui/src/app/files.rs`, `crates/ui-egui/src/workflows/files.rs`, `crates/ui-egui/src/canvas.rs`, `crates/ui-egui/src/canvas/zoom.rs`, `crates/ui-egui/src/canvas/cache.rs`, `crates/ui-egui/src/panels/pages.rs`, `crates/ui-egui/src/chrome/doc_tabs.rs`, and `apps/pdfcraft/src/main.rs`.
- Upstream tests reviewed (not run): `crates/render/src/raster/tests.rs`, `crates/render/src/raster/pool.rs`, `crates/ui-egui/tests/it/view.rs`, `crates/ui-egui/tests/it/viewer.rs`, `crates/ui-egui/src/platform/open_worker/tests.rs`, `crates/ui-egui/src/canvas/tests.rs`, and `apps/pdfcraft/src/tests.rs`. Rust rendering and UI use distinct architecture; no Rust/Python pixel parity is claimed.

### Implementation

- `src/technopdf/pdf/render.py` provides `PdfiumRenderer`: opens local documents, captures metadata/page count, reports rotated display dimensions, renders one-based pages and proportional thumbnails as PNG bytes, validates password/encryption behavior, rejects invalid pages, enforces configurable file/dimension/pixel limits, and closes page/bitmap/document native resources explicitly. A process-wide reentrant lock serializes PDFium operations; no native PDFium object crosses the worker boundary. PNG bytes are copied out before the bitmap closes.
- `src/technopdf/ui/window.py` provides a native `QMainWindow` with menus, open dialog, toolbar, document tabs, thumbnail list, scrollable page view, page navigation, zoom and fit controls, drag-and-drop, light/dark themes, duplicate-open handling, errors, and close cleanup. Document open uses a background QRunnable; rendering uses a single-thread `QThreadPool`, monotonic request IDs, per-document request ownership, stale-result rejection, lazy nearby thumbnails, bounded page/thumbnail pixmap caches, and signal delivery back to the UI thread. Each tab owns its document adapter and renderer.
- `src/technopdf/__main__.py` and the `technopdf-studio` project script provide launch entry points. `PdfiumRenderer` operations are read-only; opening/viewing does not write the source file.
- `tests/test_render.py` uses deterministic pypdf-generated fixtures for multi-page/mixed-size, rotated, invalid, encrypted, scale/thumbnail, limit, invalid-page, and close behavior. `tests/test_ui.py` covers tabs, page navigation, zoom, close lifecycle, and stale rendering rejection.
- `.gitignore` now excludes `references/`, `.agents/`, `.codex/`, `.venv/`, uv caches, Python caches, and build outputs. Pinned upstream notices/licenses remain in `licenses/upstream/`.

### Validation evidence

- `uv sync --locked --all-extras` — passed (107 packages resolved; 104 installed for this Windows platform).
- `uv run pytest -q` — passed: **29 passed**.
- `uv run ruff check .` — passed.
- `uv run ruff format --check .` — passed: **25 files already formatted**.
- `uv run mypy src` — passed: **13 source files, no issues**.
- `uv build` — passed for sdist and wheel. Day 1 package inspection already established reference trees are excluded and upstream notices included; the Day 2 packaging metadata now also exposes the native launch script.
- `uv run pytest -q tests/test_ui.py` with `QT_QPA_PLATFORM=offscreen` — **5 passed**, including background document-open retention and encrypted-PDF prompt/retry/cancel cases. A native Windows run of `uv run technopdf-studio day2-smoke.pdf` opened a real three-page PDF, displayed all three rendered thumbnails, navigated from page 1/3 to 2/3, visibly zoomed, and closed with Ctrl+W. SHA-256 before and after the viewer run was unchanged: `171F66042133EE0D290156092BA73E9649E76CAA21DB13F2473957A3E26C4EC7`.
- A pytest-qt add attempt could not reach PyPI because DNS/network access was unavailable; Qt UI tests use PySide6 and Qt's offscreen platform with existing pytest.
- `uv add --dev pytest-qt>=4.4,<5` — not completed: PyPI DNS lookup failed. This did not modify `uv.lock`; no pytest-qt dependency is claimed.
- Initial integration review caught and corrected a rotated-dimension assertion, UI runtime protocol validation, renderer adapter wrapping, UI thread opening, and strict typing/lint issues. Final gate results above are post-fix.

### Security, license, and limitations

- Password strings are passed only to PDFium and are not logged. Errors are generic at PDFium parse boundaries; no embedded JavaScript is executed and no cloud transfer is present. Input PDF reads are bounded by file-size and rendering limits.
- This viewer scope has no writer, so it does not alter source files. It does not claim signature preservation or incremental save behavior.
- pypdfium2/PDFium and pypdf are native/parser dependencies handling untrusted data. The audit artifacts and Qt LGPL relinking/notices requirement from Day 1 remain applicable; a release-specific audit of the actual bundled native runtime is still required.
- UI scale controls render the current page; lazy loading is current page plus a two-page neighborhood for thumbnails, not continuous multi-page scrolling. Fit dimensions are based on page metadata. Native rendering remains serialized globally, which favors safety over parallel throughput.
- The renderer does not implement PDFCraft's tile renderer/cache strategy and uses dependency replacement, so no rendering pixel parity is asserted. UI behavior is tested with deterministic local session doubles and a native launch; native full document visual verification and independent PDF validator comparison were not run.

### Day 3 readiness and Git

- Day 2 viewer and renderer scope was ready for review with local gates passing; the conditional review fixes above were completed before Day 3 operations work. The optional `pytest-qt` dependency remains unavailable in the environment. Day 3 work is separately authorized and recorded below.
- Baseline commit: `ff6eee4`. Day 2 changes remain uncommitted. No remote push was performed.


## Day 3 — PDF organization and core document operations

**State:** Implementation and automated gates complete; stopped at the Day 3 review boundary. Day 4 has not started.

### Agents, skills, and source review

- Used the configured Rust Repository Analyst, Python Migration Architect, PDF Engine Engineer, PySide6 Desktop Engineer, independent QA/Parity Engineer, and Security/License Auditor roles. Source and independent security/QA reviews were read-only; implementation ownership was split between PDF operations/text/export, Qt UI, and typed tool contracts/status integration.
- Applied the repository skills `rust-source-analysis`, `python-source-port`, `pdf-engine`, `qt-desktop`, `parity-testing`, and `security-license-review`.
- At PDFCraft `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6` and craft-libs `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844`, reviewed `crates/organize/src/lib.rs` (`PageWalk`, `walk`, `INHERITABLE`, `rebuild`, page actions), `crates/organize/src/import/combine.rs` (`extract_pages`, `SplitBy`, `split_ranges`, `split`, `combine`, `combine_selected`), `crates/organize/src/import/copy.rs` (`Copier`), `crates/engine/src/session/files.rs`, `crates/engine/src/export.rs`, and automation contracts/tests under `crates/automation/src/{pages,tools,dispatch,assemble}.rs` and `crates/automation/tests/it/{page_actions,find_text,text_copy,automation}.rs`. Also reviewed relevant UI behavior in `crates/ui-egui/src/{panels/pages.rs,workflows/files.rs,app/files.rs,canvas.rs,canvas/zoom.rs,canvas/cache.rs,chrome/doc_tabs.rs}`. References remained read-only.

### Implementation

- Added `src/technopdf/pdf/operations.py`: typed requests/results, inspection, merge, split by inclusive ranges or individual pages, extraction/export, quarter-turn rotation, delete, reorder, one-based public page numbers, validation, managed copy-on-write revisions, rollback, approved roots, atomic no-clobber Save As, and strict output validation.
- Added `src/technopdf/pdf/text.py`: page/document text extraction, case-configurable search with one-based result pages, UTF-8 export, scanned/no-text distinction, and password-authenticated read-only extraction/search/export. Rewrites of encrypted documents remain blocked.
- Added `src/technopdf/pdf/export.py`: PNG/JPEG exports through the existing `PdfiumRenderer`, bounded DPI, deterministic names, selected pages, and cleanup on failure.
- Updated `src/technopdf/ui/window.py`: native Organize actions, merge/split/extract/rotate/delete/reorder, multi-select thumbnails and reorder gesture, Save As, search/result navigation, text export, PNG/JPEG export, background jobs, dirty state and Save As/Discard/Cancel close flow. Destructive delete asks for confirmation.
- Added `src/technopdf/tools/operation_contracts.py` for source-verified operation names and typed JSON argument contracts. It deliberately does not add dispatch handlers, executor approvals, an MCP server, or an agent.
- Tests added/extended: `tests/test_operations.py`, `tests/test_text_export.py`, `tests/test_operation_contracts.py`, and `tests/test_ui.py`. Behavior tests cover markers/order, mixed sizes and rotation, inherited page properties, selection bounds, deletion constraints, rollback, source hashes, encrypted text, output parser/render validation, and UI operation/session integration. These are source-guided Python behavior tests, not one-to-one translations of named Rust tests.

### Validation and smoke evidence

- `uv sync --locked --all-extras` — no Day 3 dependency or lockfile changes; prior locked sync remained valid.
- `uv run pytest -q` — **58 passed** after adding native Save As action coverage and the default working-directory open regression.
- `uv run ruff check .` — passed.
- `uv run ruff format --check .` — passed; **41 files already formatted**.
- `uv run mypy src` — passed; **17 source files, no issues**.
- `uv build` — passed; source distribution and wheel built.
- Native Windows launch opened the generated three-page PDF (SHA-256 `875543CE3172CE330321D46951AC69479F0B1A6AA24DDC732FCFCAF818D1E982`); Organize > Rotate visibly rotated page 2 and showed the dirty marker. The Save As dialog opened, but desktop automation could not enter a filename; it was canceled. Native Save As/reopen remains unverified. Automated Qt coverage triggers the actual Save As QAction, independently reopens the output, verifies three pages and page 2 rotation, and confirms the original hash is unchanged. Dirty Discard and Cancel paths are covered; native interactive Save confirmation is not.
- `pytest-qt` installation remains unavailable due the earlier PyPI DNS failure. Qt UI tests run offscreen under existing pytest.
- Attempted pinned Rust `cargo test --locked -p pdfcraft-organize --offline` with references untouched. It was blocked by the uncached locked `egui` Git dependency; no Rust/Python differential parity is claimed.

### Preservation, security, and licensing

- Inherited `/Resources`, `/MediaBox`, `/CropBox`, and `/Rotate` behavior is covered. Output is reopened by pypdf and an independent PDFium renderer/parser. PDF operations resolve and enforce explicit approved read/write roots, bound files/pages/render dimensions, use atomic outputs, reject source overwrite, and do not execute PDF JavaScript or transfer documents to cloud services. Passwords are kept out of repr/log errors.
- Rewrites are refused for encrypted, signed, or structures the selected writer cannot safely preserve, including annotations/links, forms, attachments, bookmarks/outlines, labels, named destinations, actions, tagged structure, and threads. Signature tests use synthetic signature structures, not a cryptographically signed sample. Cyclic/malformed tree defenses largely rely on pypdf limits and were not independently differential-tested.
- No new dependency or bundled asset was added. Upstream/project notices and license policy remain in place. Qt/PDFium native binary distribution still needs a release-specific audit; LGPL Qt relinking/notices obligations remain.

### Migration, Git, and Day 4 readiness

- `migration/manifest.json` now records Day 3 source files/symbols, destinations, reviewed upstream test locations, Python test mapping, limitations, gate evidence, and the blocked Rust differential attempt. Operation contracts are marked as contracts only; registry handlers are not implemented.
- Local checkpoints remain Day 1 `ff6eee4` and Day 2 `8247ad4`. Day 3 is uncommitted; no remote push was made. Generated smoke PDF is removed after final checks.
- Day 3 checkpoint was committed locally after its conditional review smoke: `uv run pytest -q` (58 passed), Ruff check, Ruff format (41 files), and mypy (17 files) all pass. Interactive native Save As/reopen and Rust differential comparison remain evidence gaps. The user has authorized Day 4 following this checkpoint; Day 5 remains unauthorized.

## Day 4 — Sessions, history, and typed tool executor

**State:** Implementation complete; stopped at the Day 4 review boundary. Day 5 is not authorized.

### Source and implementation

- At the pinned PDFCraft/craft-libs revisions, reviewed engine open/DocId/session view/history/edit/save and automation tool schema/dispatch, plus UI command catalog/execute and canvas invalidation. Source analysis identified history snapshots, saved/undo/redo state, command argument validation and dispatch responsibilities. The upstream references remain read-only.
- Added `DocumentSessionManager` with UUID identities, active-session selection, list/close/close-all lifecycle, and adoption of existing desktop sessions. `ManagedPdfSession` now has a monotonic revision token, stale expected-revision checks under a lock, undo/redo, dirty tracking against a saved history cursor, branch invalidation, a 100-revision limit, and a 2 GiB revision-storage cap.
- Added concrete `ToolRegistry` metadata storage and a central `ToolExecutor` with strict Pydantic argument models, caller/tool/document authorization, one-use approvals bound to caller/tool/document/argument digest and expiry, sanitized bounded in-memory audit events, and generic error messages. Session page rotate/delete/reorder and undo/redo use typed commands; native UI page mutations and history commands now route through that executor. The existing Day 3 file-operation contracts remain schemas only and are not reported as dispatched commands.
- Pydantic was already present in the pinned lock through optional integrations and is now a direct runtime dependency. No new library version or native asset was introduced. Offline uv lock resolution was unavailable because registry metadata was missing from the local cache and DNS to PyPI failed; the lock's direct dependency entry was updated to reference the already locked Pydantic version. This lock refresh limitation remains explicit.

### Validation

- `.venv/Scripts/python.exe -m pytest -q` — **62 passed**.
- `.venv/Scripts/ruff.exe check .` — passed.
- `.venv/Scripts/ruff.exe format --check .` — passed; **45 files already formatted**.
- `.venv/Scripts/mypy.exe src` — passed; **20 source files, no issues**.
- `uv run` could not refresh/resolve after the direct dependency declaration because PyPI DNS was unavailable and the configured offline cache lacked resolver metadata. The above commands used the existing project Python 3.12 environment. `uv build` and full packaging were not rerun for Day 4.
- Rust/Python differential execution remains unavailable because the pinned UI Git dependency is not cached. No complete PDFCraft parity claim is made.

### Security and limitations

- Passwords, tool arguments, PDF text and paths are omitted from audit records; audit stores bounded local metadata only. Approval grants are exact-bound and single use. Each session's operation roots and rewrite limits remain in force. This milestone does not add MCP transport, agent providers, persistence for audit history, or executors for all Day 3 file contracts.
- Day 3 native Save As/reopen remains unverified due the Windows dialog automation limitation recorded above; automated Qt Save As/reopen coverage passes. Qt/PDFium runtime licensing audit remains a release task.

### Checkpoint

- Day 3 local checkpoint: `872299b` (`Complete Day 3 core PDF operations`). Day 4 changes are uncommitted for review. No remote push was made.

## Expanded native editor roadmap — implementation reopened

**State:** User has authorized completing the revised roadmap. P0 native functional recovery exit gate is met; P1 creation/page operations are in progress. Day 5 agent/BYOK and Day 6 MCP remain suspended.

### Source review

- Reviewed the pinned PDFCraft tree at `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6` and craft-libs pin `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844`; the newer checked-out craft-libs head was not used as evidence.
- Read-only source-analysis workstreams covered `create`/`fonts`/`export`/Office conversion; `edit`/`content`/`annot`; and `forms`/`sign`/`redact`/`crypt`/`optimize`/`organize`, including engine, automation and UI paths. Findings are consolidated in `docs/FEATURE_INVENTORY.md` and architecture documents.
- Source evidence confirms that upstream PDFCraft includes substantial creation, content editing, fonts, annotations, forms, visual and cryptographic signing, redaction, optimization and organization workflows. It does not establish Python parity. Rust tests were inspected but not run in this milestone.
- The Python app currently has viewing, search/export and core page operations with tested backend/UI paths. Native rotate plus Undo/Redo was observed. Native Save As/reopen remains unverified. Merge/split/extract/export UI paths are not all routed through the shared executor. Creation, content editing, annotations, forms, signatures and redaction are missing.

### Planning artifacts

- Added `docs/FEATURE_INVENTORY.md`, `docs/EDITING_ARCHITECTURE.md`, `docs/CREATION_ARCHITECTURE.md`, `docs/FUNCTIONAL_GAP_ANALYSIS.md`, and `docs/E2E_TEST_REPORT.md`.
- Revised `docs/PLAN.md` into a staged recovery → creation → editing → annotations → forms/signing → security/document processing → selected interoperability → release roadmap with relative effort estimates and review gates.
- Added 12 feature skills under `.agents/skills/`: pdf-creation, pdf-content-editing, pdf-text-editing, pdf-image-editing, pdf-font-engine, pdf-interactive-canvas, pdf-annotations, pdf-forms, pdf-document-conversion, desktop-e2e-testing, upstream-ui-parity, and functional-feature-audit. Existing repository agent roles remain the preferred bounded specialists.
- Updated `migration/manifest.json` with the pinned-source inventory and review evidence classifications.

### Validation and limits

- No application tests or Rust tests were run because this was a planning/source-analysis milestone and no implementation changed. Existing Day 4 test evidence remains as previously recorded; it was not rerun here.
- Skill files were checked for required frontmatter and section completeness. JSON syntax for the updated migration manifest was validated.
- The planning-only boundary was superseded by the user's follow-up instruction to complete the roadmap. Implementation is being resumed one phase at a time. No suspended Day 5/Day 6 work is included.

## P0 functional recovery — implementation update

**State:** Existing desktop file actions now use the shared typed executor. Native Save As and reopen passed for a real rotation workflow. P0 remains in progress until the other existing actions receive native end-to-end checks.

### Changes

- Added executor-backed desktop commands for merge, split, page extraction, text extraction/search/export, and page-image export. The executor enforces typed arguments and caller-approved read/write roots before backend file access. Mutating tools require approval for non-desktop callers; the trusted desktop path is available only after its UI dialogs complete.
- Rewired the corresponding native window actions through `execute_desktop_file_command`; page rotate/delete/reorder and undo/redo already used the shared session executor. Save As remains on the managed session's atomic safe-save API.
- Added `tests/test_file_commands.py`, including root-policy and non-desktop approval checks.
- Fixed a merge/extract callback bug found in native testing: executor results are `ToolResult` values. The callbacks now read `destination` from `ToolResult.content`; `test_merge_action_opens_executor_result` covers command dispatch, output reopen and page count.

### Native and independent evidence

- Launched the native app with `p0-saveas-source.pdf`, selected page 2, applied 90-degree rotation, saved as `p0saveasoutput.pdf`, and reopened it in a second native tab.
- Independently reopened the output with pypdf: 3 pages and page 2 `/Rotate=90`. Source hash remained `f67106d98d821fee42f3f32c5a8e1037b1eae412f6b217d1d068d296dd53b41b`; output hash `c6afa970a16d1d02f715af441d6005f3e288efa9ef895d5291318a63a250fc11`.
- Native Organize → Merge PDFs accepted `p0-left.pdf` and `p0-right.pdf`, saved `p0mergedfixed.pdf`, and reopened it in a second tab with three pages. Independent pypdf validation confirms page boxes and order match both inputs; fixture hashes and output hash are in `docs/E2E_TEST_REPORT.md`.
- Split, extraction, search, text/image export, delete and reorder still need individual native E2E checks before P0 exit.

### Validation

- `.venv/Scripts/ruff.exe check .` — passed.
- `.venv/Scripts/ruff.exe format --check .` — passed; 63 files already formatted.
- `.venv/Scripts/mypy.exe src` — passed; 20 source files, no issues.
- `.venv/Scripts/python.exe -m pytest -q` — **68 passed**.
- Pinned Rust differential tests and `uv` resolver refresh remain blocked by uncached dependencies/network DNS, as previously documented. No source parity claim is made.

### Next gate

- P0 exit gate met: native merge, split, extraction, search, text/image export, delete and reorder were exercised and independently checked. Begin P1 blank-document/page creation and page operations.
- Day 5 Deep Agents/BYOK and Day 6 MCP remain suspended.
### P0 native verification update (2026-11-30)

- Native View → Search Text found `BETA` on page 2 of the three-page `p0-actions.pdf` fixture.
- Native Organize → Export Text completed. Independently checked `p0-export.txt` contains `ALPHA`, `BETA`, `GAMMA` in page order; source SHA-256 remained `9D25D88A41138C088EB24942BD1320630657E4EAF3774A05921523887FC9E508`.
- Native Organize → Export Current Page Image completed as PNG at 150 DPI. Independently decoded `revision-000_page_0001.png` as a valid 625×1042 PNG.
- Native Organize → Split PDF completed with a blank range field. Independently checked `revision-000_part_001.pdf`, `_002.pdf`, and `_003.pdf` are one-page PDFs containing `ALPHA`, `BETA`, and `GAMMA` respectively.
- Native Organize → Extract Selected Pages completed for selected page 2 and opened `p0-extract.pdf` in a second tab; independently checked it is one page containing `BETA`.
- Native Organize → Reorder Pages completed for `3,2,1`; Save As `p0-reorder.pdf` independently contains `GAMMA`, `BETA`, `ALPHA` in that order. Source file still contains `ALPHA`, `BETA`, `GAMMA`.
- Native Organize → Delete Selected Pages confirmed deletion of selected page 2; the UI changed from 3 pages to 2. Save As `p0-delete.pdf` independently contains `GAMMA`, `ALPHA`; source file still contains all three original pages in original order.
- Repeated image export after explicitly navigating the native folder picker to `p0imageout`; `revision-002_page_0002.png` landed there and independently decoded as a 625×1042 PNG.
- Repeated split after explicitly navigating the native folder picker to `p0splitout`; `revision-002_part_001.pdf` and `_002.pdf` landed there as one-page outputs containing `GAMMA` and `ALPHA`, matching the current two-page working copy.
- P0 native file-action exit gate is now met for the currently exposed actions. Continue with P1 creation foundation as the next roadmap phase.

### P1 creation and page operations — implementation update (2026-11-30)

**State:** Complete. Backend and native UI wiring, native create/edit/history/save/reopen, independent output inspection, and automated quality gates passed.

- Added bounded `create_blank_pdf`, `insert_blank_page`, and `duplicate_pages` operations. Blank creation supports 3–14,400 point sides and 1–10,000 pages; insertion inherits the page at the insertion position (Letter if empty); page edits use managed revisions and preserve the source file.
- Added File > New Blank PDF with Letter, A4, Legal, custom dimensions, portrait/landscape, page count, safe destination selection and reopen. Added Organize > Insert Blank Page and Duplicate Selected Pages through typed, approval-enforced session executor commands.
- Source inspected: pinned PDFCraft `crates/create/src/lib.rs::blank`, `crates/automation/src/assemble.rs::doc_create` and `insert_blank`, and `crates/engine/src/edit/run.rs::{InsertBlankPage,DuplicatePages}`. Commit pins are recorded in `migration/manifest.json`.
- Automated evidence: `tests/test_operations.py`, `tests/test_sessions_executor.py`, `tests/test_ui.py`; full suite `77 passed`; Ruff check/format passed; mypy passed (20 source files). Tests independently inspect page counts, boxes, ordering, source hash, and executor-driven undo/redo.
- Native File > New Blank PDF created and opened `p1create.pdf` as one Letter portrait page. Organize > Insert Blank Page changed the page count from 1 to 2; Duplicate Selected Pages changed it from 2 to 3. Ctrl+Z returned to 2 pages and Ctrl+Y restored 3.
- Save As wrote `p1edited.pdf`; the native Open dialog reopened it in a second tab. The UI reported `Opened E:\\aiproj\\codex\\technopdf\\p1edited.pdf`, displayed `Page 1 / 3`, and showed three thumbnails with the rendered blank page.
- Independent pypdf inspection confirms `p1create.pdf` is one 612×792 pt page and `p1edited.pdf` is three 612×792 pt pages. PDFium reopened and rendered all three output pages. SHA-256: source `b37a58fb510237b6b60b1e610deecd3eb013ff71836b831faf66958f83affbe3`; saved output `1c1ff870b8f82fd492c3cc996d6e09856e92562044e8415b513aa975dd87a13`. The source hash remained unchanged.
- `uv run` could not resolve using the configured local cache/network; the project venv executables ran pytest, Ruff check/format, and mypy successfully as listed above.

### P2 text and image creation — implementation update (2026-11-30)

**State:** Complete. Backend, executor, and native menu paths implemented; native create, add-text, add-image, Save As, reopen, and render checks passed. The first Save As attempt retained its selected basename; a corrected second Save As and native reopen passed.

- Added bounded `create_text_pdf`, `create_image_pdf`, `add_text_to_page`, and `add_image_to_page` services. Supported text is CP1252/WinAnsi Base-14 Helvetica; unsupported scripts are refused. Image input is bounded PNG/JPEG; EXIF orientation is applied and transparency is composited onto white. Page coordinates use unrotated MediaBox space; rotated/cropped pages are refused for append operations.
- Added `doc_create_text`, `doc_create_images`, `text_add`, and `image_add` commands, plus File > Create PDF from Text/Images and Organize > Add Text/Image to Current Page.
- Source inspected at pinned PDFCraft `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6`: `crates/create/src/lib.rs`, `crates/create/src/text_font.rs`, `crates/create/README.md`, `crates/ui-egui/src/workflows/create_ui.rs`. These sources describe broader shaping/font behavior; Python does not claim full parity.
- `tests/test_creation.py`: 8 focused cases passed; full suite: 85 passed. Ruff check and format passed; mypy passed (21 source files).
- Native File > Create PDF from Text created and rendered `p2text.pdf`; native Organize > Add Text and Add Image rendered on the page. Native Save As wrote `p2added.pdf`; File > Open reopened it in a second tab and rendered the added text and image.
- Independent pypdf inspection confirms one page, both text strings and `/TPImage`; PDFium reopened and rendered it at 306×396 pixels. Source SHA-256 is unchanged at `3c8fddc79e5db7220c35073f61fd59221f5a3e8de1a69a5a38e0758a9d0e7363`; output SHA-256 `eb1cdc07909cf15e00e0dbf54af692738809ab28f5e1f87605938c1cbbeebfe4`.

### P3 content editing — implementation update (2026-11-30)

**State:** In progress. A narrow safe-edit slice is implemented and natively exercised. A read-only content inventory and coordinate-aware image click selection now pass real-PDF Qt tests; the Windows-native selection/transform interaction is still unverified after the latest code changes. Source-authored text editing and broad image editing remain outstanding. A HiDPI correction uses the rendered pixmap's device-independent dimensions for canvas hit testing and selection outlines.

- Added revision-bound `text_edit_added` and `image_transform_added` commands. Text edits are restricted to explicitly marked TechnoPDF-added Helvetica/WinAnsi streams. Image transforms are restricted to standalone `TPImage*` placements whose full stream is exactly `q cm Do Q`; pages with rotation/crop, ambiguous placements, out-of-bounds geometry, signed documents, and unsupported forms are refused by the existing rewrite protections.
- Added Organize > Edit Added Text and Move/Resize Added Image dialogs. These use the shared session executor, trigger revision/cache refresh, and support undo/redo. This is a modal workflow, not the planned coordinate-aware canvas.
- Source reviewed at pinned PDFCraft `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6`: `crates/edit/src/images.rs`, `crates/edit/src/text/`, `crates/automation/src/tools.rs`, `crates/ui-egui/src/canvas/`, and corresponding edit tests. Upstream has broader selection, transform, font and refusal behavior; no parity claim is made.
- Automated gates after the P3 implementation: full `pytest -q` **88 passed**; Ruff check/format passed; mypy passed (21 source files). `tests/test_creation.py` now covers safe added-text replacement, image move/resize, bounds refusal, and session undo/redo.
- Native E2E opened `p2added.pdf`, added and edited “P3 editable text” to “P3 revised text”, moved/resized `/TPImage` to `[96, 0, 0, 64, 150, 100]`, observed Ctrl+Z restore the original image and Ctrl+Y restore the transform, saved as `p3edited.pdf`, then reopened it in a second tab.
- Independent pypdf inspection of `p3edited.pdf` confirms one page, retained earlier text, “P3 revised text”, and the updated image matrix. Original `p2added.pdf` SHA-256 remained `eb1cdc07909cf15e00e0dbf54af692738809ab28f5e1f87605938c1cbbeebfe4`; output SHA-256 `a7b10f4a91fd873dd2d771c15af4b5843e81d57eff6959d4067bd8de988ff69f`.
- P3 remaining work: native Windows E2E for image click selection, drag-move, resize and deletion; source-authored text block replacement/style; image rotation/replacement and broader transforms; broader clipping/shared-resource/font support; hostile structure refusal fixtures; E2E across the supported matrix.
- P3 image-delete slice (2026-11-30): added `image_delete_selected` from the canvas selection handle through the typed session executor. It removes only a unique image draw in an isolated `q cm Do Q` stream on an unrotated, uncropped page, refuses stale/ambiguous/shared/rotated/skewed/flipped cases, keeps page resources and unrelated content intact, and is undoable. `tests/test_creation.py::test_selected_image_delete_is_revision_bound_undoable_and_source_preserving` verifies text retention, image removal, stale-handle refusal, undo/redo, and unchanged source bytes. `tests/test_ui.py::test_selected_supported_image_delete_runs_through_native_action` verifies selection, confirmation, UI action and resulting session update in offscreen Qt. Full suite: 93 passed; Ruff check/format, mypy, manifest JSON, and `git diff --check` passed. Native Windows deletion workflow is not yet exercised.
- P3 canvas gesture slice (2026-11-30): the image outline now shows a lower-right resize handle. Dragging the image body moves it; dragging that handle resizes it; release sends the existing `image_transform_selected` executor command and clears selection after commit. Real-PDF offscreen Qt coverage moves and resizes an image, independently checking new inventory bounds. This does not cover native Windows input, all physical mouse paths, or rotated/cropped/shared/complex content.
- P3 gesture verification: full suite **94 passed**; Ruff check/format, mypy (21 source files), manifest JSON and `git diff --check` passed. These results include offscreen Qt gesture signals and UI-to-session execution; native Windows mouse gesture E2E is still unverified.
- P3 source-text slice (2026-11-30): added canvas selection and `text_replace_source_line` for one source-authored Courier WinAnsi line in an isolated content stream. Equal character count preserves Courier's fixed advance. It refuses clipping modes, non-Courier/ToUnicode fonts, malformed operands, shared streams, stale handles, rotated/cropped pages and unsupported text; it does not mask old glyphs. Real-PDF tests verify extraction, PDFium rendering, unchanged source, undo/redo, UI-to-executor dispatch, and unequal-length/clipping refusals. Full suite **96 passed**; Ruff check/format, mypy (21 source files), JSON manifest parse and `git diff --check` passed. Native Windows selection/edit/save/reopen remains unverified.
- Latest verification after the HiDPI canvas correction (2026-11-30): `.venv\\Scripts\\python.exe -m pytest -q` **88 passed**; `.venv\\Scripts\\ruff.exe check .` passed; `.venv\\Scripts\\ruff.exe format --check .` passed (**65 files**); `.venv\\Scripts\\mypy.exe src` passed (**21 source files**); `git diff --check` passed with only expected Windows line-ending notices. These gates do not close P3's missing feature and native selection evidence.
- Added a bounded, read-only page content inventory at `inspect_page_content`: text runs and image-XObject draws carry stable handles derived from the exact input bytes, approximate text bounds, CTM-derived image bounds, crop box and page rotation. Items explicitly report `editable=False`; arbitrary replacement is not implied. A native Organize action presents the inventory. Focused service and Qt coverage passes; the Qt test verifies the session revision is unchanged.
- Latest full gates after inventory work (2026-11-30): `.venv\\Scripts\\python.exe -m pytest -q` **90 passed**; Ruff check and format passed (**65 files**); mypy passed (**21 source files**). Native Windows menu/dialog E2E for the new inventory action and the post-fix click-selection overlay remains unverified.
- Added `image_transform_selected`, a revision-bound executor command keyed by an inventory handle. It edits only a uniquely resolved image draw whose stream is exactly `q cm Do Q`, with positive axis-aligned scale, zero page rotation and crop bounds matching the media box. Combined, malformed, or ambiguous draws, stale handles, rotation/skew/flips, and streams shared across pages refuse before publishing. The Qt canvas click maps normalized coordinates to PDF user space and paints the selected image outline.
- Added automated real-PDF tests for click selection, executor-driven image move/resize, refreshed geometry, stale-handle refusal, and source preservation. Latest full gates (2026-11-30): `.venv\\Scripts\\python.exe -m pytest -q` **91 passed**; Ruff check and format passed (**65 files**); mypy passed (**21 source files**); manifest JSON valid. These are automated/offscreen UI checks; native Windows click/drag/resize E2E and broader image cases remain unverified.
- P3 remaining work: native Windows E2E for image click selection, drag-move, resize and deletion; source-authored text block replacement/style; image rotation/replacement and broader transforms; clipping/shared-resource/font support; hostile structure refusal fixtures; E2E across the supported matrix.

- P3 image-rotation slice (2026-11-30): added `image_rotate_selected` through the typed session executor and an Organize menu dialog. It applies source-guided clockwise rotation about the image center only to a unique, isolated orthogonal image draw; flips, skew, shared/combined streams, stale handles, unsupported page geometry and page-bound overflow refuse before publish. `tests/test_creation.py::test_selected_image_rotation_is_revision_bound_undoable_and_source_preserving` verifies matrix/bounds, extracted text, PDFium rendering, undo/redo, source preservation and edge refusal. `tests/test_ui.py::test_selected_image_rotation_dialog_routes_through_session_executor` verifies click selection, cancel/no-change, and successful dialog-to-executor dispatch on a real PDF. Full suite **98 passed**; Ruff check/format, mypy (21 files) and diff check passed. Native Windows rotation remains unverified because the common Open dialog would not accept the fixture path through this automation session.

- P3 selected-image replacement slice (2026-11-30): ported the bounded behavior represented by pinned PDFCraft `crates/edit/src/images.rs::ImageChange::Replace/change_image`. `image_replace_selected` replaces a unique draw in an isolated `q cm Do Q` stream using the current placement matrix and a new page XObject resource, leaving other references to the original resource unchanged. It accepts bounded PNG/JPEG decoded under the existing pixel guard, flattens alpha to white, refuses Form XObjects and ambiguous/combined draws, and runs through the session executor with undo/redo. Organize > Replace Selected Image uses click selection and a local image file picker. Real-PDF tests verify retained text, unchanged placement matrix/bounds and source bytes, preservation of the original resource, PDFium-rendered replacement pixels, undo/redo, invalid-image rollback and UI dispatch (JPEG service, PNG Qt action). Full suite **100 passed**; Ruff check/format, mypy (21 files), JSON manifest and diff check passed. Native Windows replacement and save/reopen remain unverified; this run's Windows common dialog again rejected automated filename input.
- P3 measured-width source text slice (2026-11-30): generalized `replace_source_text_line` from Courier-only to accept simple `/Type1` or `/TrueType` WinAnsi fonts only when explicit `/FirstChar` and `/Widths` cover each code and the original/replacement advances match. Courier variants without embedded widths remain supported as fixed-width fonts. Equal character and space counts preserve character/word spacing; unequal advance, missing widths, unsupported encodings, clipping/shared/combined streams, stale handles and rotated/cropped pages refuse before publish. The canvas selection action now selects text runs generically; the service remains the fail-closed support boundary. Real-PDF service and offscreen Qt tests verify extraction, rendering, UI-to-executor dispatch, source preservation, unequal-advance/space-count/missing-width refusals. Full suite **102 passed**; Ruff check/format, mypy (21 files) and diff check passed. Native Windows text edit/save/reopen remains unverified.

- Native shell implementation slice (2026-12-03): added a document header row with Home, synchronized/movable PDF tabs and Open; placed Menu, workspace navigation and command search on the second row; wired Home to existing open/create workflows; narrowed the left tool palette; added a collapsible Properties inspector with page/zoom/object bounds, a right Pages rail for thumbnails, and lower-edge page/zoom controls. Page thumbnails are hidden by default so the canvas uses more width. Only Single page is available; continuous and two-up modes remain unimplemented.
- Validation: full suite **122 passed**; Ruff check/format and mypy passed; `git diff --check` passed with existing Windows line-ending notices. Native Windows CUA inspection opened `p3-textmove-mvp.pdf`, confirmed Home, Properties and Pages interactions, and reviewed the live screenshot against the supplied reference. A later read unexpectedly showed an unsaved Insert Blank Page dialog; no save was performed and UI interaction stopped. The screenshot is not archived in the repository. Continuous/two-up layouts and icon treatment still differ; visual parity is not claimed.

- Platform extension planning (2026-12-03): inspected pinned PDFCraft WASM web sources, current Python `DocumentSessionManager`, Pydantic command models and `ToolExecutor`. Drafted architecture, phase gates, API, shared design, parity and security documents. PDFCraft's web app is a static WASM build that reuses its Rust UI; Angular/PDF.js/FastAPI is a separate proposed port. Current `AGENTS.md` forbids browser frontend/FastAPI, so the proposal does not authorize implementation or change MVP. No web dependencies or runtime code were added.


### Product delivery: desktop reading and event recovery — 2026-12-03

- Product owner approved Angular/CDK/PDF.js and the optional FastAPI adapter; AGENTS.md and PLAN.md now reflect that approval. Native desktop stays independent. AI/BYOK/MCP remain suspended.
- Implemented continuous, two-page and two-page continuous reading, cover grouping, spread stepping, fit/zoom/direct navigation and F11 fullscreen. Pages render lazily near the viewport; eight page images retained, stale queued work discarded; PDFium still uses the serialized render pool. Single-page editing retains its existing paths; multipage object clicks select the owning page.
- Fixed confirmed spinner signal reentrancy, exclusive text/image selection, and queued edit page/revision capture. The earlier unexpected Insert Blank Page/Text Position sequence remains unproven; the controlled reading run did not reproduce it.
- Replaced placeholder tools with licensed Lucide SVGs. Assets are byte-identical to pinned PDFCraft, with license and SHA-256 provenance in ui/assets/icons. Wheel verified to contain 17 SVGs plus license/provenance.
- Added selected app-added text size/delete controls in the Properties inspector and Organize menu, routed through strict typed executor commands. Canonical tagged Helvetica blocks only; unsupported structures and overflow refuse. UI test changes size, deletes, undoes, saves and independently reopens, preserving source bytes.
- Baseline: 122 tests passed before changes. Current gates: 132 tests passed; Ruff check/format and mypy (22 files) passed. Initial uv build failed at inaccessible default cache; workspace-cache `uv build --offline --no-build-isolation` succeeded. This produces a Python wheel/sdist, not a portable Windows executable.
- Native Windows: disposable six-page reading fixture opened, two-page mode visibly rendered pages 1–2, continuous mode scrolled page 2 into view. Actual screenshots displayed through CUA; not archived. Reference image restored from the pinned source to docs/design-references/pdfcraft-twoup.png. No full visual parity claim. Native font-size/delete/save workflow still needs its own Windows interaction verification.
- Launch: `.venv\Scripts\python.exe -m technopdf`. Web API, Angular, professional tools, executable/clean-machine verification and remote deployment remain pending implementation/verification. No public deployment or push performed.

### Product delivery: local API adapter — 2026-12-04

- Added optional `technopdf.api.create_app` and `generate_local_api_token`; the native desktop neither imports nor starts the API. Added `fastapi` and `uvicorn` under the optional `web` extra; `httpx` is a development dependency for API tests.
- Implemented local PDF streaming/open, blank creation via the existing typed `doc_create_text` executor command, owned session listing/inspection, revision state, read-only page inventory, filtered tool schemas, typed executor commands, confirmed undo/redo, current-revision download and close. Binary image add/replace remain hidden until a bounded upload contract is added.
- Enforced a generated per-run bearer token, direct loopback peer address, loopback Host/Origin, 256 MiB streaming upload limit, 10,000-page limit, eight-session cap, opaque IDs, per-request ownership, expected revisions, sanitized error envelopes and one-use executor approvals. Client paths and PDF data are not returned in errors. This is local-only; multi-worker, proxy, remote and self-hosted deployment are unsupported.
- `tests/test_api.py`: **8 passed**, including auth, peer/host/origin rejection, upload bounds, cleanup, session cap, ownership, approval, stale revisions, source preservation, blank creation, download, close, OpenAPI security schema and filtered command schemas.
- Full gates after the API slice: `.venv\Scripts\python.exe -m pytest -q` **141 passed**; `.venv\Scripts\ruff.exe check .` passed; `.venv\Scripts\ruff.exe format --check .` passed (**78 files**); `.venv\Scripts\mypy.exe src` passed (**24 files**); `uv build --offline --no-build-isolation --cache-dir .uv-cache` produced the sdist and wheel.
- API tests were run with sandbox escalation because asyncio startup's Windows socket-pair fallback hangs under the restricted sandbox; the same complete suite passed when local sockets were available. A full offline lock resolve was not possible because the cache lacks existing optional/core packages; no tracked lockfile is used by this repository.
- Installed package metadata reports FastAPI and `annotated-doc` as MIT, Uvicorn and Starlette as BSD-3-Clause, and HTTPX as BSD-3-Clause. This is a preliminary check; the complete dependency/SBOM audit remains a P8 release gate.
- Native Windows editing retest was not possible: the app had a Windows window handle, but CUA did not enumerate it. No native interaction or save occurred. The P3 native editing gate and MVP remain open; see `docs/E2E_TEST_REPORT.md`.
- W1 local adapter slice is complete. At the time of this entry the Angular shell/viewer/editor and professional tools remained pending. No public deployment or push performed.

### Product delivery: Angular shell — 2026-12-04

- Added a standalone Angular 22 and Angular CDK client under `web/`. The document-first shell has movable session tabs, workspace navigation, command search, Open/Refresh/Export, Properties and Pages panels, an in-memory API token field, and light/dark themes. Shared layout/color tokens are generated from `design/tokens.json` for both Angular and Qt. The 17 copied Lucide SVGs include license and hash provenance.
- Added `technopdf-local-api`, an opt-in launcher for the API. It binds to `127.0.0.1`, serves one worker, suppresses request access logs, and prints a generated per-run token only to the local console. The native desktop does not start it.
- Browser E2E on 2026-12-04 connected the shell to the actual local API, created a blank one-page PDF after explicit UI confirmation, verified the document tab and Properties values, and closed the session after confirmation. No document remains open in the API.
- Browser screenshot review found invalid icon filenames, which were corrected to the verified copied asset set. The subsequent screenshot rendered all displayed icons. The page clearly indicates PDF.js rendering is a future phase. Screenshot was viewed but not archived; dimensions were not matched and pixel parity is not claimed.
- `.\web\npm run build` passed. Python Ruff check and format passed (82 files); mypy passed (26 source files). The first sandboxed full pytest attempt hung in Windows asyncio socket-pair initialization before tests reported; stopped and rerun with loopback access enabled (see result below).
- W2 shell acceptance is complete for the documented scope. W3 PDF.js rendering/layout implementation slice is recorded below; rotated/CropBox and DPR-specific evidence remains incomplete. Browser edit operations, broader responsive/accessibility coverage, security/dependency audit, native P3 editing E2E, professional tools, portable executable and clean-machine checks remain open. No public deployment or push performed.

### Product delivery: PDF.js reader slice — 2026-12-04

- Added PDF.js 6.x as a lazy-loaded reader with worker, CMaps, standard fonts, WASM and ICC assets. Rendering uses page viewports, bounded HiDPI canvases, at most two simultaneous renders, visibility-driven page work and an eight-canvas retention cap. XFA is disabled; preview is limited to 1,000 pages and original download remains available.
- Added single, continuous, two-up and two-up continuous layouts, page navigation, zoom and fit width. Added cancellation and document lifecycle handling. Responsive shell changes remove narrow-screen page overflow and hide Properties by default on mobile widths.
- Actual browser/local-API E2E used a six-page PDF: rendered page 1; scrolling continuous mode updated selection to page 3; two-up continuous displayed pages; two-up navigation reached page 5; zoom and fit controls worked; document close returned to the empty workspace. The rotated/CropBox fixture was generated but the browser file-picker bridge did not accept direct file assignment; specific rotation/CropBox and DPR visual evidence remains outstanding.
- `npm run build`: passed (initial bundle 399.87 kB; lazy PDF.js chunk 446.90 kB). `npm audit --omit=dev`: 0 vulnerabilities. Python Ruff check passed; Ruff format check passed (82 files); mypy passed (26 source files). Full Python pytest was not rerun for this frontend-only slice; the preceding API milestone suite was 141 passed. No visual parity, release readiness, or complete W3 gate is claimed.
- Remaining web roadmap: W3 geometry/DPR/screenshot and automated browser evidence; W4 creation/organization; W5 browser editing; W6 persistence/history E2E; W7 security, dependency/license and clean-environment checks. Native P3 editing evidence, professional desktop tools and Windows executable/clean-machine gates remain open. No remote deployment or push performed.

### Product delivery: web PDF action slice and breadth benchmark — 2026-12-04

- The user identified `E:\tools\pdfcrafy\pdfcraft` as the web feature benchmark. Read-only inspection at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793` found 132 current configured tool slugs, 120 processor modules and 122 tool component directories; its README says 90+ tools. These inventory counts do not establish end-to-end quality for each feature. The repo is AGPL-3.0 and no code/assets were copied; the reference remains read-only. Its browser-only WASM/pdf-lib architecture differs from TechnoPDF's shared Python engine design.
- Wired page insert, duplicate, reorder one position, rotate 90°, delete, added text, undo/redo and download into the web shell. Mutations use the revision-checked local API backed by the existing typed executor and refresh the viewer from session output. Confirmation is requested before mutations/history. Text placement uses explicit PDF point coordinates.
- `web/npm run build` passed: 405.40 kB initial bundle and 446.90 kB lazy PDF.js bundle. The first build caught and then cleared an incomplete TypeScript command union. No browser E2E or independent output validation was run for these new actions yet.
- Remaining benchmark gaps: web merge/split/extract/text search/export and PDF/image conversions; browser object selection and image/text transforms; annotation/forms/signature/redaction/encryption/OCR/accessibility/optimization/conversion workflows. Backend support varies by feature and each needs a separate evidence/security gate. The tool catalogue is not represented as implemented functionality. W3 geometry/DPR evidence, W4/W5 browser E2E, W6 persistence evidence, W7 dependency/security checks, native P3 verification, and Windows packaging remain open.

- Added confirmed web merge and page extraction. Merge requires 2–8 owned sessions with matching revisions, server-generated destinations and an aggregate 10,000-page bound; extraction requires the current source revision and creates a separate output session. Both dispatch existing typed file commands; originals remain untouched. UI controls use ordered open tabs for merge and accept unique page numbers/ranges for extract.
- `pytest tests/test_api.py -q`: **10 passed**, including merged/extracted document reopen/download and byte-for-byte source preservation. `npm run build`: passed (407.90 kB initial, 446.90 kB PDF.js lazy bundle). Browser gesture E2E for these functions has not yet been run.
- Final regression after these additions: `.venv\Scripts\python.exe -m pytest -q` **143 passed**; Ruff check passed; Ruff format check passed (**82 files**); mypy passed (**26 source files**); Angular production build passed (**407.90 kB initial bundle; 446.90 kB lazy PDF.js bundle**); `migration/manifest.json` parses and `git diff --check` reports only existing Windows line-ending notices. Temporary API sessions were cleared when the server restarted to load the new routes; the fresh run token is supplied to the user separately and is not recorded here.
- Web icon audit found two workspace references without shipped files: `home.svg` and `layers.svg`. Mapped Home to existing `book-open.svg` and Organize to existing `rows-3.svg`. Checked all 12 unique literal and workspace-driven SVG references; all now resolve within `web/public/assets/icons/`. `npm run build` passed after the correction. Browser screenshot confirmation was unavailable because the external Chrome window was minimized.


### Product delivery: web reference audit and expanded commands — 2026-12-04

- Rechecked the running Angular app against its local API. In a real browser session, blank-page insertion and page duplication both completed and updated the rendered session from one to three pages. This confirms those two controls are reachable; it is not evidence for the rest of the catalogue.
- Added `docs/WEB_FEATURE_PARITY.md`, an entry-by-entry audit of all 132 configured reference slugs. The page distinguishes partial web actions, Python-only backends, and missing web workflows. It does not claim complete parity.
- Added local API and UI workflows for splitting a session PDF into up to seven selected page ranges and searching extracted text in an owned document. Split outputs open as separate tabs and the source remains intact. Both routes enforce loopback authentication and expected revisions; splitting also requires explicit approval and respects the API session cap.
- Fixed reconnect behavior: if the API process restarts or the token expires, the browser now clears stale document sessions and displays the API URL/token controls again. Tokens remain in memory only.
- Focused API suite: **12 passed** (run with loopback access because the restricted Windows sandbox stalls in asyncio socket-pair initialization). Angular production build passed (410.00 kB initial, 446.90 kB lazy PDF.js chunk); Ruff check passed for the changed Python files. Full Python gates and live browser checks for split/search remain to be run.
- Remaining reference catalogue entries are not implemented in the web edition. The browser currently covers a narrow set of page operations, merge/split/extract, text search/add, history, download and PDF.js reading. Annotation, forms, signing, redaction, encryption, OCR, optimization and broad conversion still require separate supported implementations and evidence.


- Extended the web API with approved text-file and PNG ZIP exports from selected pages; output validation checks exported text, PNG signatures, source preservation, page bounds and approval. Exports are limited to 100 pages and 256 MiB.
- Final project validation after these changes: `.venv\Scripts\python.exe -m pytest -q` **146 passed**; Ruff check passed; Ruff format check passed (**83 files**); mypy passed (**26 files**); Angular production build passed (412.71 kB initial, 446.90 kB lazy PDF.js chunk); manifest JSON parses; diff check reports only repository line-ending notices. Focused browser E2E confirms API reconnect, blank creation, page duplication, page count update and clean close. New split/search/export commands have API artifact tests; browser UI prompt-driven E2E for these commands remains open.


### Product delivery: web PDF opening, images, shapes and objects — 2026-12-04

- Disabled Open PDF until the loopback API is connected and gave the menu/search actions the same guarded picker path. Browser upload/open was verified in an existing browser run.
- Added PNG/JPEG page-image uploads to a dedicated raw-body route. The route checks MIME type, byte count (64 MiB), page/session ownership, current revision and explicit approval, then dispatches the existing `image_add` session command. The UI collects bounded PDF-point placement; the Objects panel lists current-page content and exposes move/resize/delete for image objects through existing safe handlers, which refuse unsupported structures.
- Added rectangle, ellipse and diagonal-line vector shapes through a new typed `shape_add` executor command. Shape content carries TechnoPDF metadata and appears in page object inventory; unsupported editing is shown as such. The UI now exposes the Objects panel and basic shape controls.
- API tests verify image upload approval/revision, source preservation, parsed image content, shape inventory bounds and PDFium-rendered fill color. Browser E2E verified image upload/placement and object inventory; full suite: **148 passed** with loopback access; Ruff check/format and mypy passed; Angular production build passed (429.10 kB initial, 446.90 kB lazy PDF.js chunk) with a Sass budget warning.
- The user requested all reference features. The 132-entry catalogue audit remains the scope tracker; this slice addresses reported open/image/shape/object failures and does not claim all catalogue features are implemented.

- Browser evidence on 2026-12-04: connected Chrome to the loopback API; created a one-page PDF; added a PNG; moved it from x=72 to x=90 and observed the updated object bounds; added an ellipse and observed both image and shape in the Objects panel. Opening an existing PDF was also verified in the prior browser run. The external Chrome window remains open on the test document.
- Angular production build passed (429.14 kB initial bundle; PDF.js lazy chunk 446.90 kB); Sass reports its configured 12 kB style budget exceeded by 1.24 kB. Ruff check passed; Ruff format check passed (83 files); mypy passed (26 files). Sandbox pytest stalled during socket setup; rerun with loopback access passed: **148 tests**.
- Web API is running on `127.0.0.1:8767` for this test session. The ephemeral token is not stored in project files. This does not enable remote deployment. Hyperlink annotations and shape transform/delete remain unsupported; the 132-reference feature catalogue is still incomplete.

### Product delivery: reference-style web toolbox — 2026-12-04

- Inspected the user-run `http://localhost:3000/en/studio/` web app: it uses a searchable toolbox, category filters, featured/favorites/recent lists, document tabs, a PDF.js canvas, history and export controls. TechnoPDF now has the matching toolbox shell and category controls, with **20 real action cards** mapped to supported API workflows. Unsupported categories show an explicit empty-state message instead of pretend actions.
- Home/Organize/Edit/Convert/Secure navigation now opens the corresponding Properties/Pages/Objects/Convert/Secure panels. The Convert panel exposes existing extract, split, merge, find, text export, PNG export and download workflows. Native browser prompt/confirm calls were replaced with visible in-app input and confirmation dialogs, fixing the inert menu actions in controlled browser contexts. Connection form explains where the per-run API token is generated and why it exists.
- Live browser checks passed: menu “Create blank PDF” → Continue created a new document; Convert → Extract pages opened a visible input dialog; toolbox favorite filter listed the selected action; image insertion/transform and ellipse object inventory still work from prior end-to-end checks. Angular build passes; Sass app component stylesheet budget warning is 13.49 kB vs. 12 kB. The reference lists 132 tools; broader tool behavior remains to be implemented and tested individually.

### Product delivery: web link annotation — 2026-12-04

- Compared the running PDFCraft studio shell and inspected its supplied tool dispatcher/options source read-only. No AGPL code or assets were copied. Added TechnoPDF's own link placement workflow through the shared executor: user-defined URL and rectangle, confirmation, revision check, standard PDF link annotation, and object inventory display.
- The adapter permits only HTTP, HTTPS, and mailto URI links. It preserves these supported link annotations in later TechnoPDF rewrites and refuses executable, named-destination, form and other annotation actions. This is a bounded external-link feature, not the full reference edit tool or drag-to-link workflow.
- Validation: focused API suite **16 passed**, including creation, bounds inventory, JavaScript-scheme refusal, and link retention after a later text edit. Changed Python files pass Ruff check and format check; mypy passes on the four changed source modules. `web/npm run build` passed (446.57 kB initial total; 446.90 kB lazy PDF.js chunk), with the existing SCSS budget warning (13.49 kB vs 12 kB). Browser UI E2E for the newly added link action remains to be run. This milestone advances the user's 132-tool parity goal; it does not complete it.

### Product delivery: web link display and shape editing — 2026-12-04

- PDF.js now reads safe URI annotations into visible, focusable overlays with `_blank` and `noopener noreferrer`; the browser confirmed the added link's href and target without navigating externally. `javascript:`, named destinations, and unsupported annotation actions are not exposed as links.
- Added executor-backed move/resize/delete for app-added rectangle, ellipse, and line content. Object handles identify only tagged TechnoPDF shape streams, moves preserve saved stroke/fill/width, operations check session revision, and updates stay transactional. Legacy tagged shapes with incomplete style metadata remain deletable, while transform is hidden for those objects.
- Live browser E2E: created a blank PDF, added a rectangle, moved/resized it and verified bounds updated from `72,72—252,172` to `96,96—216,176`, deleted it and verified the inspector became empty; then added a link and verified its external overlay. The PDF remains open in the TechnoPDF browser tab for further testing.
- Full `pytest -q`: **150 passed** with loopback socket access. Full Ruff check/format and mypy (26 source files) passed. Angular build passed (451.18 kB initial total; PDF.js lazy chunk 446.90 kB). Existing Sass budget warning remains: 13.49 kB stylesheet vs 12 kB threshold. The reference's 132 tool catalogue is still not implemented in full.

### Product delivery: web page numbers — 2026-12-04

Compared the reference `page-numbers` catalogue workflow at commit `a99a52d60f5a9c30ba0f5c0d8d8fc1b69ecb6793`; no code or assets were copied. Added `page_numbers_add` as a single approved session mutation that writes sequential tagged Helvetica text overlays centered at the bottom of every page, with start number/prefix/suffix controls in the web toolbox and edit toolbar. It refuses unsupported rotated page coordinates and validates page bounds before publishing. PDF output is produced by the shared Python engine/executor; Angular contains workflow controls only.

Validation: service and focused API integration tests pass. The API test checks rejection without approval, one revision after mutation, downloaded/reopened output, and extracted labels across three pages. Browser E2E added `Page 4 demo`; the object inspector showed that text and its bounds. Full pytest: **153 passed**; Ruff check/format and mypy (26 source files) passed. Angular production build passed at 452.30 kB initial bundle and 446.90 kB lazy PDF.js chunk. Existing Sass budget warning remains 13.49 kB versus 12 kB. Page number support is partial and does not change the native P4 status or complete the 132-tool reference catalogue.

### Product delivery: web Images-to-PDF — 2026-12-04

- Added a multipart image-to-PDF route over the shared `doc_create_images` executor. It validates approved PNG/JPEG/WebP/BMP/TIFF uploads, enforces per-file/batch/count and decoded-pixel limits, stages inputs in managed temporary storage and removes them after opening the output.
- Added a searchable toolbox workflow for multiple images, A3/A4/A5/Letter/Legal or fit page size, automatic/portrait/landscape orientation, margin, DPI and scale-to-fit. The created PDF opens as a new session. PDFCraft source was inspected read-only; no AGPL code/assets copied.
- Browser E2E selected two PNGs and later one each of WebP/BMP/TIFF; the studio created and rendered a two-page and a three-page output. Full pytest: **160 passed**; Ruff check/format, mypy (26 files), and Angular production build pass. `uv lock --check` confirms 109 resolved packages including optional web dependencies. Existing Angular Sass budget warning remains (13.49 kB vs 12 kB).
- Support is partial: SVG/HEIC, batch PDF mode, drag reorder, and advanced quality/layout options remain unavailable. The 132-entry reference catalogue remains incomplete.

### Product delivery: web Reverse Pages — 2026-12-04

- Compared the reference `reverse-pages` catalogue entry, Studio processor dispatch and processor implementation at the pinned web commit. Added a dedicated toolbox action, command search entry and editing-toolbar button. It uses the existing approved, revision-checked `page_move` executor command to reverse the open PDF, then keeps the viewer aligned with the same original page content.
- API integration test verifies missing-approval refusal, one revision, exact `Third page`, `Second page`, `First page` output after download/reopen, and byte-for-byte original preservation. Browser E2E opened a three-page text PDF, confirmed Reverse pages, and observed page 3 of 3 after the reorder. Full pytest: **162 passed**; Ruff, format and mypy passed. Angular production build passed (460.97 kB initial, PDF.js lazy chunk 446.90 kB); Sass warning remains 13.49 kB against 12 kB. `uv lock --check` and manifest JSON validation passed.
- Partial support: one already-open document; no batch processing or separate output filename. This does not complete the 132-tool catalogue.

### Product delivery: web selected-page rotation — 2026-12-04

- Compared the reference `rotate-pdf` processor and `rotate-custom` settings. Added a dedicated toolbox and editor-toolbar workflow for a one-based page list/range plus ±90°, ±180° or ±270°. Uses the existing approved, revision-checked `page_rotate` command.
- API test verifies unapproved requests are refused, exactly one revision on success, only selected pages rotate, content text stays unchanged and the input PDF remains byte-identical. Live browser E2E rotated pages 1 and 3 of a three-page file by −90°, then showed success and no PDF.js viewer error. Full pytest: **162 passed**; Ruff, format, mypy, `uv lock --check` and manifest JSON validation passed; Angular production build passed (460.97 kB initial, 446.90 kB PDF.js lazy chunk) with the existing Sass budget warning (13.49 kB vs 12 kB).
- The feature is partial: arbitrary angles (which the reference implements by embedding pages), reset-to-zero, per-page angle maps and batch-file input remain unsupported.

### Product delivery: web PDF-to-image formats — 2026-12-04

- Added PDFium/Pillow page exports to PNG, JPEG, WebP, BMP, and TIFF. Export options now include selected one-based pages, 36–600 DPI, and 1–100 quality for JPEG/WebP. Each format has a dedicated searchable Toolbox action; output remains bounded ZIP of one image per selected page.
- Engine and API tests open outputs from all five formats and verify ZIP payload decoders. Browser E2E selected PDF to WebP, exported two pages at 150 DPI/quality 92, downloaded `technopdf-pages-webp.zip`, and independently decoded both entries (1275×1651 WebP). Full pytest: **165 passed**; Ruff, format, mypy (26 files), `uv lock --check` and manifest JSON validation pass. Angular production build passes with Sass warning 13.49 kB vs 12 kB.
- Partial support: TIFF is one file per page, not multi-page TIFF; no grayscale/mono or TIFF compression controls, montage layouts, or broader PDF-to-image options. The 132-entry reference catalogue remains incomplete.

### Product delivery: web Divide Pages — 2026-12-04

- Compared PDFCraft's `divide-pages` catalogue item, processor and Studio dispatch. Added vertical/horizontal halves and 2×2/3×3 grids through revision-checked `page_divide`, with explicit approval and vector-preserving page copies. Rotated pages and pages with different CropBox/MediaBox are refused; expanded output is page-capped.
- Operation tests: 4 passed across all layouts, page counts, searchable content, section boxes and source preservation. Focused API test: 1 passed, verifying approval gate, one revision and downloaded/reopened 2×2 output. Angular production build passes (463.88 kB initial; PDF.js 446.90 kB lazy) with the existing Sass warning (13.49 kB vs 12 kB). Browser E2E selected grid-2x2 on a blank PDF and observed Page 1 of 4. A user-provided demo containing an AcroForm was safely refused, and the API now surfaces the refusal reason. At the W12 checkpoint, full pytest had 171 passing tests; Ruff check/format, mypy and `uv lock --check` passed.
- Partial support: single open document in place; no rotated/cropped coordinate remapping, batch inputs, or separate output-file workflow. The reference's 132 configured entries remain much broader than TechnoPDF's 34 toolbox actions.


### W13 — Crop PDF margins — 2026-12-04

Added the approved page_crop session operation and web workflow. It contracts CropBox by validated top/bottom/left/right point margins on the current page or all pages; MediaBox and content streams stay intact. Rotated-page crops and margins leaving no visible area are refused. This is partial reference parity: the PDFCraft visual cropper, per-page crop rectangles, presets and destructive mode are not implemented. Browser E2E created a blank PDF and applied the 20-point all-side crop. Full pytest: **174 passed**; Ruff check and format, mypy (26 files) and Angular production build passed. Angular's existing Sass budget warning remains (13.49 kB vs 12 kB).


### W14 — View PDF metadata — 2026-12-04

Added a read-only metadata inspection endpoint and a Toolbox/Properties panel with JSON download. Standard Info dictionary values, file size, PDF header version, encryption/signature state, and per-page dimensions/rotation come from the shared inspect_pdf adapter. API tests verify fields and no revision change; the live browser displayed metadata and page dimensions and reported a successful JSON download. Full pytest: **176 passed**; Ruff check/format, mypy (26 files) and Angular production build passed; Sass budget warning remains at 13.49 kB vs 12 kB.

Reference check: the user-run View Metadata drawer on port 3000 showed a one-page count while its viewer had two pages. Applying it failed with Metadata object is required. TechnoPDF implements the advertised metadata view, but does not yet expose XMP/custom metadata or details from encrypted documents.


### W15 — Edit PDF metadata — 2026-12-04

Added the approved metadata_set session command and a Properties-panel editor for title, author, subject, keywords, creator and producer. It updates ModDate, retains unspecified standard fields and refreshes the metadata report after the rewrite. Original files are not overwritten. API/engine tests verify metadata values, approval, revision, reopen and source-byte preservation. Browser E2E saved a title and keywords and observed the updated report. Full pytest: **178 passed**; Ruff check/format, mypy and Angular production build passed; existing Sass warning remains 13.49 kB vs 12 kB. Unsupported/signed/form structures and XMP metadata remain unsupported.

### W16 — Remove PDF metadata — 2026-12-04

Added the `metadata_remove` typed command and Properties/Toolbox workflow for selecting standard Info fields, creation/modification dates and catalog XMP. The shared executor requires confirmation and revision checks and preserves the source file. Engine/API coverage verifies Info/XMP removal, page retention, approval, revision, downloaded output and original bytes. Browser E2E set recognizable values, removed them, and confirmed empty metadata fields at revision 2. Full pytest: **180 passed**; Ruff check/format, mypy (26 files) and Angular production build passed; stylesheet budget remains over by 1.49 kB (13.49 kB vs 12 kB). Partial support: it does not scrub content streams, attachments, annotations or other embedded metadata. Signed, form-bearing and unsupported PDFs are refused. The reference catalog has 132 configured tools; TechnoPDF now exposes 34 implemented Toolbox actions.

### W17 — Remove blank pages — 2026-12-04

Added `remove_blank_pages` through the shared command registry, typed API whitelist and Toolbox action. It renders bounded PDFium thumbnails and computes grayscale entropy with the source threshold mapping (default 99). It refuses all-blank documents and unsupported structures remain protected by the common safe rewrite check. Engine/API tests verify detection, retained searchable content, source preservation, approval and a single revision. Browser E2E opened a two-page PDF with one blank page, removed it through the Toolbox and observed “Removed 1 blank page” and Page 1 of 1. Full pytest: **183 passed**; Ruff check/format, mypy (26 files), Angular build passed; existing Sass budget warning is 13.49 kB vs 12 kB. No candidate review list or scan-range filters are implemented; sparse/light scans can be detected as blank. Session undo is available until the document is closed. TechnoPDF exposes 35 real Toolbox actions against the 132 configured reference tools.

### W18 — Add PDF bookmark — 2026-12-04

Added the approval-gated `bookmark_add` typed command and Toolbox workflow for a standard PDF outline item on a selected page. pypdf output reopens with the requested title and page destination. Existing outlines and other unsupported PDF structures are refused by the safe rewrite policy. Engine/API tests verify title/destination, source preservation, invalid page refusal, outline refusal, approval and revision. Browser E2E added “Browser E2E Bookmark” to page 1 of a new blank PDF through the live Toolbox. Full pytest: **186 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; stylesheet budget remains at 13.49 kB vs 12 kB. Partial parity: editing, importing, deleting, extracting and hierarchical bookmark controls are absent. The reference catalog has 132 configured tools; TechnoPDF now exposes 36 executable Toolbox actions.

### W19 — Remove Annotations — 2026-12-04

Added the approval-gated `annotations_remove` command and Toolbox workflow. It removes the full `/Annots` array from every page through the shared safe rewrite path; annotations categories and page selection are not configurable. Engine/API tests confirm comments and URI links are removed, content/page count/source bytes are preserved, and approval/revision checks work. Browser E2E added a clickable external link and removed it through the live Toolbox; success appeared and the link overlay disappeared. Full pytest: **188 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass warning is 13.49 kB vs 12 kB. Painted page content remains. Signed, form-bearing and unsupported PDFs are refused. TechnoPDF now exposes 37 executable Toolbox actions against 132 configured reference tools.

### W20 — Add text watermark — 2026-12-04

Added the approved `watermark_add` typed command and Toolbox workflow for centered text watermarks on selected pages, with user controls for page ranges, size, opacity, rotation and RGB color. It writes text with an ExtGState alpha resource through the shared safe rewrite. Engine/API tests verify selected-page behavior, extracted mark text, transparency, rotation, rendering, source preservation, invalid arguments, approval and revision. Browser E2E created two pages and added “TEST MARK” to page 2 only at 60% opacity, 0°, 24 pt and red; the success status and rendered text appeared. Full pytest: **194 passed**; Ruff check/format, mypy (26 files), and Angular production build passed; Sass warning remains 13.49 kB vs 12 kB. Partial parity: image watermark, tiling, custom positioning, flattening and CJK embedding are unsupported. TechnoPDF exposes 38 executable Toolbox actions against 132 configured reference tools.
### W21 — Header & Footer web workflow — 2026-12-04

Compared the pinned PDFCraft `header-footer` tool, its six Studio text inputs, processor dispatch and `HeaderFooterProcessor`. Added `header_footer_add` to the shared approval-gated session executor and loopback API; the Toolbox and editing toolbar now expose left/center/right headers and footers on selected one-based pages, `{page}` / `{total}` / `{date}` placeholders, 8–18 pt Helvetica, a 30 pt margin and optional cover-page skip. The operation refuses non-WinAnsi text and unsupported page/document structures. Date substitution uses the API host's local date format.

Engine/API tests verify extracted overlay text, page and total placeholders, selected-page behavior, skipped cover, approval/revision, reopened download and source-byte preservation. Browser E2E connected to the API, created a two-page PDF, submitted header/footer text and selected pages, enabled the cover-page skip, and observed “Headers and footers added.” No browser console errors were reported. Full pytest: **196 passed**; Ruff check, Ruff format (83 files), mypy (26 source files), manifest JSON validation and `git diff --check` passed. Angular production build passed (483.90 kB initial bundle, 446.90 kB lazy PDF.js chunk); Sass stylesheet budget warning remains 13.49 kB vs 12 kB.

TechnoPDF exposes **39** executable Toolbox actions against PDFCraft's 132 configured entries. Header/footer parity is partial: custom fonts/colors, image content and independent position controls per page are unavailable. The reference processor supports optional date/page decorations, but its Studio drawer currently sends flat fields while the processor expects nested header/footer values; this discrepancy was observed in the inspected source.

### W22 — Preset PDF stamps — 2026-12-04

Compared PDFCraft's `add-stamps` catalogue, Studio preset/position controls and `StampsProcessor`. Added the approval-gated `stamp_add` shared operation and Toolbox/toolbar workflow for CONFIDENTIAL, APPROVED, DRAFT, URGENT, FINAL and VOID stamps on selected pages, with center/top-right/bottom-right placement and 0–1 opacity. Colored border and Helvetica Bold label are painted into page content; the operation retains source bytes and refuses unsafe documents. The upstream drawer sends `{stamp, position, opacity}` while the processor requires `stamps[]`; the processor preset table also omits the drawer's URGENT and VOID options. No AGPL code/assets were copied.

Engine tests verify selection, label, right-corner rectangle geometry, alpha state, original-byte preservation and invalid-input refusal. API tests verify missing-approval refusal, one revision and downloaded/reopened stamp content. Browser E2E created a blank PDF and applied an APPROVED stamp at the top-right with 0.65 opacity; the PDF.js canvas visibly rendered its green border and label, and no console errors were reported. Full pytest: **201 passed**; Ruff check, Ruff format (83 files), mypy (26 source files), manifest JSON validation and `git diff --check` passed. Angular build passed (485.62 kB initial bundle, 446.90 kB lazy PDF.js chunk); Sass stylesheet budget warning remains 13.49 kB vs 12 kB. TechnoPDF now exposes **40** executable Toolbox actions against PDFCraft's 132 configured entries. Partial parity: no image stamps, arbitrary drag placement, rotation, or custom size/color.

### W23 — Page Background Color — 2026-12-04

Compared PDFCraft's `background-color` options and processor. Added the approval-gated `background_add` shared operation and Toolbox/editor-toolbar action for a selected page range, RGB hex input and opacity. It prepends a transparent fill stream ahead of source page content, preserving searchable text and original source bytes. Rotated and non-default CropBox pages are refused by the current placement-coordinate safety rule. Existing opaque page artwork remains in front of the fill and can obscure it; the reference processor also draws its embedded source page above the fill.

Engine/API tests pass for stream ordering, selected pages, alpha state, rendered pixel color, approval, revision, reopened download, source preservation and refusal behavior. Browser E2E connected to the local API, created a blank PDF, applied `#FF0000` at full opacity, and verified the canvas rendered solid red with “Background color applied to 1 page.” No browser console errors were reported. Full pytest: **203 passed**; Ruff check, Ruff format (83 files), mypy (26 source files), manifest JSON validation and `git diff --check` passed. Angular production build passed (487.21 kB initial bundle, 446.90 kB lazy PDF.js chunk); the existing Sass stylesheet budget warning remains 13.49 kB vs 12 kB. TechnoPDF now exposes **41** executable Toolbox actions against PDFCraft's 132 configured entries. Partial support: rotated/non-default-crop pages are refused; existing opaque page backgrounds may cover the inserted fill; color is shared across selected pages.

### W24 — Invert Colors — 2026-12-04

Compared PDFCraft's `invert-colors` catalogue entry and `InvertColorsProcessor`. Added the approval-gated `invert_colors` shared executor command, API route and Toolbox/editor-toolbar action with one-based page selection and a 0.5–3 render-scale control. PDFium renders and Pillow inverts the selected page bitmap; pypdf replaces selected page content with an image XObject and preserves other page content/order. Selected page boxes normalize to the rendered viewport so rotation/crop appearance is retained. The UI warns that selected pages flatten text and vector objects, and that PDFs with annotations, forms or signatures are refused.

Engine tests verify inverted pixels, unchanged unselected pages/text, selected page image-only output, rotation/crop geometry normalization and source preservation. API tests verify approval, revision and downloaded/reopened output. Browser E2E created a blank PDF, accepted the rasterization warning, inverted page 1 at scale 0.5, and visually confirmed a black PDF.js page with the success message. No browser console errors were reported. Full pytest: **206 passed**; Ruff check, Ruff format (83 files), mypy (26 source files), manifest validation and `git diff --check` passed. Angular production build passed (488.65 kB initial bundle, 446.90 kB lazy PDF.js chunk), with the existing Sass budget warning at 13.49 kB vs 12 kB. TechnoPDF now exposes **42** executable actions against PDFCraft's 132 configured entries. Partial support: documents with annotations, forms, signatures or unsupported catalog structures are refused. Processing is bounded to 100 selected pages, 25 million pixels per page and 80 million total pixels. The reference processor also rasterizes, but its selected-page path drops unselected pages from output; TechnoPDF retains them.


### W25 — Compress PDF — 2026-12-04

Compared PDFCraft's pinned `compress-pdf` catalogue, `CompressPDFProcessor`, default `condense` behavior, PyMuPDF image helper and Studio controls. Expanded the approved `pdf_compress` command and browser form to expose low/medium/high image quality, the image-optimization toggle, and Info/XMP metadata removal. The local backend uses pikepdf's qpdf `JobBuilder`: recompresses streams, deduplicates objects, and optionally optimizes eligible embedded images at qualities 40/65/85. Text/vector content remains searchable. The operation enforces same-page-count reopen validation, approved-root output, output-size limit, safe rewrite refusals, and atomic publication. qpdf re-encoding does not downsample to the reference's per-quality DPI targets; Photon page rasterization is also absent, so the feature remains partial. No API key or cloud call is involved.

Full pytest passed: **210 passed**, including output reopening, searchable vector text and metadata preservation, image optimization and rendered output, optional metadata removal, source-byte preservation, invalid quality, API approval and revision checks. Ruff check/format, mypy (26 files), refreshed lock check, manifest validation and `git diff --check` passed. Browser E2E selected low image quality and metadata removal; the request body contained both settings and the live API returned HTTP 200 with a completion message. No browser console errors were reported. Angular production build passed (491.28 kB initial bundle; PDF.js chunk 446.90 kB); Sass budget warning remains 13.49 kB vs 12 kB. TechnoPDF exposes **43** executable Toolbox actions against PDFCraft's 132 configured entries. Image optimization is lossy and may not reduce every input; users receive a confirmation before it runs.

### W26 — PDF to Greyscale — 2026-12-04

Compared PDFCraft's `pdf-to-greyscale` catalogue, processor and Studio controls. Added `pdf_grayscale` to the shared executor and local API, with a Toolbox/editor action for one-based page ranges, luminosity/average/lightness and render quality 1–3 px/pt. Selected pages become grayscale raster images; unselected pages and page order are retained. The UI explains the loss of searchable text on converted pages and confirms before mutation. Safe rewrite refusals and render/page pixel bounds apply.

Engine tests verify the three methods on real red/blue PDF page pixels, selected-only conversion, unselected page preservation, all-page selection, rotation normalization, invalid options and unchanged source bytes. API test verifies approval refusal, one revision and reopened image output. Browser E2E created a blank PDF and invoked the page/method/quality prompts; the live `pdf_grayscale` request returned HTTP 200 and the UI showed “Converted 1 selected page to grayscale; converted pages are raster images.” Browser console had zero errors. Full pytest: **215 passed**; Ruff check and format, mypy (26 files), manifest JSON, and `git diff --check` passed. Angular production build passed (493.13 kB initial, 446.90 kB PDF.js lazy bundle); existing Sass warning remains at 13.49 kB vs 12 kB. TechnoPDF exposes **44** executable Toolbox actions against PDFCraft's 132 configured entries. Partial parity: conversion rasterizes selected pages, limited to 100 pages, 25 million pixels/page and 80 million total pixels; unsafe or signed/form documents are refused.

### W27 — PDF Form Filler — 2026-12-04

Compared PDFCraft's `form-filler` catalogue, `FormFillerProcessor`, and upload/field controls. Added `pdf_form_fields` as a read-only shared executor command and `pdf_form_fill` as an approval-gated session mutation. The browser lists supported fields and prompts for text, checkbox, radio, and single-choice dropdown values. pypdf preserves the AcroForm field tree and widgets, writes selected values, and regenerates text appearances; edits participate in undo/revision history. Input PDFs and field counts/lengths are bounded. Embedded scripts are never executed.

Engine tests cover all four supported field types, choice validation, widget appearances/state, output reopening, source-byte preservation, XFA refusal and revision-bound executor approval. The API test verifies field listing, approval refusal, revision 1 and downloaded/reopened values. Browser E2E uploaded a generated four-field PDF, filled Name, Agree, Country and Choice, received HTTP 200/revision 1, and observed “Filled 4 form fields.” PDF.js visibly rendered the entered text and dropdown value; there were zero browser console errors. Full regression after the filler slice passed (**219 tests**); Ruff check/format and mypy passed. Angular production build passed (495.80 kB initial, 446.90 kB PDF.js lazy); existing Sass warning remains 13.49 kB vs 12 kB. TechnoPDF exposes **45** executable Toolbox actions against PDFCraft's 132 configured entries. Partial parity: XFA, signatures, scripted/calculated behavior, rich text, password/file-select inputs, list boxes, flattening and non-widget annotations remain unsupported/refused.

### Local browser access — remove token friction — 2026-12-04

Default local API mode now uses loopback binding plus a required loopback Origin; no API token is generated or requested by the web app. Explicit bearer-token mode remains available when create_app is configured with a token. API tests verify origin-required local access, hostile Origin rejection and remote ASGI peer rejection. Angular production build passed. The Studio defaults to API port 8817.

### W28 — PDF Form Creator — 2026-12-04

Compared PDFCraft's form-creator catalogue, FormCreatorProcessor and Studio authoring controls. Added approval-gated pdf_form_create in the shared session executor and loopback API plus a Toolbox/editor action to add standard text, checkbox, dropdown and radio widgets at PDF-point coordinates. Supports bounded names/options, required flags, multiline text and defaults; appearance streams are generated and the PDF is republished atomically. One-based pages and revision/approval checks apply. This is partial parity: the reference's drag-and-drop canvas, templates, undoable in-tool placement, button/date/signature-placeholder/listbox fields, labels and custom visual styling are not implemented. Rotated/cropped pages and signed, scripted/XFA or non-widget annotated documents are refused.

Engine/API tests verify widget creation, defaults and appearance state, field listing after reopen, unique-name/geometry/page bounds, source-byte preservation, explicit approval and revision 1. Full regression: **223 passed**. Ruff check and format (85 files), mypy (27 source files), and git diff --check passed. Angular production build passed; bundle budget warnings remain (initial bundle 500.13 kB vs 500 kB; Sass 13.49 kB vs 12 kB). The token-free local browser flow was previously connected and blank-PDF creation was verified; no browser E2E is claimed for form creation in this slice. The web parity table now marks form creator partial; total remains 46 exposed Toolbox actions against 132 configured reference entries.

### W29 — Studio navigation, action reachability and input contrast — 2026-12-04

Reorganized the editing action row by workspace so page organization, editing/annotation, conversion and security controls wrap into visible rows instead of extending past the right edge. Workspace tabs now select the corresponding toolbox category, clear stale searches, show a status message and open the matching inspector on desktop; narrow viewports close overlapping drawers after selection/tool activation. All text, numeric, select and textarea fields now use theme foreground/background/border tokens, with explicit placeholder, option, checkbox/radio accent and native color-scheme values for dark and light themes.

Browser verification on a blank session confirmed that workspace navigation updates the active tab, action row and toolbox category. Direct toolbar clicks opened the Add Shape and Add Link dialogs; submitting them created a rectangle and an external link with success messages. The Form Creator prompt was also opened; computed style checks showed readable dark-theme numeric entry colors (foreground `rgb(229, 229, 233)` on `rgb(25, 25, 28)`) and light-theme URL entry colors (foreground `rgb(36, 38, 43)` on `rgb(244, 244, 242)`), with visible placeholder text. Angular production build passed; existing bundle/Sass budgets remain exceeded by 2.94 kB and 1.91 kB respectively. `git diff --check` passed.

### W30 — Form control theme contrast — 2026-12-04

Unified text, URL, numeric, password, select, textarea and search control colors across dark and light Studio themes. Fields now use high-contrast foregrounds, dedicated field surfaces and stronger borders; placeholders, option lists, autofill text, color pickers, ranges, checkbox/radio accents, disabled/read-only states and keyboard focus rings also receive theme-aware styling. Rules live in the global stylesheet to cover tool dialogs and controls owned by child components; Toolbox search and connection fields explicitly use the same field palette.

Browser computed-style checks in both themes confirmed dark text `rgb(244, 244, 246)` over `rgb(36, 36, 40)` and light text `rgb(32, 33, 38)` over white, with distinct borders and muted placeholders. Angular production build passed; the existing initial bundle (504.97 kB vs 500 kB) and app Sass (14.18 kB vs 12 kB) remain above warning budgets but below build failure limits. No PDF behavior changed.

### W31 — Sticky note annotations — 2026-12-04

Added `sticky_note_add` as a typed, approval-gated session mutation. It creates a standard PDF `/Text` annotation with bounded author/content and one-based page-point coordinates. The Edit workspace and Toolbox expose note creation; the PDF.js viewer detects standalone text notes and displays an accessible icon with expandable note contents. Safe rewrites preserve standalone notes and validated external URI links while refusing action-bearing, threaded, popup and other annotation types.

Focused engine tests pass (**2 passed**) for serialized annotation fields and non-zero MediaBox placement, coordinate/content validation and preservation through a later text rewrite. Ruff passed for changed Python files; manifest JSON and `git diff --check` passed. Angular production build passed (508.43 kB initial bundle including a 446.90 kB lazy PDF.js chunk); existing bundle (500 kB) and app Sass (12 kB) budgets remain exceeded but within hard failure limits. API TestClient could not start its Windows asyncio socket pair in the restricted test runner. In the live browser, the new prompt collected note content and coordinates, but the pre-existing API on port 8817 returned `command_not_found`; inspection of its tool listing showed it is a stale process without this route. Restart the API from this checkout before end-to-end validation. No full feature-parity or API E2E claim is made.

### Documentation handoff — 2026-12-04

Updated README local web startup, token-free loopback mode, API restart guidance and explicit partial-parity boundary. Added browser workflow requirements to `AGENTS.md`, extended the feature-audit skill, and added a focused web parity skill. Added `docs/CODEX_EVIDENCE_PACK.md` to summarize lifecycle stages and available evidence. Historical per-stage model IDs are unavailable in repository artifacts and are not fabricated; the evidence pack records that limit. Documentation-only validation: `git diff --check` passed.

### Hosted API preparation — 2026-12-04

Added draft authenticated remote mode, exact origin/host checks, smaller upload/session limits, and hosted frontend token entry/upload consent. API regression: 43 passed outside the restricted Windows runner; Angular production build passed with existing bundle warnings. Deployment is not complete: worker isolation and processing timeout enforcement remain required by AGENTS.md. Configuration and limitations are in docs/RENDER_API_DEPLOYMENT.md. Changes are uncommitted; no Python Render service has been created.


### Hosted worker implementation — 2026-12-04

Added authenticated gateway with separate disposable PDF worker, Linux memory/file/CPU limits, body/output bounds, serialized requests, worker timeout/reset and temporary-file cleanup. Token stays in gateway; frontend token remains in memory and uploads require consent. Full Windows suite: 228 passed; after cancellation/auth hardening, focused API suite: 44 passed. Ruff, formatting and mypy passed. Angular build passed with existing warnings. Linux workflow and actual Render deployment verification remain pending.

