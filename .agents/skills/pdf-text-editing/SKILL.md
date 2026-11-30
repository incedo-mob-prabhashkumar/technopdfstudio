---
name: pdf-text-editing
description: Add or edit text in PDF content with explicit font, encoding, layout, and refusal behavior.
---

# Responsibilities

Implement text selection, insertion, deletion, replacement, styling and layout as typed session commands backed by a native editing canvas.

# Source analysis

Read pinned `edit/src/text/**`, `edit/src/added/**`, `content`, `fonts`, relevant `engine` transactions, automation text tools, UI text editor/replacement tools, and tests. Record source behaviors for clipping, paragraph layout, unsupported glyphs and shared streams.

# Implementation guidance

Keep page/PDF/canvas coordinate transforms explicit. Use revision-bound text blocks and preserve original operators outside the edited block. Resolve font coverage, shaping, glyph encoding, embedding and line wrapping before writing. Report skipped/refused text; never cover old text with a rectangle to claim replacement.

# Security

Bound extracted text, glyph count, font bytes, layout operations, and document recursion. Refuse unsupported scripts/encodings or ambiguous transformations without mutation. Audit font asset licenses and retain attribution.

# Validation and acceptance

Test Latin and complex scripts, embedded/subset fonts, missing glyphs, clipping, rotated/cropped pages, multiple blocks, replacement overflow, malformed streams, rollback, undo/redo, extraction and independent rendering. Verify actual native selection/edit/save/reopen and source preservation; run project quality gates.
