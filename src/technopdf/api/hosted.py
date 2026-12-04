"""Authenticated gateway with a bounded, disposable PDF worker process."""

from __future__ import annotations

import asyncio
import base64
import hmac
import json
import multiprocessing
import os
import secrets
import sys
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.types import Message

MAX_BODY = 20 * 1024 * 1024
MAX_RESULT = 32 * 1024 * 1024
MAX_WIRE = 46 * 1024 * 1024
MAX_DISK = 128 * 1024 * 1024
WORK_SECONDS = 30


def _worker_main(pipe: Connection, root: str, host: str, origin: str, enforce_limits: bool) -> None:
    # Credentials remain in the gateway. The worker receives only an internal key.
    os.environ.clear()
    os.environ["TMPDIR"] = root
    os.chdir(root)
    if enforce_limits and sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024 * 1024, 64 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    from technopdf.api.app import create_app

    internal_key = secrets.token_urlsafe(32)
    app = create_app(
        token=internal_key,
        remote_mode=True,
        public_host=host,
        allowed_origins=(origin,),
        storage_directory=Path(root),
    )

    async def serve() -> None:
        async with app.router.lifespan_context(app):
            while True:
                try:
                    payload = json.loads(pipe.recv_bytes(MAX_WIRE))
                except EOFError:
                    return
                body = base64.b64decode(payload["body"], validate=True)
                delivered = False
                response_body = bytearray()
                status = 500
                response_headers: dict[str, str] = {}

                async def receive(body: bytes = body) -> dict[str, Any]:
                    nonlocal delivered
                    if not delivered:
                        delivered = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    # StreamingResponse listens for disconnect concurrently.
                    await asyncio.Event().wait()
                    return {"type": "http.disconnect"}

                async def send(
                    message: Message,
                    response_headers: dict[str, str] = response_headers,
                    response_body: bytearray = response_body,
                ) -> None:
                    nonlocal status
                    if message["type"] == "http.response.start":
                        status = message["status"]
                        for key, value in message.get("headers", []):
                            name = key.decode("latin-1").lower()
                            if name in {"content-type", "content-disposition"}:
                                response_headers[name] = value.decode("latin-1")
                    elif message["type"] == "http.response.body":
                        response_body.extend(message.get("body", b""))
                        if len(response_body) > MAX_RESULT:
                            raise ValueError("worker output limit")

                headers = [(b"host", host.encode()), (b"authorization", f"Bearer {internal_key}".encode())]
                if payload.get("content_type"):
                    headers.append((b"content-type", payload["content_type"].encode("latin-1")))
                headers.append((b"content-length", str(len(body)).encode()))
                scope = {
                    "type": "http",
                    "asgi": {"version": "3.0", "spec_version": "2.3"},
                    "http_version": "1.1",
                    "method": payload["method"],
                    "scheme": "https",
                    "path": payload["path"],
                    "raw_path": payload["path"].encode(),
                    "query_string": payload["query"].encode("ascii"),
                    "root_path": "",
                    "headers": headers,
                    "client": ("127.0.0.1", 1),
                    "server": (host, 443),
                }
                await app(scope, receive, send)
                if sum(p.stat().st_size for p in Path(root).rglob("*") if p.is_file()) > MAX_DISK:
                    raise ValueError("worker disk limit")
                pipe.send_bytes(
                    json.dumps(
                        {
                            "status": status,
                            "headers": response_headers,
                            "body": base64.b64encode(response_body).decode("ascii"),
                        }
                    ).encode()
                )

    try:
        asyncio.run(serve())
    except Exception:
        # Report a worker reset through the gateway without logging PDF data.
        return
    finally:
        pipe.close()


class PdfWorker:
    def __init__(self, host: str, origin: str, enforce_limits: bool) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="technopdf-hosted-")
        ctx = multiprocessing.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(
            target=_worker_main,
            args=(child, self.directory.name, host, origin, enforce_limits),
            daemon=True,
        )
        self.process.start()
        child.close()

    def request(self, payload: dict[str, str]) -> dict[str, Any]:
        self.pipe.send_bytes(json.dumps(payload).encode())
        if not self.pipe.poll(WORK_SECONDS):
            raise TimeoutError("PDF worker timed out")
        result: dict[str, Any] = json.loads(self.pipe.recv_bytes(MAX_WIRE))
        return result

    def close(self) -> None:
        if self.process.is_alive():
            self.process.terminate()
        self.process.join(timeout=2)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(timeout=2)
        self.pipe.close()
        self.directory.cleanup()


def create_hosted_app(token: str, host: str, origin: str, *, enforce_limits: bool = True) -> FastAPI:
    if enforce_limits and sys.platform != "linux":
        raise ValueError("Hosted deployment requires Linux resource limits")
    parsed = urlsplit(origin)
    if len(token) < 32 or parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query:
        raise ValueError("A strong token and exact HTTPS origin are required")
    if parsed.username or parsed.password or parsed.fragment or not host or any(c in host for c in "/:@ "):
        raise ValueError("Invalid hosted origin or public host")
    worker: PdfWorker | None = None
    lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        if worker is not None:
            worker.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition"],
    )

    @app.get("/healthz")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.api_route("/api/v1/{path:path}", methods=["GET", "POST", "DELETE"])
    async def forward(request: Request, path: str) -> Response:
        nonlocal worker

        def error(status: int, code: str) -> JSONResponse:
            return JSONResponse({"error": {"code": code}}, status_code=status)

        if not hmac.compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {token}".encode()):
            return error(401, "unauthorized")
        if request.url.hostname != host or request.headers.get("origin", origin) != origin:
            return error(403, "origin_or_host_rejected")
        if lock.locked():
            return error(429, "worker_busy")
        async with lock:
            body = bytearray()
            limit = (
                MAX_BODY if request.headers.get("content-type", "").split(";")[0] != "application/json" else 1024 * 1024
            )

            async def read_body() -> None:
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > limit:
                        raise ValueError("body too large")

            try:
                await asyncio.wait_for(read_body(), timeout=30)
            except ValueError:
                return error(413, "upload_too_large")
            except TimeoutError:
                return error(408, "upload_timeout")
            try:
                if worker is None:
                    worker = PdfWorker(host, origin, enforce_limits)
                payload = {
                    "method": request.method,
                    "path": f"/api/v1/{path}",
                    "query": request.url.query,
                    "content_type": request.headers.get("content-type", ""),
                    "body": base64.b64encode(body).decode("ascii"),
                }
                result = await asyncio.wait_for(asyncio.to_thread(worker.request, payload), WORK_SECONDS + 5)
                output = base64.b64decode(result["body"], validate=True)
                if len(output) > MAX_RESULT:
                    raise ValueError("response too large")
                safe_headers = {
                    key: str(value)
                    for key, value in result["headers"].items()
                    if key in {"content-type", "content-disposition"}
                }
                return Response(output, status_code=int(result["status"]), headers=safe_headers)
            except asyncio.CancelledError:
                if worker is not None:
                    worker.close()
                    worker = None
                raise
            except (TimeoutError, EOFError, OSError, ValueError):
                if worker is not None:
                    worker.close()
                    worker = None
                return error(503, "worker_reset_reopen_documents")

    return app
