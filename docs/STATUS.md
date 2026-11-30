# Status

## Day 1 — Repository analysis and Python foundation

**State:** Complete; stopped at the milestone boundary for review. Day 2 has not started.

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
- Day 2 is **ready to begin after review**: the package, pinned geometry base, protocols, Qt dependency and CI gates are in place. The Qt window, viewer, render adapter, responsiveness/cancellation behavior, and native UI smoke tests remain Day 2 work.
- Stop here. Await milestone review before starting the viewer.

### Git diff summary

The starter workspace has no commits (`git status` reports `No commits yet on master`), so the new application files appear as untracked additions rather than a conventional tracked diff. Day 1 added the Python foundation, tests, build/CI and license artifacts above; no commits, pushes, releases, or edits to either reference repository were made.
