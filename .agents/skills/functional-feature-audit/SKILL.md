---
name: functional-feature-audit
description: Audit claimed TechnoPDF features for desktop and browser reachability and end-to-end evidence.
---

# Responsibilities

Classify each feature as missing, backend-only, UI-only, partial, or end-to-end verified. Identify the exact broken link in the implementation path. For browser workflows, use the detailed trace and checks in `.agents/skills/web-feature-parity/SKILL.md`.

# Source analysis

Compare pinned Rust implementation/tests/automation/UI with Python modules, registry handlers, menus/dialogs, tests and runtime workflows. Check that the pinned craft-libs revision is used.

# Implementation guidance

Maintain an original-to-Python matrix with separate columns for Rust backend, Rust UI, upstream tests, Python backend, shared executor, Python UI, automated tests and native E2E evidence. For browser features also track Angular control, LocalApiService, API route/allowlist, executor/session, output reopen and browser E2E evidence. Mark unknowns as not audited; do not infer parity from names or declared dependencies.

# Security

Do not run untrusted PDF JavaScript or external conversions without explicit limits. Preserve source files during checks and record only sanitized evidence.

# Validation and acceptance

For every claimed end-to-end feature, observe the corresponding UI workflow, verify saved output independently, test source preservation, and capture evidence. For web checks, confirm the API process is from the current checkout and exposes the expected route/tool. Record failed/skipped checks honestly; run project gates when implementation changes.
