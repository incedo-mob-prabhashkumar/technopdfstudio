# Proposed Desktop and Web Platform

**Status:** Approved for incremental local product delivery on 2026-12-03. This is a separate optional product surface; the native desktop runs without a server or browser. AI/BYOK/MCP remain suspended.

## Current system

The desktop app is Python 3.12 and PySide6. `technopdf.ui.MainWindow` opens documents and invokes the existing `DocumentSessionManager` and `ToolExecutor` through typed desktop command helpers. Session commands use Pydantic models, UUID document IDs, `expected_revision`, and executor policies. PDF parsing/editing, rendering, and session state remain in Python libraries behind existing boundaries.

The desktop must continue to run independently with no server, browser, account, or network requirement.

## Source comparison

Pinned PDFCraft `65eaacb6bf057daedf9e48f0fe203f14bcd08fe6` builds `apps/pdfcraft-web` as `wasm32` with Trunk and eframe. It reuses `crates/ui-egui`, enables browser platform features, reads browser files through `craft::platform::browser_files`, and uses `craft-web-host`/`craft-web-api` from the pinned craft-libs commit `0a6e42b80bfd586aee6ee1144aa98cf1ea37a844`. `packaging/web` describes a static WebAssembly site without server-side code. It is not an Angular/PDF.js/FastAPI design.

The Python web edition is therefore a separate presentation and transport port. It reuses Python services and typed commands; it does not claim implementation parity merely because PDFCraft has a browser build.

## Proposed components

```text
PySide6 desktop ──────────────┐
                              ├─ application services ─ sessions ─ ToolExecutor ─ PDF adapters
Angular + PDF.js ─ FastAPI ───┘
```

- **Desktop:** retains its current in-process calls and local file policy.
- **Angular client:** owns tabs, menus, command discovery, PDF.js rendering, interactive SVG/canvas overlays, and browser download flows. It calls a versioned API; it contains no PDF mutation rules.
- **FastAPI adapter:** optional. It validates transport inputs and authenticated identity, maps opaque web document IDs to owned sessions, constructs a least-privilege `CallerPolicy`, and invokes the shared executor. It exposes no filesystem paths or arbitrary handler calls.
- **Application services:** `technopdf.tools.commands` and the existing PDF/session operations provide the Qt-independent typed command boundary shared by desktop and API. The API adds transport validation and ownership; it does not duplicate PDF mutation logic.
- **Type contracts:** derive client TypeScript types from validated Pydantic schemas in CI; check generated output into a stable, versioned API package.

## Deployment modes

1. **Native standalone:** existing supported product. No HTTP server starts.
2. **Local browser edition:** explicit opt-in process; Angular and FastAPI bind to loopback only. Use origin/host validation and an unguessable per-run session token because localhost services can be targeted by hostile web pages.
3. **Self-hosted server:** future opt-in deployment. Requires authentication, per-user session ownership, quotas, cleanup, parser isolation, and an operational security review before release.

## Scope and deployment gate

The browser MVP covers selected existing P0–P3 operations listed in `WEB_IMPLEMENTATION_PLAN.md`. It does not include annotations, forms, signing, redaction, OCR, AI, BYOK, or MCP. The local API is opt-in and is not started by the desktop. Remote/self-hosted deployment remains gated on authenticated ownership, worker isolation, quotas, parser limits and security review.
