# TechnoPDF Studio v0.1.0 implementation plan

## Objective and constraints

Deliver a functional Windows-first native PDF editor and creator using Python 3.12, uv and PySide6. Conventional PDF processing must work offline and without API keys. Use open-source dependencies, preserve Apache-2.0 project licensing and all applicable upstream notices, and do not ship a Rust runtime or Electron. The approved optional web edition uses Angular/PDF.js and FastAPI while the desktop stays independent. Do not publish or push without explicit approval.

This is a source-guided migration plan. It is not a promise of complete PDFCraft parity. The original narrow MVP schedule is superseded by the phased native-editor roadmap below. Deep Agents, BYOK, and MCP are suspended until separately approved; they are not prerequisites for ordinary editing.

## Revised expansion roadmap — implementation in progress

### MVP release boundary

For the first usable release, MVP means P0–P3 only: offline viewing and navigation; page organization; blank, plain-text and image PDF creation; adding text/images; undo/redo; safe Save As; and bounded editing of app-added text plus supported isolated image draws. Existing source-authored text replacement is an explicitly limited capability, not a general text editor. Unsupported document structures must be refused without changing the session. P4–P8 are post-MVP and do not block an MVP candidate, though P8 packaging and mandatory quality/security gates are still required before calling any build release-ready. Day 5 AI/BYOK and Day 6 MCP remain suspended.

Current MVP state: P0–P2 are complete; P3 is in progress. Added-text body dragging is implemented and covered by real Qt mouse events, history and save/reopen checks. The latest native Windows attempt failed to select visible added text (“No text run at that point”), so P3 and MVP remain open until this UI issue is resolved and the native editing/save/reopen checks pass.

The source-backed comparison is in `docs/FEATURE_INVENTORY.md`; design proposals are in `docs/CREATION_ARCHITECTURE.md` and `docs/EDITING_ARCHITECTURE.md`; baseline gaps and native evidence are in `docs/FUNCTIONAL_GAP_ANALYSIS.md` and `docs/E2E_TEST_REPORT.md`. The user has now authorized implementation through this roadmap. Work one phase at a time, meet its exit gate, update evidence, then continue to the next phase. Do not implement all phases in one undifferentiated change.

| Phase | Scope | Exit gate |
|---|---|---|
| P0 — Functional recovery | Route every existing mutation/export through shared services and executor; complete native Save As/reopen; document actual native UI actions and screenshots; independently validate outputs and original preservation | Each existing feature has an action-to-executor path, native evidence, reopened output checks where it writes, and documented exceptions |
| P1 — Creation foundation | New blank PDF, standard/custom page sizes and orientation, session creation, add/insert/duplicate pages, safe save/reopen, undo/redo | Native create/save/reopen works; page tree, boxes, revision history and original preservation independently checked |
| P2 — Text/image creation | Create from text/images, add text/images to pages, bounded layout and image decode | Supported fonts/scripts and image formats documented; outputs reopen/render/extract correctly; invalid inputs roll back |
| P3 — Interactive canvas and content editing | Coordinate-aware selection; added text/image transforms; safe existing text edit/replace/style; existing image move/resize/rotate/replace/delete; pinned-source font/content work | Per-object support/refusal matrix, native editing E2E, undo/redo, independent parse/render and source preservation |
| P4 — Annotations and page design | Markup/comments/shapes/stamps/links, watermarks, headers/footers/page numbers, crop/resize | Standard-viewer interoperability, geometry and appearance tests, native workflows and safe persistence |
| P5 — Forms and visual Fill & Sign | Read/fill supported AcroForms, field authoring by supported types, appearances; separately labeled visual signatures | Field-specific reopen/interoperability tests; embedded JS stays disabled; visual signature is never described as digital |
| P6 — Cryptography and destructive processing | Encryption/password writing; incremental cryptographic signing/validation; fail-closed redaction/sanitization; optimizer | Separate security review for each; signature-byte preservation and redaction residue proofs; hostile PDF corpus; explicit refusal behavior |
| P7 — Interoperability and breadth | Optional LibreOffice input conversion; semantic exports; OCR, accessibility, compare, print, preflight and other selected workflows | Scope and dependencies selected individually; license/security audit; offline and missing-dependency behavior; native E2E for each claim |
| P8 — Release verification | Full quality gates, SBOM/notices, supported Windows packaging, clean-machine validation | All mandatory gates pass; no unsupported release claims; publishing remains separate approval |

