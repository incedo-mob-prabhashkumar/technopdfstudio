"""Typed session and local file commands shared by the desktop and dispatchers."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from technopdf.pdf.creation import (
    MAX_IMAGE_INPUT_BYTES,
    add_image_to_page,
    add_text_to_page,
    create_image_pdf,
    create_text_pdf,
    delete_image_by_handle,
    edit_added_text,
    replace_image_by_handle,
    replace_source_text_line,
    rotate_image_by_handle,
    transform_added_image,
    transform_image_by_handle,
)
from technopdf.pdf.export import ImageFormat, export_page_images
from technopdf.pdf.operations import (
    OperationResult,
    PageRange,
    delete_pages,
    duplicate_pages,
    export_pages,
    insert_blank_page,
    merge_pdfs,
    reorder_pages,
    rotate_pages,
    split_pdf,
)
from technopdf.pdf.text import export_text, extract_document_text, find_text
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.executor import CallerPolicy, ToolCommand, ToolExecutor
from technopdf.tools.registry import ToolResult, ToolSpec


class _SessionArguments(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    document_id: UUID
    expected_revision: int = Field(ge=0)


class RotateArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)
    degrees: int = Field(multiple_of=90)


class DeleteArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)


class ReorderArguments(_SessionArguments):
    page_order: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)


class InsertBlankArguments(_SessionArguments):
    at: int = Field(ge=1)
    width: float | None = Field(default=None, ge=3, le=14400)
    height: float | None = Field(default=None, ge=3, le=14400)


class DuplicatePagesArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)
    at: int = Field(ge=1)


class AddTextArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=100_000)
    x: float = Field(ge=-14400, le=14400)
    y: float = Field(ge=-14400, le=14400)
    font_size: float = Field(ge=1, le=200)


class AddImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    image_data: bytes = Field(min_length=1, max_length=MAX_IMAGE_INPUT_BYTES)
    x: float = Field(ge=0, le=14400)
    y: float = Field(ge=0, le=14400)
    width: float | None = Field(default=None, gt=0, le=14400)
    height: float | None = Field(default=None, gt=0, le=14400)


class TransformImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    image_name: str = Field(min_length=7, max_length=64, pattern=r"^TPImage[0-9]*$")
    x: float = Field(ge=0, le=14400)
    y: float = Field(ge=0, le=14400)
    width: float = Field(gt=0, le=14400)
    height: float = Field(gt=0, le=14400)


class TransformSelectedImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    object_handle: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    x: float = Field(ge=0, le=14400)
    y: float = Field(ge=0, le=14400)
    width: float = Field(gt=0, le=14400)
    height: float = Field(gt=0, le=14400)


class DeleteSelectedImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    object_handle: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")


class RotateSelectedImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    object_handle: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    degrees: float = Field(allow_inf_nan=False, ge=-360, le=360)


class ReplaceSelectedImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    object_handle: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    image_data: bytes = Field(min_length=1, max_length=MAX_IMAGE_INPUT_BYTES)


class EditAddedTextArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    text_id: str = Field(min_length=36, max_length=36)
    text: str = Field(min_length=1, max_length=100_000)


class ReplaceSourceTextArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    object_handle: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")
    text: str = Field(min_length=1, max_length=10_000)


class HistoryArguments(_SessionArguments):
    pass


class _FileArguments(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    approved_read_roots: tuple[Path, ...] = Field(min_length=1)
    approved_write_roots: tuple[Path, ...] = ()


class MergeFilesArguments(_FileArguments):
    sources: tuple[Path, ...] = Field(min_length=2, max_length=100)
    destination: Path
    overwrite: bool = False


class SplitRange(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    first_page: int = Field(ge=1)
    last_page: int = Field(ge=1)


class SplitFileArguments(_FileArguments):
    source: Path
    output_directory: Path
    ranges: tuple[SplitRange, ...] | None = None


class ExtractFileArguments(_FileArguments):
    source: Path
    destination: Path
    page_numbers: tuple[Annotated[int, Field(ge=1)], ...] = Field(min_length=1)
    overwrite: bool = False


class TextExtractArguments(_FileArguments):
    source: Path
    page_numbers: tuple[Annotated[int, Field(ge=1)], ...] | None = None
    password: SecretStr | None = None


class TextFindArguments(_FileArguments):
    source: Path
    query: str = Field(min_length=1, max_length=1000)
    case_sensitive: bool = False
    password: SecretStr | None = None


class TextExportArguments(_FileArguments):
    source: Path
    destination: Path
    page_numbers: tuple[Annotated[int, Field(ge=1)], ...] | None = None
    password: SecretStr | None = None
    overwrite: bool = False


class ImageExportArguments(_FileArguments):
    source: Path
    output_directory: Path
    page_numbers: tuple[Annotated[int, Field(ge=1)], ...] = Field(min_length=1, max_length=1000)
    image_format: ImageFormat = ImageFormat.PNG
    dpi: int = Field(default=150, ge=36, le=600)
    password: SecretStr | None = None


class CreateTextArguments(_FileArguments):
    destination: Path
    text: str = Field(max_length=2_000_000)
    page_width: float = Field(default=612, ge=3, le=14400)
    page_height: float = Field(default=792, ge=3, le=14400)
    font_size: float = Field(default=12, ge=1, le=200)
    overwrite: bool = False


class CreateImagesArguments(_FileArguments):
    image_paths: tuple[Path, ...] = Field(min_length=1, max_length=500)
    destination: Path
    dpi: int = Field(default=150, ge=36, le=600)
    overwrite: bool = False


def build_session_executor(sessions: DocumentSessionManager) -> ToolExecutor:
    """Create the shared typed dispatcher for mutations and file operations."""
    executor = ToolExecutor()
    commands: tuple[tuple[str, str, type[_SessionArguments], Callable[..., OperationResult], bool], ...] = (
        ("page_rotate", "Rotate selected pages", RotateArguments, rotate_pages, True),
        ("page_delete", "Delete selected pages", DeleteArguments, delete_pages, True),
        ("page_move", "Reorder pages", ReorderArguments, reorder_pages, True),
        ("page_insert_blank", "Insert blank page", InsertBlankArguments, insert_blank_page, True),
        ("page_duplicate", "Duplicate pages", DuplicatePagesArguments, duplicate_pages, True),
        ("text_add", "Add text to page", AddTextArguments, add_text_to_page, True),
        ("image_add", "Add image to page", AddImageArguments, add_image_to_page, True),
        ("image_transform_added", "Move or resize added image", TransformImageArguments, transform_added_image, True),
        (
            "image_transform_selected",
            "Move or resize selected image",
            TransformSelectedImageArguments,
            transform_image_by_handle,
            True,
        ),
        (
            "image_delete_selected",
            "Delete selected image",
            DeleteSelectedImageArguments,
            delete_image_by_handle,
            True,
        ),
        (
            "image_rotate_selected",
            "Rotate selected image",
            RotateSelectedImageArguments,
            rotate_image_by_handle,
            True,
        ),
        (
            "image_replace_selected",
            "Replace selected image",
            ReplaceSelectedImageArguments,
            replace_image_by_handle,
            True,
        ),
        ("text_edit_added", "Edit added text", EditAddedTextArguments, edit_added_text, True),
        (
            "text_replace_source_line",
            "Replace supported source text line",
            ReplaceSourceTextArguments,
            replace_source_text_line,
            True,
        ),
    )
    for name, title, model, operation, requires_approval in commands:
        model_type = model

        def handler(
            arguments: BaseModel,
            *,
            _model: type[BaseModel] = model_type,
            _operation: Callable[..., OperationResult] = operation,
        ) -> ToolResult:
            data = _model.model_validate(arguments, strict=True)
            values = data.model_dump()
            document_id = values.pop("document_id")
            expected_revision = values.pop("expected_revision")
            session = sessions.get(document_id)
            session.apply(_operation, expected_revision=expected_revision, **values)
            return ToolResult(
                {"document_id": str(document_id), "revision": session.revision, "page_count": session.page_count}
            )

        spec = ToolSpec(
            name=name,
            title=title,
            description=f"{title} in the current document session using one-based page numbers.",
            input_schema=model_type.model_json_schema(),
            read_only=False,
            destructive=requires_approval,
        )
        executor.register(ToolCommand(spec, model_type, handler, requires_approval=requires_approval))

    for name, title, move in (
        ("doc_undo", "Undo last document change", "undo"),
        ("doc_redo", "Redo document change", "redo"),
    ):

        def history_handler(arguments: BaseModel, *, _move: str = move) -> ToolResult:
            data = HistoryArguments.model_validate(arguments, strict=True)
            session = sessions.get(data.document_id)
            getattr(session, _move)(expected_revision=data.expected_revision)
            return ToolResult({"document_id": str(data.document_id), "revision": session.revision})

        executor.register(
            ToolCommand(
                ToolSpec(name, title, title, HistoryArguments.model_json_schema(), False, False),
                HistoryArguments,
                history_handler,
            )
        )

    _register_file_commands(executor)
    return executor


def _register_file_commands(executor: ToolExecutor) -> None:
    """Register file operations behind typed validation and approved-root policy."""

    def register(
        name: str,
        title: str,
        model: type[BaseModel],
        handler: Callable[[BaseModel], ToolResult],
        *,
        read_only: bool,
    ) -> None:
        executor.register(
            ToolCommand(
                ToolSpec(
                    name,
                    title,
                    f"{title} using caller-approved local file roots.",
                    model.model_json_schema(),
                    read_only,
                    not read_only,
                ),
                model,
                handler,
                requires_approval=not read_only,
            )
        )

    def roots(arguments: BaseModel) -> tuple[tuple[Path, ...], tuple[Path, ...]]:
        data = arguments.model_dump()
        return tuple(data["approved_read_roots"]), tuple(data["approved_write_roots"])

    def merge(arguments: BaseModel) -> ToolResult:
        data = MergeFilesArguments.model_validate(arguments, strict=True)
        read_roots, write_roots = roots(data)
        result = merge_pdfs(
            data.sources,
            data.destination,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
            overwrite=data.overwrite,
        )
        return ToolResult({"destination": str(result.destination), "page_count": result.page_count})

    def split(arguments: BaseModel) -> ToolResult:
        data = SplitFileArguments.model_validate(arguments, strict=True)
        read_roots, write_roots = roots(data)
        ranges = (
            None if data.ranges is None else tuple(PageRange(item.first_page, item.last_page) for item in data.ranges)
        )
        results = split_pdf(
            data.source,
            data.output_directory,
            ranges,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
        )
        return ToolResult(
            {"outputs": [{"destination": str(item.destination), "page_count": item.page_count} for item in results]}
        )

    def extract(arguments: BaseModel) -> ToolResult:
        data = ExtractFileArguments.model_validate(arguments, strict=True)
        read_roots, write_roots = roots(data)
        result = export_pages(
            data.source,
            data.destination,
            data.page_numbers,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
            overwrite=data.overwrite,
        )
        return ToolResult({"destination": str(result.destination), "page_count": result.page_count})

    def text_extract(arguments: BaseModel) -> ToolResult:
        data = TextExtractArguments.model_validate(arguments, strict=True)
        read_roots, _ = roots(data)
        password = data.password.get_secret_value() if data.password else None
        pages = extract_document_text(
            data.source,
            approved_read_roots=read_roots,
            page_numbers=data.page_numbers,
            password=password,
        )
        return ToolResult({"pages": [{"page_number": item.page_number, "text": item.text} for item in pages]})

    def text_find(arguments: BaseModel) -> ToolResult:
        data = TextFindArguments.model_validate(arguments, strict=True)
        read_roots, _ = roots(data)
        password = data.password.get_secret_value() if data.password else None
        hits = find_text(
            data.source,
            data.query,
            approved_read_roots=read_roots,
            case_sensitive=data.case_sensitive,
            password=password,
        )
        return ToolResult(
            {
                "hits": [
                    {"page_number": item.page_number, "snippet": item.snippet, "match_count": item.match_count}
                    for item in hits
                ]
            }
        )

    def text_export(arguments: BaseModel) -> ToolResult:
        data = TextExportArguments.model_validate(arguments, strict=True)
        read_roots, write_roots = roots(data)
        password = data.password.get_secret_value() if data.password else None
        output = export_text(
            data.source,
            data.destination,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
            page_numbers=data.page_numbers,
            password=password,
            overwrite=data.overwrite,
        )
        return ToolResult({"destination": str(output)})

    def image_export(arguments: BaseModel) -> ToolResult:
        data = ImageExportArguments.model_validate(arguments, strict=True)
        read_roots, write_roots = roots(data)
        password = data.password.get_secret_value() if data.password else None
        outputs = export_page_images(
            data.source,
            data.output_directory,
            data.page_numbers,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
            image_format=data.image_format,
            dpi=data.dpi,
            password=password,
        )
        return ToolResult({"outputs": [str(path) for path in outputs]})

    def create_text(arguments: BaseModel) -> ToolResult:
        data = CreateTextArguments.model_validate(arguments, strict=True)
        _read_roots, write_roots = roots(data)
        result = create_text_pdf(
            data.destination,
            data.text,
            approved_write_roots=write_roots,
            page_width=data.page_width,
            page_height=data.page_height,
            font_size=data.font_size,
            overwrite=data.overwrite,
        )
        return ToolResult({"destination": str(result.destination), "page_count": result.page_count})

    def create_images(arguments: BaseModel) -> ToolResult:
        data = CreateImagesArguments.model_validate(arguments, strict=True)
        read_roots, write_roots = roots(data)
        result = create_image_pdf(
            data.image_paths,
            data.destination,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
            dpi=data.dpi,
            overwrite=data.overwrite,
        )
        return ToolResult({"destination": str(result.destination), "page_count": result.page_count})

    register("doc_combine", "Merge PDFs", MergeFilesArguments, merge, read_only=False)
    register("doc_split", "Split PDF", SplitFileArguments, split, read_only=False)
    register("page_extract", "Extract pages", ExtractFileArguments, extract, read_only=False)
    register("text_extract", "Extract text", TextExtractArguments, text_extract, read_only=True)
    register("text_find", "Search text", TextFindArguments, text_find, read_only=True)
    register("text_export", "Export text", TextExportArguments, text_export, read_only=False)
    register("page_export_image", "Export page images", ImageExportArguments, image_export, read_only=False)
    register("doc_create_text", "Create PDF from text", CreateTextArguments, create_text, read_only=False)
    register("doc_create_images", "Create PDF from images", CreateImagesArguments, create_images, read_only=False)


def execute_desktop_command(
    executor: ToolExecutor,
    *,
    name: str,
    document_id: UUID,
    revision: int,
    arguments: dict[str, object],
) -> ToolResult:
    """Call a session command through the shared executor."""
    policy = CallerPolicy(
        caller_id="desktop-ui",
        allowed_tools=frozenset({name}),
        allowed_documents=frozenset({document_id}),
        can_mutate=True,
        trusted_desktop=True,
    )
    return executor.execute(
        name,
        {"document_id": document_id, "expected_revision": revision, **arguments},
        policy=policy,
        document_id=document_id,
    )


def execute_desktop_file_command(
    executor: ToolExecutor,
    *,
    name: str,
    arguments: dict[str, object],
    approved_read_roots: tuple[Path, ...],
    approved_write_roots: tuple[Path, ...] = (),
) -> ToolResult:
    """Execute a typed file operation with roots enforced by caller policy and backend."""
    request = {
        **arguments,
        "approved_read_roots": approved_read_roots,
        "approved_write_roots": approved_write_roots,
    }
    policy = CallerPolicy(
        caller_id="desktop-ui",
        allowed_tools=frozenset({name}),
        allowed_documents=frozenset(),
        can_mutate=True,
        trusted_desktop=True,
        allowed_read_roots=approved_read_roots,
        allowed_write_roots=approved_write_roots,
    )
    return executor.execute(name, request, policy=policy)
