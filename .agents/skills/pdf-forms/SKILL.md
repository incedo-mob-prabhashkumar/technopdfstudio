---
name: pdf-forms
description: Read, fill, create, or edit supported AcroForm fields in native TechnoPDF workflows.
---

# Responsibilities

Implement the explicitly supported form field types, values, appearances, and native field/fill interactions.

# Source analysis

Inspect pinned `crates/forms/src/**`, README, automation form tools, engine command paths, UI fields/fill-sign components, XFA boundaries and tests. Map inheritance, calculations, validation, tab order and appearance behavior separately.

# Implementation guidance

Start with bounded AcroForm reading and fill for selected types; then add authoring. Regenerate appearances and preserve field trees/widgets. Make unsupported XFA, scripts, rich text, signatures, or calculation behaviors visible and non-destructive.

# Security

Never run embedded PDF JavaScript by default. Validate field names/types/options and file size. Do not overwrite cryptographically signed documents; warn/refuse when changes affect signature validity.

# Validation and acceptance

Cover text/check/radio/choice/button/date/image fields, inheritance, missing appearances, Unicode, read-only/required flags, calculations if supported, malformed trees, reopen in another viewer, undo/redo and native fill/save workflows. Run project quality gates.