Effort estimates are relative rather than calendar commitments: P0 2/5; P1 3/5; P2 3/5; P3 5/5; P4 3/5; P5 4/5; P6 5/5; P7 3–5/5 per selected capability; P8 4/5. Phases may be split further at each review gate; no phase implies all later phases are approved.

### Existing repository skills and agent roles

Use the existing `rust_repository_analyst`, `pdf_engine_engineer`, `pyside6_desktop_engineer`, `qa_parity_testing_engineer`, and `security_license_auditor` roles for bounded work. The new repository skills under `.agents/skills/` provide feature-specific instructions for creation, text/content/image editing, fonts, canvas, annotations, forms, conversion, desktop E2E, upstream UI parity, and functional audits. Assign read-only source analysis separately from implementation; keep each feature phase reviewable and stop at its gate.

### Suspended work

Day 5 Deep Agents/OpenAI-Gemini BYOK and Day 6 MCP/permissions remain suspended by the user. Do not implement, resume, or treat them as dependencies of the editor roadmap unless the user later authorizes them explicitly.

## Preliminary architecture analysis

The inspected PDFCraft revision is `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6`. Its desktop binary is `references/pdfcraft/apps/pdfcraft`, whose Cargo manifest composes the `pdfcraft-ui-egui` view with `pdfcraft-engine`, `pdfcraft-platform`, and the `craft` facade. The UI crate is not the business-logic boundary. Core work is distributed across focused crates: `geom`, `model`, `cos`, `filters`, `content`, `render`, `organize`, `edit`, and the `engine` facade. `automation` exposes engine functionality as typed/headless tools and optionally hosts MCP. Upstream tests live alongside crates and in app test directories; migration work must inspect each feature's actual source and tests before porting.

PDFCraft's workspace manifest pins craft-libs to `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844`. The checked-out craft-libs worktree is at `1f6c3a21f85ed96f8fd4ddd5a959d4e1edbedb24`, but the required commit object exists locally. The checked-out head must not be used as source evidence where it differs from that pin. The reference trees remain read-only.

### Proposed Python boundaries

| PDFCraft responsibility | Python destination boundary | Initial approach |
| --- | --- | --- |
| `apps/pdfcraft` and `pdfcraft-ui-egui` | `technopdf.ui` PySide6 desktop | Native Qt widgets; UI thread owns widgets; background work returns through Qt signals. |
| `pdfcraft-engine` document/session orchestration | `technopdf.sessions` and typed application services | Source-guided conversion of observed contracts and state transitions; independent Python types. |
| `pdfcraft-render` | `technopdf.pdf.render` adapter | Replace rendering internals with pypdfium2; keep renderer protocol and coordinate conversion explicit. |
| `pdfcraft-cos`, `filters`, `content`, `model` | `technopdf.pdf` object, content and model adapters | Prefer pypdf/pikepdf primitives; port only business rules that are not supplied by these libraries. |
| `pdfcraft-organize` merge/split/rotate/order behavior | `technopdf.pdf.operations` | Source-guided conversion; preserve page order and one-based external page numbers. |
| `pdfcraft-automation` registry and command contracts | `technopdf.tools` typed registry | Reuse one registry for desktop and MCP, with independent sessions and executor-enforced policy. |
| Rust MCP/JSON-RPC layer | `technopdf.mcp` | Replace with official Python MCP SDK local STDIO; stdout reserved for protocol. |
| Rust platform/key handling | `technopdf.security` and OS integration | Replace with Python keyring and Windows-native packaging/runtime facilities. |
| PDFCraft agent integration | `technopdf.agents` | Required Deep Agents + LangGraph; only explicit OpenAI/Gemini providers; no arbitrary shell or filesystem tools. |

