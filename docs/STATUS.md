# Status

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
