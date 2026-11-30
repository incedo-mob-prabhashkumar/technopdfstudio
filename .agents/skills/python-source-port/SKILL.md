---
name: python-source-port
description: Translate Rust business logic into Python with behavioral parity and tests.
---

Read pinned source and upstream tests. Map structs to dataclasses, enums to enums, traits to protocols, Results to typed exceptions. Preserve invariants and numeric precision where needed. Port tests first, implement small module, run tests and compare outputs. Record discrepancies; do not silently change semantics.

Update docs/STATUS.md and cite concrete files and actual validation results.