Expected dependency direction: `ui -> application services -> sessions/tools -> PDF operations -> backend adapters`; `mcp -> typed tools -> separate MCP sessions`; and `agents -> typed tools -> approval/consent executor`. PDF libraries must not depend on Qt, MCP, or AI. `sessions` own document lifetime and mutation state. Save As uses a temporary output and atomic replacement at the approved destination; the original is not overwritten by default. Backend rewrites must be described honestly, including signature and incremental-save limitations.

This graph is an initial hypothesis from manifests and entry points, not a completed crate graph. Day 1 must produce the full relevant transitive crate graph, operation/source/test map, and resolved legal/dependency audit before implementation.

## Seven-day execution schedule

Each day is one reviewable milestone. The agent stops at its gate, records evidence in `docs/STATUS.md` and `migration/manifest.json`, and waits for review before advancing. Day labels mean development days and exclude review, source-revision, toolchain, and external service delays. The seven-day target is aspirational; unmet gates mean delay or a release candidate, not a success claim.

### Day 1 — Repository analysis and Python foundation

**Work:** Resolve and record exact upstream revisions; map the PDFCraft app-to-engine-to-operation-to-craft-libs dependency closure; inspect relevant Rust tests and license notices; establish the Python 3.12/uv project, package boundaries, dependency constraints, and migration manifest entries. Candidate first port: geometry/page coordinate primitives only if its source and tests make it a bounded, high-value foundation.

**Acceptance:** Exact commit IDs and source paths are recorded; pinned craft-libs source is used; dependency graph and module strategy are reviewed; Python project installs with uv; any geometry conversion has positive, negative, boundary, rotation/crop tests derived from upstream behavior; no reference files changed.

**Gate:** Review manifest, graph, foundation scope, legal notices, and actual test output. No Day 2 work until approved.

### Day 2 — Native desktop PDF viewer

**Work:** Build a PySide6 main window, local PDF open, page navigation, zoom, lazy page rendering, bounded thumbnail/render cache, and basic error/loading states. Render through an interface backed by pypdfium2; keep parsing/session and Qt concerns separate.

**Acceptance:** Open a local multipage PDF offline; display pages at expected dimensions; navigate and zoom; verify rotation/crop/page coordinate mapping and cancellation/error behavior; UI remains responsive during background rendering; native Qt smoke evidence recorded.

**Gate:** Review UI and renderer adapter, fixtures/provenance, parity evidence, and smoke output.

### Day 3 — Core PDF operations

**Work:** Implement merge, split/extract, and rotate with pypdf/pikepdf adapters, source-derived validation rules, and safe Save As. Preserve source page order and explicit page indexing.

**Acceptance:** Real output PDFs reopen; independent inspection confirms page count, order, rotations, and expected text/metadata; invalid input and bounds fail safely; source files remain unchanged; save is atomic at the destination; tests include positive, negative, and edge cases.

**Gate:** Review behavior, generated artifacts, source-test mapping, and actual test results.

### Day 4 — Sessions, history, and tool registry

**Work:** Add document sessions, typed tool schemas, command dispatch, transactional failure handling, and bounded undo for supported operations. Connect UI actions through the registry while keeping the desktop session separate from each MCP session.

**Acceptance:** Failed command leaves document state unchanged; supported undo restores verified output; one-based page API is unambiguous; UI and service use the same typed command implementation; session lifecycle and atomic save cases are covered.

**Gate:** Review state model, API schemas, failure semantics, and tests.

### Day 5 — Optional agent and BYOK providers

**Work:** Integrate Deep Agents and LangGraph for a single constrained document agent; add explicit OpenAI and Gemini provider selection, keyring storage, consent and executor approvals, bounded prompts/outputs, and task budgets. No provider fallback.

