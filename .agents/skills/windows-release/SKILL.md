---
name: windows-release
description: Build and validate native portable Windows distribution and release artifacts.
---

Run all quality gates, verify licenses and build on Windows with PyInstaller. Smoke-test on clean Windows without Python: offline open/merge/save, no key, invalid key, MCP stdio. Verify both live providers only with consent. Produce artifact checksums, notes and known limitations. Never publish without approval.

Update docs/STATUS.md and cite concrete files and actual validation results.
