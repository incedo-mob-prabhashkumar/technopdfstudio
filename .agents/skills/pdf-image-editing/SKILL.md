---
name: pdf-image-editing
description: Select, insert, transform, replace, or remove PDF image objects safely.
---

# Responsibilities

Implement image-object editing in the PDF service layer and expose it through revision-bound canvas selection and typed commands.

# Source analysis

Inspect pinned `crates/edit/src/images.rs`, object selection/copy/paste, image/COS/filter code, automation object tools, canvas image selection, and tests. Identify XObjects versus inline images, masks, clipping, CTMs, shared references and decoding limits.

# Implementation guidance

Preserve transforms and resource sharing. A replacement should validate color space, dimensions, alpha/masks and decoder limits, then update only intended references. Commit a reparsed and render-checked revision through the executor; invalidate caches on success.

# Security

Enforce compressed/decompressed byte, pixel, recursion and time limits. Reject unsupported filters or ambiguous shared objects without mutation. Do not trust filenames or image metadata.

# Validation and acceptance

Cover JPEG, PNG alpha, masks, inline images, form XObjects, clipping, rotations, shared resources, malformed streams, rollback, undo/redo, independent pixel rendering, native drag/resize/replace workflows and source hashes. Run project quality gates.
