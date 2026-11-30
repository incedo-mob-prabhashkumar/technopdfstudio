# TechnoPDF Studio

TechnoPDF Studio is a native Windows-first PDF viewer and editor built with Python 3.12, PySide6, and local PDF libraries. Ordinary PDF work is designed to run offline. The project is a source-guided migration of selected PDFCraft and craft-libs behavior; it does not bundle or invoke their Rust runtime.

## Current implementation

- Open and render PDFs, navigate pages, zoom, and use document tabs.
- Rotate, delete, reorder, merge, split, and extract pages; search and export text or page images.
- Create blank PDFs and PDFs from plain text or PNG/JPEG images; insert and duplicate pages.
- Add text and images, edit TechnoPDF-added text, and perform constrained edits to supported source-authored text and isolated image draws.
- Save changes to a separate output by default, with session history and undo/redo for supported operations.

PDF content editing intentionally has a limited support matrix. For example, source-authored text replacement currently requires an isolated WinAnsi line with preserved measured width, and image editing is limited to supported isolated raster draws. See the audit and feature inventory for exact support and refusal cases. Annotations, forms, signing, redaction, conversion breadth, packaging, and other later roadmap phases are not complete; this is not a release-ready claim.

## Development

See [docs/PLAN.md](docs/PLAN.md) for the phased roadmap, [docs/STATUS.md](docs/STATUS.md) for milestone status, [docs/IMPLEMENTED_FEATURE_AUDIT.md](docs/IMPLEMENTED_FEATURE_AUDIT.md) for feature-level verification, and [docs/FEATURE_INVENTORY.md](docs/FEATURE_INVENTORY.md) for source comparisons. Run the required checks with `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and `uv run pytest -q` after dependencies are installed.

The `references/` directory is for read-only upstream analysis and is excluded from source distributions. Upstream notices and dependency review records are in `licenses/`.

Deep Agents/OpenAI-Gemini BYOK and MCP are suspended and are not part of the active editor roadmap unless separately authorized.
