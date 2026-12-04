"""Loopback-only HTTP adapter over the shared typed session executor."""

import hmac
import io
import ipaddress
import secrets
import shutil
import tempfile
import zipfile
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.datastructures import UploadFile as StarletteUploadFile

from technopdf.errors import DocumentWriteError, InvalidToolArgumentsError, ToolExecutionError
from technopdf.pdf.creation import MAX_IMAGE_BATCH_BYTES, MAX_IMAGE_COUNT, MAX_IMAGE_INPUT_BYTES, inspect_page_content
from technopdf.pdf.export import ImageFormat
from technopdf.pdf.operations import UnsupportedDocumentError, inspect_pdf
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.commands import CreateImagesArguments, SplitRange, build_session_executor
from technopdf.tools.executor import CallerPolicy, ToolExecutor

MAX_UPLOAD_BYTES = 256 * 1024 * 1024
MAX_API_PAGES = 10_000
MAX_API_SESSIONS = 8
MAX_API_EXPORT_BYTES = 256 * 1024 * 1024
MAX_API_IMAGE_FILES = 100
_SESSION_TOOLS = frozenset(
    {
        "page_rotate",
        "page_delete",
        "page_move",
        "page_divide",
        "page_crop",
        "metadata_set",
        "metadata_remove",
        "remove_blank_pages",
        "bookmark_add",
        "annotations_remove",
        "page_insert_blank",
        "page_duplicate",
        "text_add",
        "page_numbers_add",
        "header_footer_add",
        "stamp_add",
        "background_add",
        "invert_colors",
        "pdf_grayscale",
        "pdf_form_fields",
        "pdf_form_fill",
        "pdf_form_create",
        "pdf_compress",
        "watermark_add",
        "shape_add",
        "shape_transform",
        "shape_delete",
        "link_add",
        "sticky_note_add",
        "image_transform_added",
        "image_transform_selected",
        "image_delete_selected",
        "image_rotate_selected",
        "text_edit_added",
        "text_transform_added",
        "text_delete_added",
        "text_style_added",
        "text_replace_source_line",
    }
)
_bearer = HTTPBearer(auto_error=False)


def generate_local_api_token() -> str:
    """Return a cryptographically random bearer token for one local API run."""
    return secrets.token_urlsafe(32)


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expected_revision: int = Field(ge=0)
    arguments: dict[str, Any]
    approved: bool = False


class CreateBlankRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    page_width: float = Field(default=612, ge=3, le=14400)
    page_height: float = Field(default=792, ge=3, le=14400)
    approved: bool = False


class ExpectedDocumentRevision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    document_id: str = Field(min_length=36, max_length=36)
    revision: int = Field(ge=0)


class MergeDocumentsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    document_ids: list[str] = Field(min_length=2, max_length=8)
    expected_revisions: list[ExpectedDocumentRevision] = Field(min_length=2, max_length=8)
    approved: bool = False


class ExtractPagesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expected_revision: int = Field(ge=0)
    page_numbers: list[int] = Field(min_length=1, max_length=10_000)
    approved: bool = False


class SplitDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expected_revision: int = Field(ge=0)
    ranges: list[SplitRange] = Field(min_length=1, max_length=7)
    approved: bool = False


class ExportDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    page_numbers: list[int] = Field(min_length=1, max_length=100)
    image_format: Literal["png", "jpeg", "webp", "bmp", "tiff"] = "png"
    dpi: int = Field(default=150, ge=36, le=600)
    quality: int = Field(default=95, ge=1, le=100)
    approved: bool = False


