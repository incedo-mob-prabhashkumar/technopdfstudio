# Proposed Versioned API Contracts

**Status:** local API implementation in progress. Implemented routes follow the principles below; unsupported deployment modes and unfinished gates remain listed in `WEB_IMPLEMENTATION_PLAN.md`.

## Contract principles

- Base path `/api/v1`; JSON for metadata/commands and a streamed `application/pdf` body for upload.
- Client-visible document IDs are opaque random identifiers. Never return a server path.
- Every mutation includes `expected_revision`; the server checks it against the owned session before dispatch.
- `GET /api/v1/tools` returns `arguments_schema` with server-owned document and revision fields removed. The request envelope carries `expected_revision` separately.
- Command payloads derive from the existing strict Pydantic argument models. Keep `extra="forbid"`, strict scalar validation, field bounds, and typed command names.
- Errors use a stable envelope: `{ "error": { "code": "...", "message": "...", "request_id": "..." } }`. Do not return tracebacks, local paths, PDF bytes, or secrets in errors.
- The API allowlist is explicit. No endpoint accepts Python names, arbitrary filesystem paths, shell text, or arbitrary internal handlers.

## Endpoint proposal

| Method and path | Purpose | Contract notes |
|---|---|---|
| `POST /api/v1/documents` | Upload/open a PDF | Streamed bytes; 256 MiB limit; server-generated storage name; returns opaque id and initial revision |
| `POST /api/v1/documents/create` | Create a blank PDF session | Page dimensions use the existing typed text-PDF creation command with empty content; explicit confirmation required |
| `POST /api/v1/documents/merge` | Merge owned sessions into a new session | 2–8 opaque document IDs and expected revisions; server resolves only owned current session paths; explicit confirmation; 10,000 page aggregate limit; originals remain open |
| `POST /api/v1/documents/{id}/extract` | Extract selected pages to a new session | One-based page numbers and expected source revision; output path is server-generated; explicit confirmation; source session remains unchanged |
| `GET /api/v1/documents` | List caller's sessions | Returns caller-owned ids, display metadata, revision and dirty state only |
| `GET /api/v1/documents/{id}` | Inspect session | Owner check on every request; no host filesystem paths |
| `GET /api/v1/documents/{id}/revision` | Get revision/history summary | Returns current revision and bounded undo/redo availability |
| `GET /api/v1/documents/{id}/pages/{page}/objects` | Read page objects and supported bounds | One-based page number; read-only; output must mark unsupported objects and editability clearly |
| `GET /api/v1/tools` | Discover web-allowed typed commands | Return schemas and descriptions from the shared registry, filtered by the web allowlist |
| `POST /api/v1/documents/{id}/commands/{name}` | Execute one allowlisted command | Body contains `expected_revision` and typed arguments; response contains result, new revision and dirty state |
| `POST /api/v1/documents/{id}/undo` / `redo` | History operations | Revision-checked and owner-scoped; return the resulting revision |
| `GET /api/v1/documents/{id}/download` | Download the saved/exported artifact | Streaming bytes or short-lived opaque download token; never a path |
| `DELETE /api/v1/documents/{id}` | Close and clean a session | Owner-scoped, includes expected revision and explicit one-use executor approval; temporary files removed safely |

## Revision and error behavior

- Stale revisions return `409 revision_conflict` with the actual current revision, never execute the mutation.
- Invalid Pydantic input returns `422 invalid_arguments` without echoing sensitive values.
- Missing or non-owned document IDs return the same non-enumerating response.
- Unsupported edit geometry returns a structured `422 unsupported_structure` and leaves the session revision unchanged.
- Approval-required destructive operations remain executor-enforced; API/UI confirmation alone is insufficient.
- Upload limit, page-count limit, decode limits and operation deadlines must be configured centrally and surfaced as typed errors.

The implemented local subset is documented in `WEB_IMPLEMENTATION_PLAN.md`. Image-byte commands remain hidden until a bounded binary upload route is added. TypeScript generation and schema drift checks remain pending.
