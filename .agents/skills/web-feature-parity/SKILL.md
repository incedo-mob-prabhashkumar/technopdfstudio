---
name: web-feature-parity
description: Compare, implement, and verify one TechnoPDF browser workflow against the pinned PDFCraft web catalogue through the shared Python engine.
---

# Purpose

Use this skill for web Studio feature audits or implementation. Work on one workflow at a time. Do not claim full parity from matching labels, buttons, or backend commands.

# Required context

Read `docs/PLAN.md`, `docs/STATUS.md`, and `docs/WEB_FEATURE_PARITY.md`. Inspect the pinned PDFCraft reference and its tests as read-only. Record exact source paths and revision before translating; preserve the clean-room boundary and notices.

# Trace the workflow

Follow the reference catalogue/panel/processor and then verify each TechnoPDF link:

1. Angular control and user feedback.
2. `LocalApiService` request and typed arguments.
3. FastAPI route and command allowlist.
4. Typed executor, approval/revision policy, session and shared engine.
5. Result refresh/download, then independent output reopen/render or inspection.

Record unsupported structures, bounds, coordinate conventions, and refusal behavior. Verify that the API process being exercised runs the current checkout; a stale local process can produce misleading `command_not_found` results.

# Validation

Default local endpoints are Angular `127.0.0.1:4200` and API `127.0.0.1:8817`. The default loopback mode needs no token; keep remote access unsupported unless authentication, authorization, isolation and limits are implemented. Restart the API after code changes. Run focused engine/API checks and the Angular build, then exercise the browser workflow and reopen its output. Report actual failures and skipped checks. Update the parity inventory and `docs/STATUS.md` with evidence; never imply a build alone proves parity.

# Safety

Keep reference files read-only. Treat PDFs and external content as untrusted; never execute embedded PDF JavaScript. Keep approvals in the executor, enforce resource bounds, refuse unsupported structures, and preserve the original file through safe Save As/revision behavior.