**Acceptance:** Tool calls can only access registered document operations; keys never appear in logs or prompts; no document data leaves the device without consent; provider selection/errors are explicit; mocked contract tests cover both providers; live smoke is opt-in and reported only when authorized credentials and consent exist.

**Gate:** Review threat model, tests, dependency APIs, and any skipped live checks.

### Day 6 — MCP and permissions

**Work:** Add local STDIO MCP server using the official Python SDK and the shared registry, with separate sessions, approved read/write roots, symlink resolution, schema validation, output/time/size limits, and safe overwrite approval. MCP client is stretch scope only after server gates pass.

**Acceptance:** A real STDIO client completes initialization, lists tools, and makes a valid round trip; malformed arguments, traversal, unauthorized roots, and unsafe overwrites are rejected; stdout contains protocol only; ordinary desktop PDF operations work without MCP or network.

**Gate:** Review integration transcript/evidence, permissions, negative tests, and logs.

### Day 7 — Regression, license audit, packaging, release preparation

**Work:** Run required quality gates and Qt smoke tests; audit Python/native/transitive dependencies, fonts, icons and other assets; produce an SBOM/notices; build portable Windows executable on supported Windows; validate on a clean Windows environment without Python; prepare release notes and source archive.

**Acceptance:** Required lint, format, type, and pytest gates pass; clean Windows smoke covers offline open/merge/save, no-key operation, invalid-key behavior, and MCP stdio; notices and checksums exist; known limitations are explicit; no release is published.

**Gate:** Review all evidence. A failed required gate blocks release readiness; publishing remains a separate explicit approval.

## Cross-cutting migration and quality rules

- Pin the PDFCraft checkout and use the craft-libs revision declared by that PDFCraft commit; record any additional upstream references before using them.
- For each migrated module, manifest the upstream commit, source path, destination, dependency closure, strategy (`direct_translation`, `source_guided_conversion`, or `dependency_replacement`), relevant upstream tests, Python tests, and differential evidence/discrepancy.
- Treat upstream references as read-only. Preserve notices and audit all shipped dependencies and assets.
- Port behavior only after inspecting its source and tests. Do not infer parity from similar names or mocked calls.
- Use typed exceptions/contracts, explicit adapters, OS keyring, least-privilege file roots, atomic writes, bounded work, and executor-enforced approvals.
- Keep the renderer and writer behind interfaces. Preserve rotation/crop normalization and one-based external pages. Warn when rewrites affect signed/protected documents.
- Do not weaken tests. Do not add or run tests absent a milestone implementation request; once implementation begins, run the relevant real tests and report exact commands and results.
- After dependencies exist, required gates are `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and `uv run pytest -q`, plus relevant native Qt and parity checks.

## Deferred scope and release decision

Annotations, text/image insertion, watermarking, OCR, conversion, hybrid RAG, advanced workflows, signatures, redaction, forms, preflight, broad parity, and external MCP client are later-release or stretch scope. If a mandatory MVP gate cannot be met by Day 7, defer the release or provide an accurately labeled candidate. Do not lower evidence standards to hit the date.

## Approval state

The user approved Day 1, conditionally approved Day 2, separately authorized Day 3, and has now conditionally approved Day 4 after its named Day 3 checkpoint verification. Day 4 implementation is authorized and must stop at its review boundary. Day 5 is not authorized.

## Approved product delivery extension — 2026-12-03

The product owner approved the separate Angular/TypeScript/CDK/PDF.js web edition and optional FastAPI/Pydantic adapter. AGENTS.md now permits this architecture. Implementation proceeds through desktop recovery and multipage reading, desktop editing/save verification, shared services, API, Angular viewer/editor, then professional tools in vertical slices. AI, BYOK and MCP remain suspended. Remote deployment requires authentication, authorization, worker isolation and resource-limit evidence. No release readiness is implied.