def create_app(
    *,
    token: str | None = None,
    remote_mode: bool = False,
    allowed_origins: Sequence[str] = (),
    public_host: str | None = None,
    sessions: DocumentSessionManager | None = None,
    executor: ToolExecutor | None = None,
    storage_directory: Path | None = None,
) -> FastAPI:
    """Create the optional local API or an explicitly configured hosted API.

    Remote mode requires a bearer secret, one exact HTTPS browser origin, and
    the expected public API hostname. It is intended for a single-owner demo
    service, not an unauthenticated public or multi-tenant API.
    """
    if token is not None and len(token) < 32:
        raise ValueError("the local API token must contain at least 32 characters")
    normalized_origins = tuple(dict.fromkeys(value.strip().rstrip("/") for value in allowed_origins if value.strip()))
    normalized_host = public_host.strip().lower() if public_host else None
    if remote_mode:
        if token is None:
            raise ValueError("remote mode requires TECHNOPDF_API_TOKEN")
        if not normalized_host or "." not in normalized_host or "/" in normalized_host or ":" in normalized_host:
            raise ValueError("remote mode requires TECHNOPDF_API_HOST as a hostname")
        if not normalized_origins:
            raise ValueError("remote mode requires at least one allowed HTTPS browser origin")
        for value in normalized_origins:
            parsed_origin = urlsplit(value)
            if (
                parsed_origin.scheme != "https"
                or not parsed_origin.hostname
                or parsed_origin.path
                or parsed_origin.query
                or parsed_origin.fragment
                or parsed_origin.username
                or parsed_origin.password
            ):
                raise ValueError("remote browser origins must be exact HTTPS origins without a path")
    manager = sessions or DocumentSessionManager()
    dispatcher = executor or build_session_executor(manager)
    max_upload_bytes = 20 * 1024 * 1024 if remote_mode else MAX_UPLOAD_BYTES
    max_api_pages = 500 if remote_mode else MAX_API_PAGES
    max_api_sessions = 2 if remote_mode else MAX_API_SESSIONS
    max_api_export_bytes = 32 * 1024 * 1024 if remote_mode else MAX_API_EXPORT_BYTES
    max_api_image_files = min(10, MAX_API_IMAGE_FILES) if remote_mode else MAX_API_IMAGE_FILES
    max_image_input_bytes = min(MAX_IMAGE_INPUT_BYTES, max_upload_bytes)
    temp_context: tempfile.TemporaryDirectory[str] | None = None
    if storage_directory is None:
        temp_context = tempfile.TemporaryDirectory(prefix="technopdf-api-")
        root = Path(temp_context.name).resolve(strict=True)
    else:
        root = storage_directory.expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("storage_directory must be an existing directory")
    owners: dict[UUID, str] = {}
    uploads: dict[UUID, Path] = {}
    reserved_slots = 0

    def reserve_session_slot() -> None:
        nonlocal reserved_slots
        if len(owners) + reserved_slots >= max_api_sessions:
            raise HTTPException(status_code=429, detail={"code": "session_limit_reached"})
        reserved_slots += 1

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            for document_id in tuple(owners):
                with suppress(DocumentWriteError):
                    manager.close(document_id)
            owners.clear()
            for source in uploads.values():
                source.unlink(missing_ok=True)
            uploads.clear()
            if temp_context is not None:
                temp_context.cleanup()

    app = FastAPI(
        title="TechnoPDF API" if remote_mode else "TechnoPDF local API",
        version="1",
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    app.state.sessions = manager
    app.state.executor = dispatcher
    app.state.storage_directory = root
    if remote_mode:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(normalized_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Content-Disposition"],
        )
    else:
        app.add_middleware(
            CORSMiddleware,
            allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?",
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Content-Disposition"],
        )

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        detail: object = exc.detail
        code = "request_rejected"
        message = "The request could not be completed."
        if isinstance(detail, dict):
            candidate = detail.get("code")
            if isinstance(candidate, str):
                code = candidate
            explanation = detail.get("message")
            if isinstance(explanation, str) and explanation:
                message = explanation[:240]
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "request_id": str(uuid4()),
                }
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_arguments",
                    "message": "Request fields did not match the API contract.",
                    "request_id": str(uuid4()),
                    "fields": [
                        {"location": list(item.get("loc", ())), "type": item.get("type", "invalid")}
                        for item in _exc.errors()
                    ],
                }
            },
        )

    async def authenticate(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> str:
        if token is None:
            origin = request.headers.get("origin")
            parsed = urlsplit(origin) if origin else None
            if (
                parsed is None
                or parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or not _is_loopback_host(parsed.hostname)
            ):
                raise HTTPException(status_code=403, detail={"code": "origin_required"})
            return "local-browser"
        if (
            credentials is None
            or credentials.scheme.lower() != "bearer"
            or not hmac.compare_digest(credentials.credentials.encode(), token.encode())
        ):
            raise HTTPException(
                status_code=401,
                detail={"code": "unauthorized"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        return "hosted-owner" if remote_mode else "local-browser"

    async def check_origin(
        request: Request,
        host: Annotated[str | None, Header()] = None,
        origin: Annotated[str | None, Header()] = None,
    ) -> None:
        if remote_mode:
            parsed_host = urlsplit(f"//{host or ''}").hostname
            if parsed_host is None or parsed_host.lower() != normalized_host:
                raise HTTPException(status_code=403, detail={"code": "host_rejected"})
            if origin is not None and origin.rstrip("/") not in normalized_origins:
                raise HTTPException(status_code=403, detail={"code": "origin_rejected"})
            return
        client_host = request.client.host if request.client is not None else None
        if not client_host or not _is_loopback_host(client_host):
            raise HTTPException(status_code=403, detail={"code": "client_rejected"})
        if not host or not _is_loopback_host(host):
            raise HTTPException(status_code=403, detail={"code": "host_rejected"})
        if origin is not None:
            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or not _is_loopback_host(parsed.hostname):
                raise HTTPException(status_code=403, detail={"code": "origin_rejected"})

    async def owner(
        document_id: UUID,
        caller: Annotated[str, Depends(authenticate)],
    ) -> Any:
        if owners.get(document_id) != caller:
            raise HTTPException(status_code=404, detail={"code": "document_not_found"})
        try:
            return manager.get(document_id)
        except DocumentWriteError as exc:
            raise HTTPException(status_code=404, detail={"code": "document_not_found"}) from exc

    @app.post("/api/v1/documents", dependencies=[Depends(check_origin)])
    async def upload_document(
        request: Request,
        caller: Annotated[str, Depends(authenticate)],
    ) -> dict[str, Any]:
        nonlocal reserved_slots
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/pdf":
            raise HTTPException(status_code=415, detail={"code": "pdf_content_type_required"})
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_upload_bytes:
                    raise HTTPException(status_code=413, detail={"code": "upload_too_large"})
            except ValueError as exc:
                raise HTTPException(status_code=400, detail={"code": "invalid_content_length"}) from exc
        reserve_session_slot()
        identifier = UUID(int=secrets.randbits(128), version=4)
        source = root / f"{identifier.hex}.pdf"
        total = 0
        document_id: UUID | None = None
        try:
            try:
                with source.open("xb") as output:
                    async for chunk in request.stream():
                        total += len(chunk)
                        if total > max_upload_bytes:
                            raise HTTPException(status_code=413, detail={"code": "upload_too_large"})
                        output.write(chunk)
                if total == 0:
                    raise HTTPException(status_code=422, detail={"code": "empty_upload"})
                document_id = manager.open(
                    source,
                    approved_read_roots=(root,),
                    approved_write_roots=(root,),
                    working_directory=root,
                )
                if manager.get(document_id).page_count > max_api_pages:
                    manager.close(document_id)
                    raise HTTPException(status_code=413, detail={"code": "document_too_many_pages"})
            except HTTPException:
                if document_id is not None:
                    with suppress(DocumentWriteError):
                        manager.close(document_id)
                source.unlink(missing_ok=True)
                raise
            except Exception as exc:
                if document_id is not None:
                    with suppress(DocumentWriteError):
                        manager.close(document_id)
                source.unlink(missing_ok=True)
                raise HTTPException(status_code=422, detail={"code": "invalid_document"}) from exc
            owners[document_id] = caller
            uploads[document_id] = source
            session = manager.get(document_id)
            return _document_summary(document_id, session)
        finally:
            reserved_slots -= 1

    @app.post("/api/v1/documents/create", dependencies=[Depends(check_origin)])
    async def create_blank_document(
        body: CreateBlankRequest,
        caller: Annotated[str, Depends(authenticate)],
    ) -> dict[str, Any]:
        nonlocal reserved_slots
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        reserve_session_slot()
        source = root / f"{secrets.token_hex(16)}.pdf"
        arguments = {
            "destination": source,
            "text": "",
            "page_width": body.page_width,
            "page_height": body.page_height,
            "approved_read_roots": (root,),
            "approved_write_roots": (root,),
        }
        approval = dispatcher.issue_approval(
            caller_id=caller,
            tool_name="doc_create_text",
            document_id=None,
            arguments=arguments,
        )
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({"doc_create_text"}),
            allowed_documents=frozenset(),
            can_mutate=True,
            allowed_read_roots=(root,),
            allowed_write_roots=(root,),
        )
        try:
            try:
                dispatcher.execute("doc_create_text", arguments, policy=policy, approval_token=approval.token)
                document_id = manager.open(
                    source,
                    approved_read_roots=(root,),
                    approved_write_roots=(root,),
                    working_directory=root,
                )
            except Exception as exc:
                source.unlink(missing_ok=True)
                raise HTTPException(status_code=422, detail={"code": "document_creation_failed"}) from exc
            owners[document_id] = caller
            uploads[document_id] = source
            return _document_summary(document_id, manager.get(document_id))
        finally:
            reserved_slots -= 1

    @app.post("/api/v1/documents/from-images", dependencies=[Depends(check_origin)])
    async def create_document_from_images(
        request: Request,
        caller: Annotated[str, Depends(authenticate)],
    ) -> dict[str, Any]:
        nonlocal reserved_slots
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type != "multipart/form-data":
            raise HTTPException(status_code=415, detail={"code": "multipart_form_required"})
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_upload_bytes:
                    raise HTTPException(status_code=413, detail={"code": "upload_too_large"})
            except ValueError as exc:
                raise HTTPException(status_code=400, detail={"code": "invalid_content_length"}) from exc
        try:
            form = await request.form(max_files=max_api_image_files, max_fields=8, max_part_size=16 * 1024)
        except Exception as exc:
            raise HTTPException(status_code=400, detail={"code": "invalid_multipart_upload"}) from exc
        allowed_fields = {"images", "approved", "dpi", "page_size", "orientation", "margin", "scale_to_fit"}
        if set(form.keys()) - allowed_fields:
            raise HTTPException(status_code=422, detail={"code": "unexpected_image_conversion_field"})
        if form.get("approved") != "true":
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        files = form.getlist("images")
        if not files or len(files) > min(max_api_image_files, MAX_IMAGE_COUNT):
            raise HTTPException(status_code=422, detail={"code": "invalid_image_count"})
        input_directory: Path | None = None
        destination = root / f"{secrets.token_hex(16)}-images.pdf"
        reserved = False
        opened_id: UUID | None = None
        try:
            normalized: list[tuple[StarletteUploadFile, bytes, str]] = []
            total_bytes = 0
            for upload in files:
                if not isinstance(upload, StarletteUploadFile):
                    raise HTTPException(status_code=422, detail={"code": "invalid_image_file"})
                image_data = await upload.read(max_image_input_bytes + 1)
                if not image_data or len(image_data) > max_image_input_bytes:
                    raise HTTPException(status_code=413, detail={"code": "image_input_too_large"})
                total_bytes += len(image_data)
                if total_bytes > min(MAX_IMAGE_BATCH_BYTES, max_upload_bytes):
                    raise HTTPException(status_code=413, detail={"code": "image_batch_too_large"})
                if image_data.startswith(b"%PDF-"):
                    raise HTTPException(status_code=415, detail={"code": "unsupported_raster_format"})
                try:
                    with Image.open(io.BytesIO(image_data)) as image:
                        extensions = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "BMP": ".bmp", "TIFF": ".tiff"}
                        extension = extensions.get(image.format or "")
                        if extension is None:
                            raise HTTPException(status_code=415, detail={"code": "unsupported_raster_format"})
                        image.verify()
                except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
                    raise HTTPException(status_code=422, detail={"code": "invalid_image"}) from exc
                normalized.append((upload, image_data, extension))

            reserve_session_slot()
            reserved = True
            input_directory = Path(tempfile.mkdtemp(prefix="image-pdf-", dir=root)).resolve(strict=True)
            image_paths: list[Path] = []
            for index, (_upload, image_data, extension) in enumerate(normalized, start=1):
                image_path = input_directory / f"image-{index:03d}{extension}"
                image_path.write_bytes(image_data)
                image_paths.append(image_path)
            values = {
                "approved_read_roots": (root,),
                "approved_write_roots": (root,),
                "image_paths": tuple(image_paths),
                "destination": destination,
                "dpi": form.get("dpi", "150"),
                "page_size": form.get("page_size", "a4"),
                "orientation": form.get("orientation", "auto"),
                "margin": form.get("margin", "36"),
                "scale_to_fit": form.get("scale_to_fit", "true"),
            }
            try:
                arguments = CreateImagesArguments.model_validate(values, strict=False)
            except ValidationError as exc:
                raise HTTPException(status_code=422, detail={"code": "invalid_image_pdf_options"}) from exc
            approval = dispatcher.issue_approval(
                caller_id=caller,
                tool_name="doc_create_images",
                document_id=None,
                arguments=arguments.model_dump(mode="python"),
            )
            policy = CallerPolicy(
                caller_id=caller,
                allowed_tools=frozenset({"doc_create_images"}),
                allowed_documents=frozenset(),
                can_mutate=True,
                allowed_read_roots=(root,),
                allowed_write_roots=(root,),
            )
            dispatcher.execute(
                "doc_create_images", arguments.model_dump(mode="python"), policy=policy, approval_token=approval.token
            )
            opened_id = manager.open(
                destination,
                approved_read_roots=(root,),
                approved_write_roots=(root,),
                working_directory=root,
            )
            if manager.get(opened_id).page_count > max_api_pages:
                manager.close(opened_id)
                opened_id = None
                raise HTTPException(status_code=413, detail={"code": "document_too_many_pages"})
            owners[opened_id] = caller
            uploads[opened_id] = destination
            return _document_summary(opened_id, manager.get(opened_id))
        except HTTPException:
            raise
        except (InvalidToolArgumentsError, ToolExecutionError, DocumentWriteError, OSError, ValueError) as exc:
            raise HTTPException(status_code=422, detail={"code": "image_pdf_creation_failed"}) from exc
        finally:
            for upload in files:
                if isinstance(upload, StarletteUploadFile):
                    await upload.close()
            if input_directory is not None:
                shutil.rmtree(input_directory, ignore_errors=True)
            if opened_id is None:
                destination.unlink(missing_ok=True)
            if reserved:
                reserved_slots -= 1

    @app.get("/api/v1/documents", dependencies=[Depends(check_origin)])
    async def list_documents(caller: Annotated[str, Depends(authenticate)]) -> dict[str, Any]:
        return {
            "documents": [
                _document_summary(item.document_id, manager.get(item.document_id))
                for item in manager.list_sessions()
                if owners.get(item.document_id) == caller
            ]
        }

    @app.post("/api/v1/documents/merge", dependencies=[Depends(check_origin)])
    async def merge_documents(
        body: MergeDocumentsRequest,
        caller: Annotated[str, Depends(authenticate)],
    ) -> dict[str, Any]:
        nonlocal reserved_slots
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        try:
            document_ids = [UUID(value) for value in body.document_ids]
            expected_revisions = {UUID(item.document_id): item.revision for item in body.expected_revisions}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_arguments"}) from exc
        if (
            len(set(document_ids)) != len(document_ids)
            or len(expected_revisions) != len(body.expected_revisions)
            or set(expected_revisions) != set(document_ids)
        ):
            raise HTTPException(status_code=422, detail={"code": "invalid_arguments"})
        source_paths: list[Path] = []
        source_page_count = 0
        for identifier in document_ids:
            if owners.get(identifier) != caller:
                raise HTTPException(status_code=404, detail={"code": "document_not_found"})
            session = manager.get(identifier)
            if session.revision != expected_revisions[identifier]:
                raise HTTPException(status_code=409, detail={"code": "revision_conflict"})
            source_paths.append(session.current_path)
            source_page_count += session.page_count
        if source_page_count > max_api_pages:
            raise HTTPException(status_code=413, detail={"code": "document_too_many_pages"})
        reserve_session_slot()
        destination = root / f"{secrets.token_hex(16)}-merged.pdf"
        arguments = {
            "sources": tuple(source_paths),
            "destination": destination,
            "overwrite": False,
            "approved_read_roots": (root,),
            "approved_write_roots": (root,),
        }
        try:
            approval = dispatcher.issue_approval(
                caller_id=caller,
                tool_name="doc_combine",
                document_id=None,
                arguments=arguments,
            )
            policy = CallerPolicy(
                caller_id=caller,
                allowed_tools=frozenset({"doc_combine"}),
                allowed_documents=frozenset(),
                can_mutate=True,
                allowed_read_roots=(root,),
                allowed_write_roots=(root,),
            )
            dispatcher.execute("doc_combine", arguments, policy=policy, approval_token=approval.token)
            merged_id = manager.open(
                destination,
                approved_read_roots=(root,),
                approved_write_roots=(root,),
                working_directory=root,
            )
            owners[merged_id] = caller
            uploads[merged_id] = destination
            return _document_summary(merged_id, manager.get(merged_id))
        except (ToolExecutionError, DocumentWriteError, OSError, ValueError) as exc:
            if "merged_id" in locals():
                with suppress(DocumentWriteError):
                    manager.close(merged_id)
                owners.pop(merged_id, None)
                uploads.pop(merged_id, None)
            destination.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail={"code": "merge_failed"}) from exc
        finally:
            reserved_slots -= 1

    @app.post("/api/v1/documents/{document_id}/extract", dependencies=[Depends(check_origin)])
    async def extract_pages(
        document_id: UUID,
        body: ExtractPagesRequest,
        caller: Annotated[str, Depends(authenticate)],
    ) -> dict[str, Any]:
        nonlocal reserved_slots
        if owners.get(document_id) != caller:
            raise HTTPException(status_code=404, detail={"code": "document_not_found"})
        source_session = manager.get(document_id)
        if source_session.revision != body.expected_revision:
            raise HTTPException(status_code=409, detail={"code": "revision_conflict"})
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        reserve_session_slot()
        destination = root / f"{secrets.token_hex(16)}-extract.pdf"
        arguments = {
            "source": source_session.current_path,
            "destination": destination,
            "page_numbers": tuple(body.page_numbers),
            "overwrite": False,
            "approved_read_roots": (root,),
            "approved_write_roots": (root,),
        }
        try:
            approval = dispatcher.issue_approval(
                caller_id=caller,
                tool_name="page_extract",
                document_id=None,
                arguments=arguments,
            )
            policy = CallerPolicy(
                caller_id=caller,
                allowed_tools=frozenset({"page_extract"}),
                allowed_documents=frozenset(),
                can_mutate=True,
                allowed_read_roots=(root,),
                allowed_write_roots=(root,),
            )
            dispatcher.execute("page_extract", arguments, policy=policy, approval_token=approval.token)
            extracted_id = manager.open(
                destination,
                approved_read_roots=(root,),
                approved_write_roots=(root,),
                working_directory=root,
            )
            owners[extracted_id] = caller
            uploads[extracted_id] = destination
            return _document_summary(extracted_id, manager.get(extracted_id))
        except (ToolExecutionError, DocumentWriteError, OSError, ValueError) as exc:
            if "extracted_id" in locals():
                with suppress(DocumentWriteError):
                    manager.close(extracted_id)
                owners.pop(extracted_id, None)
                uploads.pop(extracted_id, None)
            destination.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail={"code": "extract_failed"}) from exc
        finally:
            reserved_slots -= 1

    @app.post("/api/v1/documents/{document_id}/split", dependencies=[Depends(check_origin)])
    async def split_document(
        document_id: UUID,
        body: SplitDocumentRequest,
        caller: Annotated[str, Depends(authenticate)],
    ) -> dict[str, Any]:
        nonlocal reserved_slots
        if owners.get(document_id) != caller:
            raise HTTPException(status_code=404, detail={"code": "document_not_found"})
        session = manager.get(document_id)
        if session.revision != body.expected_revision:
            raise HTTPException(status_code=409, detail={"code": "revision_conflict"})
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        if any(item.last_page > session.page_count or item.first_page > item.last_page for item in body.ranges):
            raise HTTPException(status_code=422, detail={"code": "invalid_page_ranges"})
        output_count = len(body.ranges)
        if len(owners) + reserved_slots + output_count > max_api_sessions:
            raise HTTPException(status_code=429, detail={"code": "session_limit_reached"})
        reserved_slots += output_count
        destination = root / f"{secrets.token_hex(16)}-split"
        destination.mkdir()
        arguments = {
            "source": session.current_path,
            "output_directory": destination,
            "ranges": tuple(body.ranges),
            "approved_read_roots": (root,),
            "approved_write_roots": (root,),
        }
        created: list[UUID] = []
        try:
            approval = dispatcher.issue_approval(
                caller_id=caller, tool_name="doc_split", document_id=None, arguments=arguments
            )
            policy = CallerPolicy(
                caller_id=caller,
                allowed_tools=frozenset({"doc_split"}),
                allowed_documents=frozenset(),
                can_mutate=True,
                allowed_read_roots=(root,),
                allowed_write_roots=(root,),
            )
            result = dispatcher.execute("doc_split", arguments, policy=policy, approval_token=approval.token)
            for item in result.content["outputs"]:
                output_path = Path(item["destination"])
                output_id = manager.open(
                    output_path,
                    approved_read_roots=(root,),
                    approved_write_roots=(root,),
                    working_directory=root,
                )
                owners[output_id] = caller
                uploads[output_id] = output_path
                created.append(output_id)
            return {"documents": [_document_summary(identifier, manager.get(identifier)) for identifier in created]}
        except Exception as exc:
            for identifier in created:
                with suppress(DocumentWriteError):
                    manager.close(identifier)
                owners.pop(identifier, None)
                uploads.pop(identifier, None)
            for output_path in destination.glob("*.pdf"):
                output_path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail={"code": "split_failed"}) from exc
        finally:
            reserved_slots -= output_count
            with suppress(OSError):
                destination.rmdir()

    @app.get("/api/v1/documents/{document_id}/search", dependencies=[Depends(check_origin)])
    async def search_document(
        document_id: UUID,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
        query: Annotated[str, Query(min_length=1, max_length=1000)],
        case_sensitive: Annotated[bool, Query()] = False,
    ) -> dict[str, Any]:
        arguments = {
            "source": session.current_path,
            "query": query,
            "case_sensitive": case_sensitive,
            "password": None,
            "approved_read_roots": (root,),
            "approved_write_roots": (),
        }
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({"text_find"}),
            allowed_documents=frozenset(),
            can_mutate=False,
            allowed_read_roots=(root,),
            allowed_write_roots=(),
        )
        try:
            result = dispatcher.execute("text_find", arguments, policy=policy)
        except (ToolExecutionError, InvalidToolArgumentsError) as exc:
            raise HTTPException(status_code=422, detail={"code": "text_search_failed"}) from exc
        return {"document_id": str(document_id), "revision": session.revision, **result.content}

    @app.post("/api/v1/documents/{document_id}/export-text", dependencies=[Depends(check_origin)])
    async def export_document_text(
        document_id: UUID,
        body: ExportDocumentRequest,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
    ) -> StreamingResponse:
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        if len(set(body.page_numbers)) != len(body.page_numbers) or any(
            number > session.page_count for number in body.page_numbers
        ):
            raise HTTPException(status_code=422, detail={"code": "invalid_page_numbers"})
        destination = root / f"{secrets.token_hex(16)}-export.txt"
        arguments = {
            "source": session.current_path,
            "destination": destination,
            "page_numbers": tuple(body.page_numbers),
            "password": None,
            "overwrite": False,
            "approved_read_roots": (root,),
            "approved_write_roots": (root,),
        }
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({"text_export"}),
            allowed_documents=frozenset(),
            can_mutate=True,
            allowed_read_roots=(root,),
            allowed_write_roots=(root,),
        )
        try:
            approval = dispatcher.issue_approval(
                caller_id=caller, tool_name="text_export", document_id=None, arguments=arguments
            )
            dispatcher.execute("text_export", arguments, policy=policy, approval_token=approval.token)
            content = destination.read_bytes()
            if len(content) > max_api_export_bytes:
                raise HTTPException(status_code=413, detail={"code": "export_too_large"})
            return StreamingResponse(
                iter((content,)),
                media_type="text/plain; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="technopdf-text.txt"'},
                background=None,
            )
        except (ToolExecutionError, InvalidToolArgumentsError, OSError, PermissionError) as exc:
            raise HTTPException(status_code=422, detail={"code": "text_export_failed"}) from exc
        finally:
            destination.unlink(missing_ok=True)

    @app.post("/api/v1/documents/{document_id}/export-images", dependencies=[Depends(check_origin)])
    async def export_document_images(
        document_id: UUID,
        body: ExportDocumentRequest,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
    ) -> StreamingResponse:
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        if len(set(body.page_numbers)) != len(body.page_numbers) or any(
            number > session.page_count for number in body.page_numbers
        ):
            raise HTTPException(status_code=422, detail={"code": "invalid_page_numbers"})
        destination = root / f"{secrets.token_hex(16)}-images"
        destination.mkdir()
        arguments = {
            "source": session.current_path,
            "output_directory": destination,
            "page_numbers": tuple(body.page_numbers),
            "image_format": ImageFormat(body.image_format),
            "dpi": body.dpi,
            "quality": body.quality,
            "password": None,
            "approved_read_roots": (root,),
            "approved_write_roots": (root,),
        }
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({"page_export_image"}),
            allowed_documents=frozenset(),
            can_mutate=True,
            allowed_read_roots=(root,),
            allowed_write_roots=(root,),
        )
        try:
            approval = dispatcher.issue_approval(
                caller_id=caller, tool_name="page_export_image", document_id=None, arguments=arguments
            )
            result = dispatcher.execute("page_export_image", arguments, policy=policy, approval_token=approval.token)
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, mode="w", compression=zipfile.ZIP_DEFLATED) as zipped:
                total_bytes = 0
                for item in result.content["outputs"]:
                    image_path = Path(item)
                    total_bytes += image_path.stat().st_size
                    if total_bytes > max_api_export_bytes:
                        raise HTTPException(status_code=413, detail={"code": "export_too_large"})
                    zipped.write(image_path, arcname=image_path.name)
            if archive.tell() > max_api_export_bytes:
                raise HTTPException(status_code=413, detail={"code": "export_too_large"})
            return StreamingResponse(
                iter((archive.getvalue(),)),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="technopdf-pages-{body.image_format}.zip"'},
            )
        except (ToolExecutionError, InvalidToolArgumentsError, OSError, PermissionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail={"code": "image_export_failed"}) from exc
        finally:
            for path in destination.iterdir():
                path.unlink(missing_ok=True)
            with suppress(OSError):
                destination.rmdir()

    @app.get("/api/v1/documents/{document_id}", dependencies=[Depends(check_origin)])
    async def inspect_document(
        document_id: UUID,
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        return _document_summary(document_id, session)

    @app.get("/api/v1/documents/{document_id}/metadata", dependencies=[Depends(check_origin)])
    async def inspect_document_metadata(
        document_id: UUID,
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        try:
            inspection = inspect_pdf(session.current_path, approved_read_roots=(root,))
        except Exception as exc:
            raise HTTPException(status_code=422, detail={"code": "metadata_inspection_failed"}) from exc
        return {
            **_document_summary(document_id, session),
            "title": inspection.title,
            "author": inspection.author,
            "subject": inspection.subject,
            "creator": inspection.creator,
            "producer": inspection.producer,
            "keywords": inspection.keywords,
            "creation_date": inspection.creation_date,
            "modification_date": inspection.modification_date,
            "file_size_bytes": inspection.file_size_bytes,
            "pdf_version": inspection.pdf_version,
            "is_encrypted": inspection.is_encrypted,
            "has_signatures": inspection.has_signatures,
            "pages": [
                {"page_number": number, "width_points": width, "height_points": height, "rotation_degrees": rotation}
                for number, width, height, rotation in inspection.pages
            ],
        }

    @app.get("/api/v1/documents/{document_id}/revision", dependencies=[Depends(check_origin)])
    async def revision(
        document_id: UUID,
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        return {
            "document_id": str(document_id),
            "revision": session.revision,
            "dirty": session.is_modified,
            "can_undo": session.can_undo,
            "can_redo": session.can_redo,
        }

    @app.get("/api/v1/documents/{document_id}/pages/{page_number}/objects", dependencies=[Depends(check_origin)])
    async def page_objects(
        document_id: UUID,
        page_number: int,
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        try:
            inventory = inspect_page_content(session.current_path, page_number)
        except Exception as exc:
            raise HTTPException(status_code=422, detail={"code": "page_inspection_failed"}) from exc
        return {
            "document_id": str(document_id),
            "revision": session.revision,
            "page_number": inventory.page_number,
            "rotation_degrees": inventory.rotation_degrees,
            "crop_box": inventory.crop_box,
            "objects": [
                {
                    "handle": obj.handle,
                    "kind": obj.kind,
                    "text": obj.text,
                    "bounds": obj.bounds,
                    "resource_name": obj.resource_name,
                    "font_name": obj.font_name,
                    "font_size": obj.font_size,
                    "editable": obj.editable,
                    "limitation": obj.limitation,
                }
                for obj in inventory.objects
            ],
        }

    @app.post("/api/v1/documents/{document_id}/pages/{page_number}/images", dependencies=[Depends(check_origin)])
    async def add_image_to_document(
        document_id: UUID,
        page_number: int,
        request: Request,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
        expected_revision: Annotated[int, Query(ge=0)],
        x: Annotated[float, Query(ge=0, le=14400)],
        y: Annotated[float, Query(ge=0, le=14400)],
        width: Annotated[float | None, Query(gt=0, le=14400)] = None,
        height: Annotated[float | None, Query(gt=0, le=14400)] = None,
        approved: Annotated[bool, Query()] = False,
    ) -> dict[str, Any]:
        if page_number < 1 or page_number > session.page_count:
            raise HTTPException(status_code=422, detail={"code": "invalid_page_number"})
        if session.revision != expected_revision:
            raise HTTPException(status_code=409, detail={"code": "revision_conflict"})
        if not approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
        if content_type not in {"image/png", "image/jpeg", "image/webp", "image/bmp", "image/tiff"}:
            raise HTTPException(status_code=415, detail={"code": "unsupported_raster_format"})
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_image_input_bytes:
                    raise HTTPException(status_code=413, detail={"code": "image_too_large"})
            except ValueError as exc:
                raise HTTPException(status_code=400, detail={"code": "invalid_content_length"}) from exc
        image_data = bytearray()
        async for chunk in request.stream():
            image_data.extend(chunk)
            if len(image_data) > max_image_input_bytes:
                raise HTTPException(status_code=413, detail={"code": "image_too_large"})
        if not image_data:
            raise HTTPException(status_code=422, detail={"code": "empty_image"})
        arguments = {
            "document_id": document_id,
            "expected_revision": expected_revision,
            "page_number": page_number,
            "image_data": bytes(image_data),
            "x": x,
            "y": y,
            "width": width,
            "height": height,
        }
        approval = dispatcher.issue_approval(
            caller_id=caller,
            tool_name="image_add",
            document_id=document_id,
            arguments=arguments,
        )
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({"image_add"}),
            allowed_documents=frozenset({document_id}),
            can_mutate=True,
            allowed_read_roots=(root,),
            allowed_write_roots=(root,),
        )
        try:
            result = dispatcher.execute(
                "image_add",
                arguments,
                policy=policy,
                document_id=document_id,
                approval_token=approval.token,
            )
        except InvalidToolArgumentsError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_image_arguments"}) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail={"code": "image_add_denied"}) from exc
        except ToolExecutionError as exc:
            if isinstance(exc.__cause__, DocumentWriteError) and "revision is stale" in str(exc.__cause__):
                raise HTTPException(status_code=409, detail={"code": "revision_conflict"}) from exc
            raise HTTPException(status_code=422, detail={"code": "image_add_failed"}) from exc
        return {"result": result.content, **_document_summary(document_id, session)}

    @app.get("/api/v1/tools", dependencies=[Depends(check_origin), Depends(authenticate)])
    async def tools_list(_caller: Annotated[str, Depends(authenticate)]) -> dict[str, Any]:
        return {
            "tools": [
                {
                    "name": spec.name,
                    "title": spec.title,
                    "description": spec.description,
                    "arguments_schema": _web_argument_schema(spec.input_schema),
                    "read_only": spec.read_only,
                    "requires_approval": spec.destructive,
                }
                for spec in dispatcher.registry.list_tools()
                if spec.name in _SESSION_TOOLS
            ]
        }

    @app.post("/api/v1/documents/{document_id}/commands/{name}", dependencies=[Depends(check_origin)])
    async def execute_command(
        document_id: UUID,
        name: str,
        body: CommandRequest,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        if name not in _SESSION_TOOLS or name not in {spec.name for spec in dispatcher.registry.list_tools()}:
            raise HTTPException(status_code=404, detail={"code": "command_not_found"})
        if {"document_id", "expected_revision"} & body.arguments.keys():
            raise HTTPException(status_code=422, detail={"code": "reserved_argument"})
        spec = next(spec for spec in dispatcher.registry.list_tools() if spec.name == name)
        arguments = {
            "document_id": document_id,
            "expected_revision": body.expected_revision,
            **body.arguments,
        }
        approval_token = None
        if spec.destructive:
            if not body.approved:
                raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
            approval_token = dispatcher.issue_approval(
                caller_id=caller,
                tool_name=name,
                document_id=document_id,
                arguments=arguments,
            ).token
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({name}),
            allowed_documents=frozenset({document_id}),
            can_mutate=True,
            allowed_read_roots=(root,),
            allowed_write_roots=(root,),
        )
        try:
            result = dispatcher.execute(
                name,
                arguments,
                policy=policy,
                document_id=document_id,
                approval_token=approval_token,
            )
        except InvalidToolArgumentsError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_arguments"}) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail={"code": "command_denied"}) from exc
        except ToolExecutionError as exc:
            if isinstance(exc.__cause__, DocumentWriteError) and "revision is stale" in str(exc.__cause__):
                raise HTTPException(status_code=409, detail={"code": "revision_conflict"}) from exc
            detail = {"code": "command_failed"}
            if isinstance(exc.__cause__, UnsupportedDocumentError):
                detail["message"] = str(exc.__cause__)[:240]
            raise HTTPException(status_code=422, detail=detail) from exc
        return {"result": result.content, **_document_summary(document_id, session)}

    @app.post("/api/v1/documents/{document_id}/undo", dependencies=[Depends(check_origin)])
    async def undo(
        document_id: UUID,
        body: CommandRequest,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        if body.arguments:
            raise HTTPException(status_code=422, detail={"code": "invalid_arguments"})
        return await _history(dispatcher, document_id, body, caller, session, "doc_undo", root)

    @app.post("/api/v1/documents/{document_id}/redo", dependencies=[Depends(check_origin)])
    async def redo(
        document_id: UUID,
        body: CommandRequest,
        caller: Annotated[str, Depends(authenticate)],
        session: Annotated[Any, Depends(owner)],
    ) -> dict[str, Any]:
        if body.arguments:
            raise HTTPException(status_code=422, detail={"code": "invalid_arguments"})
        return await _history(dispatcher, document_id, body, caller, session, "doc_redo", root)

    @app.get("/api/v1/documents/{document_id}/download", dependencies=[Depends(check_origin)])
    async def download(
        document_id: UUID,
        _session: Annotated[Any, Depends(owner)],
    ) -> StreamingResponse:
        path = manager.get(document_id).current_path

        async def chunks() -> AsyncIterator[bytes]:
            with path.open("rb") as stream:
                while chunk := stream.read(1024 * 1024):
                    yield chunk

        return StreamingResponse(
            chunks(),
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=technopdf.pdf"},
        )

    @app.delete("/api/v1/documents/{document_id}", dependencies=[Depends(check_origin)])
    async def close_document(
        document_id: UUID,
        body: CommandRequest,
        caller: Annotated[str, Depends(authenticate)],
        _session: Annotated[Any, Depends(owner)],
    ) -> dict[str, bool]:
        if body.arguments:
            raise HTTPException(status_code=422, detail={"code": "invalid_arguments"})
        if not body.approved:
            raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
        arguments = {"document_id": document_id, "expected_revision": body.expected_revision}
        approval = dispatcher.issue_approval(
            caller_id=caller,
            tool_name="doc_close",
            document_id=document_id,
            arguments=arguments,
        )
        policy = CallerPolicy(
            caller_id=caller,
            allowed_tools=frozenset({"doc_close"}),
            allowed_documents=frozenset({document_id}),
            can_mutate=True,
            allowed_read_roots=(root,),
            allowed_write_roots=(root,),
        )
        try:
            dispatcher.execute(
                "doc_close",
                arguments,
                policy=policy,
                document_id=document_id,
                approval_token=approval.token,
            )
        except ToolExecutionError as exc:
            if isinstance(exc.__cause__, DocumentWriteError) and "revision is stale" in str(exc.__cause__):
                raise HTTPException(status_code=409, detail={"code": "revision_conflict"}) from exc
            raise HTTPException(status_code=422, detail={"code": "close_failed"}) from exc
        owners.pop(document_id, None)
        source = uploads.pop(document_id, None)
        if source is not None:
            source.unlink(missing_ok=True)
        return {"closed": True}

    return app


async def _history(
    executor: ToolExecutor,
    document_id: UUID,
    body: CommandRequest,
    caller: str,
    session: Any,
    name: str,
    root: Path,
) -> dict[str, Any]:
    if not body.approved:
        raise HTTPException(status_code=409, detail={"code": "confirmation_required"})
    arguments = {"document_id": document_id, "expected_revision": body.expected_revision}
    approval = executor.issue_approval(
        caller_id=caller,
        tool_name=name,
        document_id=document_id,
        arguments=arguments,
    )
    policy = CallerPolicy(
        caller_id=caller,
        allowed_tools=frozenset({name}),
        allowed_documents=frozenset({document_id}),
        can_mutate=True,
        allowed_read_roots=(root,),
        allowed_write_roots=(root,),
    )
    try:
        result = executor.execute(
            name,
            arguments,
            policy=policy,
            document_id=document_id,
            approval_token=approval.token,
        )
    except ToolExecutionError as exc:
        if isinstance(exc.__cause__, DocumentWriteError) and "revision is stale" in str(exc.__cause__):
            raise HTTPException(status_code=409, detail={"code": "revision_conflict"}) from exc
        raise HTTPException(status_code=422, detail={"code": "history_operation_failed"}) from exc
    return {"result": result.content, **_document_summary(document_id, session)}


def _document_summary(document_id: UUID, session: Any) -> dict[str, Any]:
    return {
        "document_id": str(document_id),
        "revision": session.revision,
        "page_count": session.page_count,
        "dirty": session.is_modified,
    }


def _web_argument_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Remove server-owned document and revision fields from a web tool schema."""
    result = dict(schema)
    properties = schema.get("properties", {})
    if isinstance(properties, dict):
        result["properties"] = {
            key: value for key, value in properties.items() if key not in {"document_id", "expected_revision"}
        }
    required = schema.get("required", [])
    if isinstance(required, list):
        result["required"] = [key for key in required if key not in {"document_id", "expected_revision"}]
    return result


def _is_loopback_host(host: str) -> bool:
    hostname = host.rsplit(":", 1)[0].strip("[]").lower() if not host.startswith("[") else host[1 : host.find("]")]
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False
