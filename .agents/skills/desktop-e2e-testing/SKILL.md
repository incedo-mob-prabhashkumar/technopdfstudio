---
name: desktop-e2e-testing
description: Verify real TechnoPDF workflows in the native Windows PySide6 application.
---

# Responsibilities

Prove user-visible behavior with actual UI interactions, saved outputs, independent PDF inspection, and source-preservation checks.

# Source analysis

Read feature acceptance criteria, current UI actions, test fixtures/provenance, and relevant Rust UI workflow/tests. Distinguish unit, service, offscreen Qt, native UI, and external-viewer evidence.

# Implementation guidance

Use deterministic local fixtures and native dialogs. Capture screenshots at meaningful states. Record command, app launch method, fixture/output hashes, operation results, parser/render validation and cleanup. Do not claim complete feature support from backend tests alone.

# Security

Use only approved workspace files; never overwrite user sources. Avoid real secrets or network transfer. Clean only generated fixtures whose paths are known and verified.

# Validation and acceptance

Exercise success, cancellation, validation failure, save/reopen, undo/redo and source preservation. Independently reopen output with pypdf and render with PDFium; use a second viewer for interoperability where available. Update `docs/E2E_TEST_REPORT.md` with actual results and screenshots.
