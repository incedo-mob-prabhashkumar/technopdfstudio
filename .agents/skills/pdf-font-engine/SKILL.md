---
name: pdf-font-engine
description: Analyze or implement PDF font decoding, shaping, fallback, measurement, and embedding.
---

# Responsibilities

Provide the font behavior needed by creation and content editing, with explicit coverage and fallback results.

# Source analysis

Inspect pinned `crates/fonts/src/` including PDF decoding, shaping, embedding, planning and script modules; inspect Cargo dependencies, craft-libs pin, build scripts, font manifests, license files and tests. Never infer behavior from the crate name.

# Implementation guidance

Specify font discovery, glyph coverage, shaping, metrics, encoding, subset/embedding, ToUnicode and fallback before exposing UI controls. Keep the first supported font/script matrix narrow and reported. Reuse vetted open-source libraries only after API, license, security, and packaging review.

# Security and licensing

Treat embedded fonts as untrusted and enforce size/decode bounds. Record provenance and license for every shipped font. Do not copy upstream or system fonts into the product without clearance.

# Validation and acceptance

Test WinAnsi/CID/custom encodings, subsets, ToUnicode, missing glyphs, bidirectional and complex scripts, malformed font streams, independent viewer reopen/render and extraction. Run native font selection workflows and project quality gates.
