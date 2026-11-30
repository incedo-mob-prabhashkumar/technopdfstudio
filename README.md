# TechnoPDF Studio

TechnoPDF Studio is a native Windows-first PDF desktop application being built in Python 3.12 with PySide6. The project is a source-guided migration of selected PDFCraft behavior; it does not bundle or invoke PDFCraft's Rust executable.

The Day 1 foundation includes source-guided geometry primitives, initial document metadata types, PDF backend protocols, typed application errors, configuration loading, and transport-neutral tool registry interfaces. The desktop viewer and PDF editing operations are scheduled for later milestones and are not available yet.

Ordinary PDF work is intended to remain local and offline. Optional AI features will use user-provided OpenAI or Google Gemini credentials, with OS keyring storage and explicit transfer consent. A local STDIO MCP server is planned.

See [docs/PLAN.md](docs/PLAN.md) for milestone scope and gates, [docs/STATUS.md](docs/STATUS.md) for verified progress, and [licenses/policy.toml](licenses/policy.toml) for dependency and asset review policy. Upstream repositories are stored under `references/` for read-only source analysis and are excluded from distribution builds.
