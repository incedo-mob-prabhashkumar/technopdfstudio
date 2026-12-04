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

## Optional local browser edition

The Angular browser shell is separate from the native desktop. From the project root, install the local API extra and start the loopback-only API:

```powershell
uv sync --extra web
technopdf-local-api
```

The API binds only to `127.0.0.1` and prints a random per-run token once. In a second terminal, run the web client:

```powershell
cd web
npm ci
npm start
```

Open `http://127.0.0.1:4200` and enter the loopback URL and token. The current web slice supports opening, listing, creating and closing local sessions, and downloading PDFs. The placeholder clearly states that page rendering is not implemented yet; PDF.js is planned next. The API rejects non-loopback clients, hosts and origins, and is not suitable for reverse proxies, self-hosting or remote deployment.

Deep Agents/OpenAI-Gemini BYOK and MCP are suspended and are not part of the active editor roadmap unless separately authorized.

## MVP boundary

The MVP is the offline native viewer, page organization, blank/text/image creation, insertion of text/images, undo/redo, safe Save As, and the explicitly supported content edits above. Content edits must stay within the documented per-object support matrix and refuse unsupported PDFs without changing the session. Annotations, forms, signatures, redaction, OCR, Office conversion, AI/MCP, and general-purpose text styling are outside the MVP. The MVP is still in progress until P3's native editing workflow and output verification gate is met; see `docs/STATUS.md`.
