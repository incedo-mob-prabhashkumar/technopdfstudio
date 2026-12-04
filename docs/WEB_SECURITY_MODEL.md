# Web Security Model

**Status:** local-mode controls below are implemented in the API factory. Remote/self-hosted deployment is not approved.

## Implemented local-mode boundary (2026-12-04)

- `technopdf.api.create_app` is opt-in; the desktop does not start it. Local-browser mode binds to loopback and requires a loopback Origin. Deployments can additionally configure a per-run bearer token; this is not remote authentication.
- Each API instance owns a private session-ID-to-caller map. Document read, mutation, history, download and close routes check ownership; unknown and non-owned IDs share a 404 response.
- Host and Origin hostnames must be `localhost` or a loopback IP. Upload bytes are streamed to server-generated names and limited to 256 MiB. Client paths are not accepted.
- Each API instance allows at most eight active sessions and rejects uploads over 10,000 pages. The ASGI peer address is also checked, so setting a loopback Host header does not admit a direct remote connection.
- Mutations, blank creation and session close use the shared `ToolExecutor`; the API issues one-use approvals only after the caller requests explicit approval. Expected revision is required on edits, history and close operations.
- These controls do not establish remote safety. Worker isolation, operation deadlines, storage-wide quotas, authenticated multi-user identity, and an independent security review are still required before self-hosting. Do not trust a reverse proxy that replaces the ASGI client address.

## Trust boundaries

- Browser file uploads and PDFs are untrusted. Enforce byte limits before buffering and parse with bounded resources.
- The Angular client is untrusted. It cannot select filesystem roots, set owner IDs, select arbitrary internal handlers, or grant itself approval.
- FastAPI is a transport boundary, not the authorization source. Token-configured mode derives one principal from the bearer token; default local-browser mode derives one principal from a required loopback Origin. Both construct executor policies themselves. Remote identity providers and multi-user ownership are not implemented.
- `DocumentSessionManager` currently has process-wide sessions without per-principal ownership. A web-only ownership registry must bind authenticated principal to opaque session ID and enforce that binding on every read, mutation, undo/redo, download and close request.
- Self-hosted mode has a stronger threat model than loopback mode and is disabled until auth, isolation and operations gates pass.

## Required controls

- Default to loopback binding for local mode. Validate `Host`, require and validate `Origin`, use strict CORS, and prevent DNS rebinding. A token can add local protection; unauthenticated mode must never bind beyond loopback.
- Authenticate remote callers; authorize every route and command against principal and document ownership. Do not expose UUID existence through response differences.
- Generate temporary names on the server; keep roots private; never accept server paths from clients. Use per-session directories, resolve links, prevent traversal, and clean up on close, expiry, errors and process shutdown.
- Enforce upload bytes, page count, decoded image pixels, CPU/wall-clock, memory and concurrent-job limits. Use bounded queues and cancellation where the backend supports it.
- Run PDF parsing/inspection for untrusted remote uploads in a restricted worker process before broad self-hosted use. Assess native parser vulnerabilities and isolate OS permissions.
- Validate Pydantic schemas strictly; require `expected_revision` on mutations; fail stale commands with conflict; enforce approval requirements in `ToolExecutor`.
- Never log PDF bytes, extracted text, passwords, or sensitive metadata. Audit caller, command, document pseudonym, outcome, duration and request ID only.
- Do not execute embedded JavaScript or auto-fetch embedded URLs. Do not transmit documents to cloud services.
- Bound downloads to owned sessions and use short-lived opaque tokens if streaming cannot be authorized directly.

## Tests required before release

Cross-user IDOR tests; unauthorized list/read/mutate/undo/download/close; upload size and parser failure cleanup; traversal and symlink checks; origin/host attacks; revision conflicts; concurrent command behavior; command allowlist and approval enforcement; timeout/resource exhaustion; expiry and shutdown cleanup; no sensitive logging. Self-hosted deployment additionally needs an independent security review and operational incident/retention plan.
