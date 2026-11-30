---
name: pdf-annotations
description: Create and edit interoperable PDF annotations, comments, markup, stamps, and page marks.
---

# Responsibilities

Implement annotations and document marks as PDF structures that survive save/reopen in other viewers.

# Source analysis

Inspect pinned `crates/annot/src/**`, `crates/edit/src/apply.rs`, automation comment/annotation tools, UI comment/prepare tools, appearance generation and round-trip/UI tests.

# Implementation guidance

Model annotation subtype, geometry, appearance, author/time, replies/popups, style, locks and page association explicitly. Use annotation objects for compatible markup/comments; use content objects for marks that must print or be permanent. Make flattening a separate explicit operation. Route every edit through shared executor/session history.

# Security

Validate finite coordinates/colors/text lengths, object references and page bounds. Do not execute annotation actions or embedded PDF JavaScript. Preserve unsupported structures or refuse rewrites that would drop them.

# Validation and acceptance

Test annotations in an independent PDF viewer, geometry under rotation/crop, replies, appearance streams, serialization round trips, undo/redo, reopen, malformed references and native tools. Run project quality gates and record UI evidence.
