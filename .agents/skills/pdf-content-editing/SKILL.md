---
name: pdf-content-editing
description: Implement safe PDF text and page-content edits using the pinned source behavior.
---

# Responsibilities

Build typed, transactional PDF content mutations outside Qt. Refuse unsupported structures before changing the session.

# Source analysis

Inspect pinned `crates/edit/src/`, `crates/content/src/`, `crates/cos/`, model/engine history, automation tool schemas/dispatch, and corresponding Rust unit/integration/UI tests. Record symbols, error/refusal conditions, dependencies, and the exact pinned craft-libs implementation.

# Implementation guidance

Preserve unrelated content operators, resources, graphics/text state, and shared object semantics. Bind object handles to document revision. Validate on a copy, reparse/re-render, then commit one undoable command. Never simulate text replacement by painting a white rectangle.

# Security

Treat PDFs as hostile. Enforce parse, recursion, byte and time limits. Refuse malformed, clipped, vertical, unsupported encoding/font, or ambiguous shared-resource edits unless the behavior is implemented and tested safely. Keep secrets and document content out of logs.

# Validation and acceptance

Run source-mapped positive, refusal, rollback, undo/redo, reopen, text extraction, independent rendering, and source-hash tests. Run project Ruff, mypy and pytest gates plus native PySide6 E2E. A feature is complete only when UI, executor, session, output and independent verification all pass.
