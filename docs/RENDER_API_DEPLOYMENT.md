# Render API deployment preparation

Status: deployment validation in progress. The full Windows suite passed (228 tests), including an actual subprocess create/download flow; Angular builds with existing bundle warnings. Linux resource-limit verification runs in the Hosted API validation workflow before deployment.

The gateway authenticates requests before reading uploads and forwards bounded messages to one disposable PDF worker. The worker has no deployment secrets in its environment. Linux enforces 384 MiB address space, 64 MiB per file and 120 cumulative CPU seconds; the gateway enforces a 30-second worker-response deadline, serial processing, 20 MiB requests, 1 MiB JSON commands, 32 MiB output and 128 MiB working storage checked after each operation. Timeout/crash/resource exhaustion resets the worker and its documents. The worker is a separate process, not a full OS sandbox against native-code compromise. This is a private single-owner demo, not a public multi-tenant service.

| Render field | Value |
|---|---|
| Service type | Web Service |
| Name | technopdfstudio-api |
| Runtime | Python |
| Branch | main |
| Root Directory | Leave empty |
| Build Command | `pip install uv && uv sync --frozen --extra web --no-dev` |
| Start Command | `uv run technopdf-local-api --remote` |
| Instance | Free |

Required environment variables: `TECHNOPDF_API_TOKEN` (a generated private secret, never embedded in the frontend), `TECHNOPDF_API_HOST` (the actual service hostname), and `TECHNOPDF_ALLOWED_ORIGINS=https://technopdfstudio-preview.onrender.com`. Render supplies `PORT`.

The frontend targets `https://technopdfstudio-api.onrender.com`; the service is pending provisioning. It asks for the secret in a password field and keeps it only in component memory. Uploads require consent. Holders of the same secret share that owner's sessions. Temporary documents are lost on service restart/sleep. Never put the secret into the static build, repository, or URL.
