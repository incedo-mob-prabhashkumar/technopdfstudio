---
name: pdf-interactive-canvas
description: Build the native PySide6 PDF canvas for object selection and editing tools.
---

# Responsibilities

Implement native canvas interaction, selection overlays, page-coordinate mapping, and gesture-to-command routing. Qt widgets remain on the main thread.

# Source analysis

Inspect pinned `ui-egui/src/canvas/**`, selection/object/image/text tools, crop/page-box workflows, engine invalidation, and relevant UI integration tests. Compare each interaction with current PySide6 viewer behavior.

# Implementation guidance

Separate rendered page pixels from interactive overlays. Normalize PDF user space, crop boxes, inherited rotation, zoom and device-pixel ratio through tested transforms. Produce typed executor requests; keep mutation logic out of event handlers. Reject stale selections after document revision changes.

# Security

Bound render cache, image size, gesture work and selection counts. Avoid untrusted HTML/script rendering. Keep long work in cancellable workers and return results through Qt signals.

# Validation and acceptance

Test coordinate round trips under rotation/crop/zoom/HiDPI, hit testing, keyboard navigation, stale handles, cancellation, cache invalidation, accessibility and native workflows. Run Qt smoke plus Ruff/mypy/pytest gates.
