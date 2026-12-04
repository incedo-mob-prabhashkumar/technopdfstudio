# TechnoPDF Studio

TechnoPDF Studio is a Windows-first PDF editor built with Python 3.12, PySide6 and local PDF libraries. The native desktop works offline without a server. An optional Angular/PDF.js browser client uses a loopback FastAPI adapter over the same Python engine.

The project ports selected PDFCraft and craft-libs behavior from pinned source revisions. Upstream references are read-only; no Rust runtime, Electron, commercial PDF SDK, or required cloud service is used.

## Current status

The native roadmap is still in progress; see [docs/PLAN.md](docs/PLAN.md) and [docs/STATUS.md](docs/STATUS.md). The browser edition currently exposes 47 actions against PDFCraft's 132-entry configured catalogue. Many are partial, and some remain missing. It is not a complete PDFCraft clone or a release-ready service. See the [web parity inventory](docs/WEB_FEATURE_PARITY.md) for the actual support boundary and evidence.

Implemented browser workflows include PDF.js viewing and page layouts, local session creation/open/download, supported page operations, text/image/shape/link editing, sticky notes, selected conversions, metadata, and supported form operations. Unsupported structures are refused by the local engine; each feature's limits are documented in the parity inventory.

## Run the optional web edition

From the repository root, install the local API dependencies and start the API:

```powershell
uv sync --extra web
uv run technopdf-local-api --port 8817
```

In a second terminal, start Angular:

```powershell
cd web
npm ci
npm start
```

Open [http://127.0.0.1:4200/](http://127.0.0.1:4200/). The Studio connects to `http://127.0.0.1:8817` and needs no token in the default local mode. It requires a loopback browser origin and loopback host/peer. An explicitly configured bearer token is optional; remote access and reverse proxies are unsupported.

To smoke-test a basic edit, create a blank PDF, choose **Edit**, add a sticky note, then download and reopen the PDF. Notes use page-point coordinates measured from the lower-left corner. The API process must be restarted after pulling code changes; an older process may return `command_not_found` for newer commands. The reference PDFCraft instance mentioned in the parity work runs separately, typically at port 3000.

## Development checks

After dependencies are installed, run:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q
cd web
npm run build
```

Report each command's real result. A production web build does not establish full feature parity, native Windows release readiness, or successful browser/API workflows.

## Engineering references

- [AGENTS.md](AGENTS.md) — repository engineering contract and workflow.
- [docs/WEB_IMPLEMENTATION_PLAN.md](docs/WEB_IMPLEMENTATION_PLAN.md) — staged browser implementation plan.
- [docs/WEB_FEATURE_PARITY.md](docs/WEB_FEATURE_PARITY.md) — configured reference catalogue and TechnoPDF web support evidence.
- [docs/IMPLEMENTED_FEATURE_AUDIT.md](docs/IMPLEMENTED_FEATURE_AUDIT.md) — native feature support and refusal matrix.
- [docs/CODEX_EVIDENCE_PACK.md](docs/CODEX_EVIDENCE_PACK.md) — lifecycle evidence, model-use limits and supplied scoring rubric.
- `.agents/skills/web-feature-parity/SKILL.md` — workflow for source-guided web parity work.

An authenticated hosted API deployment is being validated separately; see [Render configuration and limits](docs/RENDER_API_DEPLOYMENT.md). Its gateway uses a separate bounded PDF worker. Local mode remains token-free.

Deep Agents, BYOK, and MCP remain suspended during core editor delivery.
