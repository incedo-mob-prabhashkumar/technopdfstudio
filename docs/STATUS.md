# Status

## Current expanded roadmap status (2026-11-30)

- P0 functional recovery: complete.
- P1 blank PDF and page operations: complete.
- P2 text/image creation and page insertion: complete.
- P3 content editing: in progress; TechnoPDF-added text replacement, source-authored line replacement for fixed-width Courier or simple WinAnsi fonts with explicit metrics, and supported image move/resize/delete/rotation/replacement route through revision-bound commands. The canvas supports click selection, body drag to move, and a visible lower-right handle drag to resize; real-PDF Qt tests cover these paths. Source text replacement requires one isolated stream, equal character count/space count, matching measured advance, and unrotated matching page boxes. General text/style editing, broader image transforms, and native Windows post-change E2E remain open.
- P4–P8: not started. Day 5 AI/BYOK and Day 6 MCP remain suspended.
- Implemented-feature check: see [IMPLEMENTED_FEATURE_AUDIT.md](IMPLEMENTED_FEATURE_AUDIT.md) for service/executor/UI/test/native-evidence classification of every currently implemented feature group.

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
