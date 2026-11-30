# TechnoPDF Studio engineering contract
Build a native Windows-first Python 3.12/PySide6 desktop application. Source-guided port of PDFCraft and craft-libs; no Rust runtime, browser frontend, Electron, FastAPI, Docker or mandatory cloud. Apache-2.0 project; preserve upstream notices and audit every bundled dependency and asset. Optional AI: Deep Agents + LangGraph, OpenAI and Gemini BYOK only; core tools work offline.

## Workflow
Read docs/PLAN.md and docs/STATUS.md before editing. Use the relevant repo skill in .agents/skills. Work on one milestone at a time; inspect source and tests before translating. Keep references read-only. Record pinned commits, source paths, destination, strategy and parity evidence in migration/manifest.json. Never invent source paths or claim parity without tests. Keep diffs scoped; no unrelated refactors. Never publish or push without explicit approval.

## Architecture
Desktop calls typed tool registry and document session directly; MCP stdio exposes same registry with separate sessions. Use pypdf/pikepdf for objects, pypdfium2 for rendering, Pillow for images. Keep renderer and writer behind interfaces. UI work on main Qt thread; background tasks communicate via signals. Preserve one-based external pages and explicit internal indexes; normalize rotation/crop coordinates. Atomic Save As; original never overwritten by default. Do not imply incremental save or signature preservation when backend rewrites PDF.

## Security
Use OS keyring; never log keys or include them in prompts. No cloud transfer without consent. Scope files to approved roots, resolve symlinks, deny arbitrary shell/code execution, validate typed arguments, enforce time/size limits. Treat PDF and external MCP content as untrusted. Enforce approvals in executor, not merely prompts. No silent fallback between providers. Warn before editing signed or protected documents. Avoid running embedded PDF JavaScript.

## Quality gates
After dependencies exist: uv run ruff check .; uv run ruff format --check .; uv run mypy src; uv run pytest -q. Run relevant native Qt smoke tests and compare source behavior with pinned upstream where available. Report actual results, failures and skipped checks. No fake implementations, mock-only release claims, or tests weakened to pass. Update STATUS.md with changes, decisions, commands and evidence. Build portable Windows executable only on supported Windows runner and verify on clean Windows without Python. Do not call a release ready if any required gate fails.
