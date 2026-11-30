---
name: upstream-ui-parity
description: Map pinned PDFCraft native UI workflows to the TechnoPDF PySide6 interface.
---

# Responsibilities

Compare user-visible workflows and command reachability, not just backend operation names.

# Source analysis

At pinned revisions, inspect PDFCraft `ui-egui` command catalogs, panels, tools, dialogs, canvas interactions and UI integration tests alongside engine/automation dispatch. Record all gates, defaults, page-number conventions and refusal/error presentation.

# Implementation guidance

Map each workflow to a PySide6 action, typed service/executor command, session effect, save behavior and user feedback. Keep processing outside Qt handlers; update enabled state and invalidate renders after changes. Document deliberate MVP omissions.

# Security

Preserve approvals and file-root policy in executor code. Never execute PDF scripts or hide destructive operations behind prompts alone.

# Validation and acceptance

Create a workflow matrix with separate backend, automation, UI, test and Python E2E columns. Exercise each claimed UI action in the native app, capture evidence, save/reopen output and run independent checks. Run project quality gates.
