---
name: pdf-creation
description: Create and assemble PDF documents, pages, text, and images in TechnoPDF Studio.
---

# Responsibilities

Implement native document creation through a typed service, existing sessions/executor, and PySide6 actions. Keep page sizing, units, pagination, image decoding, and output validation explicit.

# Source analysis

Read pinned `references/pdfcraft/crates/create/src/` APIs, README, tests, `crates/engine/src/session/files.rs`, automation `doc_create` definitions/dispatch/tests, and `ui-egui/src/workflows/create_ui.rs`. Check exact PDFCraft and craft-libs pins in `migration/manifest.json`. Distinguish upstream API behavior from UI-supported workflow.

# Implementation guidance

Start with blank pages, page sizes/orientation, page insertion/duplication, plain text, and raster images. Place pure operations under `src/technopdf/pdf/`; Qt collects inputs and issues typed commands only. Reuse session revisions, undo/redo, executor approval, and safe Save As. Validate produced bytes with pypdf and render with PDFium before commit.

# Security and licensing

Bound dimensions, page count, image pixels, decompression, memory, and runtime. Treat file contents as untrusted. Do not bundle fonts without source/license records. Office conversion is optional LibreOffice process integration, not an implicit network service; show clear dependency, timeout, and failure states.

# Validation and acceptance

Run focused pytest, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and `uv run pytest -q` when implementing. Native E2E must create, save, close, reopen, independently inspect/render, test undo/redo, and confirm source preservation. Update feature inventory, STATUS, and migration manifest with actual evidence.
