"""Typed session and local file commands shared by the desktop and dispatchers."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from technopdf.errors import DocumentWriteError
from technopdf.pdf.creation import (
    MAX_GRAYSCALE_PAGES,
    MAX_IMAGE_INPUT_BYTES,
    MAX_INVERT_PAGES,
    add_header_footer,
    add_image_to_page,
    add_link_to_page,
    add_page_background,
    add_page_numbers,
    add_preset_stamps,
    add_shape_to_page,
    add_sticky_note_to_page,
    add_text_to_page,
    add_text_watermark,
    convert_pages_to_grayscale,
    create_image_pdf,
    create_text_pdf,
    delete_added_text,
    delete_image_by_handle,
    delete_shape_by_handle,
    edit_added_text,
    invert_page_colors,
    move_added_text,
    replace_image_by_handle,
    replace_source_text_line,
    resize_added_text_font,
    rotate_image_by_handle,
    transform_added_image,
    transform_image_by_handle,
    transform_shape_by_handle,
)
from technopdf.pdf.export import ImageFormat, export_page_images
from technopdf.pdf.forms import MAX_CREATED_FORM_FIELDS, create_form_fields, fill_form_fields, list_form_fields
from technopdf.pdf.operations import (
    OperationResult,
    PageRange,
    add_pdf_bookmark,
    compress_pdf,
    crop_pages,
    delete_pages,
    divide_pages,
    duplicate_pages,
    edit_pdf_metadata,
    export_pages,
    insert_blank_page,
    merge_pdfs,
    remove_blank_pages,
    remove_pdf_annotations,
    remove_pdf_metadata,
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


class DividePagesArguments(_SessionArguments):
    division_type: Literal["vertical", "horizontal", "grid-2x2", "grid-3x3"]


class CropPagesArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1)
    top: float = Field(default=20, ge=0, le=14400)
    bottom: float = Field(default=20, ge=0, le=14400)
    left: float = Field(default=20, ge=0, le=14400)
    right: float = Field(default=20, ge=0, le=14400)


class EditMetadataArguments(_SessionArguments):
    title: str | None = Field(default=None, max_length=500)
    author: str | None = Field(default=None, max_length=500)
    subject: str | None = Field(default=None, max_length=1000)
    keywords: list[str] | None = Field(default=None, max_length=100)
    creator: str | None = Field(default=None, max_length=500)
    producer: str | None = Field(default=None, max_length=500)


class RemoveMetadataArguments(_SessionArguments):
    remove_title: bool = True
    remove_author: bool = True
    remove_subject: bool = True
    remove_keywords: bool = True
    remove_creator: bool = True
    remove_producer: bool = True
    remove_creation_date: bool = True
    remove_modification_date: bool = True
    remove_xmp: bool = True


class RemoveBlankPagesArguments(_SessionArguments):
    threshold: float = Field(default=99, ge=90, le=99.9)


class AddBookmarkArguments(_SessionArguments):
    title: str = Field(min_length=1, max_length=500)
    page_number: int = Field(ge=1)


class RemoveAnnotationsArguments(_SessionArguments):
    pass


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


class AddPageNumbersArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=10_000)
    start_number: int = Field(default=1, ge=1, le=1_000_000)
    prefix: str = Field(default="", max_length=100)
    suffix: str = Field(default="", max_length=100)
    font_size: float = Field(default=10, ge=1, le=200)
    margin: float = Field(default=24, ge=0, le=14400)


class AddHeaderFooterArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=10_000)
    header_left: str = Field(default="", max_length=500)
    header_center: str = Field(default="", max_length=500)
    header_right: str = Field(default="", max_length=500)
    footer_left: str = Field(default="", max_length=500)
    footer_center: str = Field(default="", max_length=500)
    footer_right: str = Field(default="", max_length=500)
    font_size: float = Field(default=10, ge=8, le=18, allow_inf_nan=False)
    margin: float = Field(default=30, ge=0, le=14400, allow_inf_nan=False)
    skip_first_page: bool = False


class AddPresetStampsArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=10_000)
    preset: Literal["CONFIDENTIAL", "APPROVED", "DRAFT", "URGENT", "FINAL", "VOID"]
    position: Literal["center", "top-right", "bottom-right"] = "center"
    opacity: float = Field(default=0.7, ge=0, le=1, allow_inf_nan=False)


class AddPageBackgroundArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=10_000)
    color: list[float] = Field(default_factory=lambda: [0.992, 0.965, 0.886], min_length=3, max_length=3)
    opacity: float = Field(default=0.8, ge=0, le=1, allow_inf_nan=False)


class InvertPageColorsArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=MAX_INVERT_PAGES)
    scale: float = Field(default=3, ge=0.5, le=3, allow_inf_nan=False)


class CompressPdfArguments(_SessionArguments):
    quality: Literal["low", "medium", "high"] = "medium"
    optimize_images: bool = True
    remove_metadata: bool = False


class GrayscaleArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(default_factory=list, max_length=MAX_GRAYSCALE_PAGES)
    scale: int = Field(default=2, ge=1, le=3, multiple_of=1)
    method: Literal["luminosity", "average", "lightness"] = "luminosity"


class ListFormFieldsArguments(_SessionArguments):
    pass


class FillFormArguments(_SessionArguments):
    fields: dict[Annotated[str, Field(min_length=1, max_length=256)], str | bool] = Field(min_length=1, max_length=1000)


class FormFieldDefinition(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)

    type: Literal["text", "checkbox", "dropdown", "radio"]
    name: str = Field(min_length=1, max_length=256)
    page_number: int = Field(ge=1)
    x: float = Field(ge=0, le=14_400, allow_inf_nan=False)
    y: float = Field(ge=0, le=14_400, allow_inf_nan=False)
    width: float = Field(gt=0, le=14_400, allow_inf_nan=False)
    height: float = Field(gt=0, le=14_400, allow_inf_nan=False)
    options: list[Annotated[str, Field(min_length=1, max_length=128)]] = Field(default_factory=list, max_length=100)
    default_value: str | bool | None = None
    required: bool = False
    multiline: bool = False


class CreateFormFieldsArguments(_SessionArguments):
    fields: list[FormFieldDefinition] = Field(min_length=1, max_length=MAX_CREATED_FORM_FIELDS)


class AddWatermarkArguments(_SessionArguments):
    page_numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=10_000)
    text: str = Field(min_length=1, max_length=500)
    opacity: float = Field(default=0.3, ge=0, le=1, allow_inf_nan=False)
    rotation: float = Field(default=-45, ge=-360, le=360, allow_inf_nan=False)
    font_size: float = Field(default=48, ge=1, le=200, allow_inf_nan=False)
    color: list[float] = Field(default_factory=lambda: [0.5, 0.5, 0.5], min_length=3, max_length=3)


class AddImageArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    image_data: bytes = Field(min_length=1, max_length=MAX_IMAGE_INPUT_BYTES)
    x: float = Field(ge=0, le=14400)
    y: float = Field(ge=0, le=14400)
    width: float | None = Field(default=None, gt=0, le=14400)
    height: float | None = Field(default=None, gt=0, le=14400)


class AddShapeArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    shape: str = Field(pattern=r"^(rectangle|ellipse|line)$")
    x: float = Field(ge=0, le=14400)
    y: float = Field(ge=0, le=14400)
    width: float = Field(gt=0, le=14400)
    height: float = Field(gt=0, le=14400)
    stroke_color: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0], min_length=3, max_length=3)
    fill_color: list[float] | None = Field(default=None, min_length=3, max_length=3)
    line_width: float = Field(default=1.5, gt=0, le=100)


class AddLinkArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    url: str = Field(min_length=1, max_length=2048)
    x: float = Field(ge=0, le=14400, allow_inf_nan=False)
    y: float = Field(ge=0, le=14400, allow_inf_nan=False)
    width: float = Field(gt=0, le=14400, allow_inf_nan=False)
    height: float = Field(gt=0, le=14400, allow_inf_nan=False)


class AddStickyNoteArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    x: float = Field(ge=0, le=14400, allow_inf_nan=False)
    y: float = Field(ge=0, le=14400, allow_inf_nan=False)
    contents: str = Field(min_length=1, max_length=8000)
    author: str = Field(default="TechnoPDF Studio", min_length=1, max_length=256)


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


class TransformShapeArguments(TransformSelectedImageArguments):
    pass


class DeleteShapeArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    object_handle: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")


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


class MoveAddedTextArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    text_id: str = Field(min_length=36, max_length=36)
    dx: float = Field(allow_inf_nan=False, ge=-14400, le=14400)
    dy: float = Field(allow_inf_nan=False, ge=-14400, le=14400)


class DeleteAddedTextArguments(_SessionArguments):
    page_number: int = Field(ge=1)
    text_id: str = Field(min_length=36, max_length=36)


class ResizeAddedTextFontArguments(DeleteAddedTextArguments):
    font_size: float = Field(allow_inf_nan=False, ge=1, le=200)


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
    quality: int = Field(default=95, ge=1, le=100)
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
    page_size: Literal["fit", "a3", "a4", "a5", "letter", "legal"] = "fit"
    orientation: Literal["auto", "portrait", "landscape"] = "auto"
    margin: float = Field(default=0, ge=0, le=14400)
    scale_to_fit: bool = True
    overwrite: bool = False


def build_session_executor(sessions: DocumentSessionManager) -> ToolExecutor:
    """Create the shared typed dispatcher for mutations and file operations."""
    executor = ToolExecutor()
    commands: tuple[tuple[str, str, type[_SessionArguments], Callable[..., OperationResult], bool], ...] = (
        ("page_rotate", "Rotate selected pages", RotateArguments, rotate_pages, True),
        ("page_delete", "Delete selected pages", DeleteArguments, delete_pages, True),
        ("page_move", "Reorder pages", ReorderArguments, reorder_pages, True),
        ("page_divide", "Divide pages", DividePagesArguments, divide_pages, True),
        ("page_crop", "Crop page margins", CropPagesArguments, crop_pages, True),
        ("metadata_set", "Edit PDF metadata", EditMetadataArguments, edit_pdf_metadata, True),
        ("metadata_remove", "Remove PDF metadata", RemoveMetadataArguments, remove_pdf_metadata, True),
        ("remove_blank_pages", "Remove blank pages", RemoveBlankPagesArguments, remove_blank_pages, True),
        ("bookmark_add", "Add PDF bookmark", AddBookmarkArguments, add_pdf_bookmark, True),
        ("annotations_remove", "Remove PDF annotations", RemoveAnnotationsArguments, remove_pdf_annotations, True),
        ("page_insert_blank", "Insert blank page", InsertBlankArguments, insert_blank_page, True),
        ("page_duplicate", "Duplicate pages", DuplicatePagesArguments, duplicate_pages, True),
        ("text_add", "Add text to page", AddTextArguments, add_text_to_page, True),
        ("page_numbers_add", "Add page numbers", AddPageNumbersArguments, add_page_numbers, True),
        ("header_footer_add", "Add headers and footers", AddHeaderFooterArguments, add_header_footer, True),
        ("stamp_add", "Add preset stamp", AddPresetStampsArguments, add_preset_stamps, True),
        ("background_add", "Add page background color", AddPageBackgroundArguments, add_page_background, True),
        ("invert_colors", "Invert selected page colors", InvertPageColorsArguments, invert_page_colors, True),
        (
            "pdf_grayscale",
            "Convert selected pages to grayscale",
            GrayscaleArguments,
            convert_pages_to_grayscale,
            True,
        ),
        ("pdf_form_fill", "Fill supported PDF form fields", FillFormArguments, fill_form_fields, True),
        ("pdf_form_create", "Create PDF form fields", CreateFormFieldsArguments, create_form_fields, True),
        ("pdf_compress", "Losslessly compress PDF structure", CompressPdfArguments, compress_pdf, True),
        ("watermark_add", "Add text watermark", AddWatermarkArguments, add_text_watermark, True),
        ("image_add", "Add image to page", AddImageArguments, add_image_to_page, True),
        ("shape_add", "Add vector shape to page", AddShapeArguments, add_shape_to_page, True),
        ("link_add", "Add external link to page", AddLinkArguments, add_link_to_page, True),
        ("sticky_note_add", "Add sticky note annotation", AddStickyNoteArguments, add_sticky_note_to_page, True),
        ("shape_transform", "Move or resize added shape", TransformShapeArguments, transform_shape_by_handle, True),
        ("shape_delete", "Delete added shape", DeleteShapeArguments, delete_shape_by_handle, True),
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
        ("text_transform_added", "Move added text", MoveAddedTextArguments, move_added_text, True),
        ("text_delete_added", "Delete added text", DeleteAddedTextArguments, delete_added_text, True),
        (
            "text_style_added",
            "Change added text font size",
            ResizeAddedTextFontArguments,
            resize_added_text_font,
            True,
        ),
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

    def form_fields_handler(arguments: BaseModel) -> ToolResult:
        data = ListFormFieldsArguments.model_validate(arguments, strict=True)
        session = sessions.get(data.document_id)
        if session.revision != data.expected_revision:
            raise DocumentWriteError("document revision is stale")
        fields = list_form_fields(session.current_path, approved_read_roots=(session.current_path.parent,))
        return ToolResult({"fields": list(fields), "revision": session.revision})

    executor.register(
        ToolCommand(
            ToolSpec(
                "pdf_form_fields",
                "Inspect PDF form fields",
                "Read supported AcroForm field names, types, current values, choices, and restrictions.",
                ListFormFieldsArguments.model_json_schema(),
                True,
                False,
            ),
            ListFormFieldsArguments,
            form_fields_handler,
        )
    )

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

    def close_handler(arguments: BaseModel) -> ToolResult:
        data = HistoryArguments.model_validate(arguments, strict=True)
        session = sessions.get(data.document_id)
        if session.revision != data.expected_revision:
            raise DocumentWriteError("document revision is stale")
        sessions.close(data.document_id)
        return ToolResult({"document_id": str(data.document_id), "closed": True})

    executor.register(
        ToolCommand(
            ToolSpec(
                "doc_close",
                "Close document session",
                "Close one owned document session",
                HistoryArguments.model_json_schema(),
                False,
                True,
            ),
            HistoryArguments,
            close_handler,
            requires_approval=True,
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
            quality=data.quality,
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
            page_size=data.page_size,
            orientation=data.orientation,
            margin=data.margin,
            scale_to_fit=data.scale_to_fit,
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
