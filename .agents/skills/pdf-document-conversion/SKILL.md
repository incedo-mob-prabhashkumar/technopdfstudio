---
name: pdf-document-conversion
description: Plan or implement local conversion between PDFs, images, text, Office, and structured exports.
---

# Responsibilities

Define conversion direction and fidelity explicitly: source-to-PDF creation differs from semantic PDF export and from raster page export.

# Source analysis

Inspect pinned `crates/create/src/office.rs`, create/export modules, automation conversion commands, relevant UI workflows and tests. Check craft-libs format dependencies and licensing at the pinned commit.

# Implementation guidance

Keep converters behind typed service interfaces; run external converters off the UI thread with capability detection. Document reflow/loss of layout, unsupported features, metadata and font behavior. Avoid silent fallback or implicit uploads.

# Security

Use private staging, strict time/output/input limits, safe argument lists (no shell), macro/link protections where available, and cleanup. Treat converter output as untrusted and reparse/re-render it. LibreOffice is optional and not assumed to be sandboxed.

# Validation and acceptance

Test missing converter, timeout, oversized output, malformed input, common office/image/text formats, offline operation, round-trip structure/text and native UI. Run license audit and project quality gates.
