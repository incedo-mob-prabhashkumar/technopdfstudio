"""Bounded text and raster-image PDF creation using pypdf and Pillow.

This first creation surface deliberately supports PDF base-14 Helvetica with
Windows-1252 text and PNG/JPEG input only. It does not embed fonts or preserve
PNG transparency; transparent pixels are composited onto white.
"""

from __future__ import annotations

import hashlib
import math
import re
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from pypdf._page import PageObject
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    ByteStringObject,
    ContentStream,
    DecodedStreamObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

from technopdf.errors import DocumentOpenError, DocumentWriteError
from technopdf.pdf.operations import (
    OperationResult,
    UnsupportedDocumentError,
    _add_page,
    _approved_path,
    _ensure_safe_rewrite,
    _open_reader,
    _publish,
    _validate_pages,
)

MAX_TEXT_BYTES = 2_000_000
MAX_TEXT_PAGES = 500
MAX_IMAGE_INPUT_BYTES = 64 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_BATCH_BYTES = 256 * 1024 * 1024
MAX_IMAGE_COUNT = 500
_MAX_SIDE = 14_400.0


@dataclass(frozen=True, slots=True)
class AddedImagePlacement:
    """A simple app-named image placement in lower-left PDF page coordinates."""

    name: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class PageContentObject:
    """One observed text run or image draw, identified only within a PDF revision."""

    handle: str
    kind: str
    text: str | None
    bounds: tuple[float, float, float, float] | None
    resource_name: str | None
    font_name: str | None
    font_size: float | None
    editable: bool
    limitation: str


@dataclass(frozen=True, slots=True)
class PageContentInventory:
    """Read-only content inventory; coordinates are unrotated PDF user space."""

    page_number: int
    revision_fingerprint: str
    rotation_degrees: int
    crop_box: tuple[float, float, float, float]
    objects: tuple[PageContentObject, ...]


def create_text_pdf(
    destination: Path,
    text: str,
    *,
    approved_write_roots: Sequence[Path],
    page_width: float = 612.0,
    page_height: float = 792.0,
    font_size: float = 12.0,
    overwrite: bool = False,
) -> OperationResult:
    """Create paginated text pages with Helvetica and explicit WinAnsi limits."""
    _validate_page_size(page_width, page_height)
    _validate_font_size(font_size)
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError("text must be UTF-8 and no larger than 2 MB")
    try:
        for char in text:
            if char not in "\n\r\t\f" and ord(char) < 32:
                raise ValueError("text contains unsupported control characters")
            char.encode("cp1252")
    except UnicodeEncodeError as exc:
        raise ValueError(f"text contains a character outside Windows-1252: U+{ord(exc.object[exc.start]):04X}") from exc

    margin = min(54.0, page_width / 6, page_height / 6)
    leading = font_size * 1.25
    max_lines = max(1, int((page_height - 2 * margin) // leading))
    max_chars = max(1, int((page_width - 2 * margin) / (font_size * 0.52)))
    pages = _layout_text(text, max_chars, max_lines)
    if len(pages) > MAX_TEXT_PAGES:
        raise ValueError(f"text creates more than {MAX_TEXT_PAGES} pages")

    writer = PdfWriter()
    for page_lines in pages:
        page = writer.add_blank_page(float(page_width), float(page_height))
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
            }
        )
        font_name = _install_font(page, writer, font)
        stream = DecodedStreamObject()
        stream.set_data(
            _text_stream(page_lines, margin, page_height - margin - font_size, font_size, leading, font_name)
        )
        page[NameObject("/Contents")] = writer._add_object(stream)
    return _publish(writer, destination, (), approved_write_roots, overwrite)


def create_image_pdf(
    image_paths: Sequence[Path],
    destination: Path,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    dpi: int = 150,
    overwrite: bool = False,
) -> OperationResult:
    """Create one page per PNG/JPEG, sizing each page from pixels and chosen DPI."""
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 36 <= dpi <= 600:
        raise ValueError("image resolution must be between 36 and 600 DPI")
    paths = tuple(_approved_image_path(p, approved_read_roots) for p in image_paths)
    if not paths or len(paths) > MAX_IMAGE_COUNT:
        raise ValueError(f"select between 1 and {MAX_IMAGE_COUNT} images")
    if sum(p.stat().st_size for p in paths) > MAX_IMAGE_BATCH_BYTES:
        raise DocumentWriteError("image inputs exceed the configured combined size limit")
    writer = PdfWriter()
    for path in paths:
        image = _decode_image(path)
        width_px, height_px = image.size
        width = width_px * 72 / dpi
        height = height_px * 72 / dpi
        _validate_page_size(width, height)
        page = writer.add_blank_page(width, height)
        _add_raster(page, writer, image, 0, 0, width, height)
    return _publish(writer, destination, paths, approved_write_roots, overwrite)


def add_text_to_page(
    source: Path,
    destination: Path,
    page_number: int,
    text: str,
    x: float,
    y: float,
    font_size: float,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Add a WinAnsi Helvetica text block at one-based PDF coordinates."""
    _validate_overlay(text, x, y, font_size)
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    writer = _copy_document(reader)
    page = writer.pages[index]
    _require_simple_page_coordinates(page)
    font_name = _install_font(
        page,
        writer,
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
            }
        ),
    )
    page_width = float(page.mediabox.width)
    page_height = float(page.mediabox.height)
    if x >= page_width or y > page_height:
        raise ValueError("text origin is outside the selected page")
    max_chars = max(1, int((page_width - x) / (font_size * 0.52)))
    lines = _wrap_lines(text, max_chars)
    leading = font_size * 1.25
    if y - len(lines) * leading < 0:
        raise ValueError("text block exceeds the selected page bounds")
    stream = DecodedStreamObject()
    stream.set_data(_text_stream(lines, x, y, font_size, leading, font_name))
    text_id = str(uuid4())
    stream[NameObject("/TechnoPDFAddedText")] = BooleanObject(True)
    stream[NameObject("/TechnoPDFTextID")] = TextStringObject(text_id)
    stream[NameObject("/TechnoPDFX")] = FloatObject(x)
    stream[NameObject("/TechnoPDFY")] = FloatObject(y)
    stream[NameObject("/TechnoPDFFontSize")] = FloatObject(font_size)
    stream[NameObject("/TechnoPDFFontResource")] = NameObject(font_name)
    _append_content(page, writer, stream)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def add_image_to_page(
    source: Path,
    destination: Path,
    page_number: int,
    image_data: bytes,
    x: float,
    y: float,
    width: float | None,
    height: float | None,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Place a PNG/JPEG inside a page, preserving aspect ratio when one dimension is omitted."""
    _validate_coordinate(x, "x")
    _validate_coordinate(y, "y")
    if width is not None:
        _validate_coordinate(width, "width", positive=True)
    if height is not None:
        _validate_coordinate(height, "height", positive=True)
    if width is None and height is None:
        raise ValueError("image width or height is required")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    if not isinstance(image_data, bytes) or len(image_data) > MAX_IMAGE_INPUT_BYTES:
        raise DocumentWriteError("image exceeds the configured input size limit")
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    writer = _copy_document(reader)
    page = writer.pages[index]
    _require_simple_page_coordinates(page)
    image = _decode_image_bytes(image_data)
    ratio = image.width / image.height
    if width is None:
        assert height is not None
        width = float(height) * ratio
    if height is None:
        height = float(width) / ratio
    page_width = float(page.mediabox.width)
    page_height = float(page.mediabox.height)
    if x + width > page_width or y + height > page_height:
        raise ValueError("image placement exceeds the selected page bounds")
    _add_raster(page, writer, image, x, y, width, height)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def list_added_images(source: Path, page_number: int) -> tuple[str, ...]:
    """List only standalone, app-added raster placements that can be edited safely."""
    return tuple(item.name for item in list_added_image_placements(source, page_number))


def list_added_image_placements(source: Path, page_number: int) -> tuple[AddedImagePlacement, ...]:
    """Return bounded geometry for standalone app-named raster placements."""
    reader = _open_reader(Path(source).resolve(strict=True))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    _require_simple_page_coordinates(page)
    contents = page.get("/Contents")
    streams = contents if isinstance(contents, ArrayObject) else [contents]
    found: list[AddedImagePlacement] = []
    for reference in streams:
        if reference is None:
            continue
        content = ContentStream(reference, reader)
        operations = content.operations
        if len(operations) != 4 or [operator for _, operator in operations] != [b"q", b"cm", b"Do", b"Q"]:
            continue
        name = operations[2][0][0]
        if not isinstance(name, NameObject) or not re.fullmatch(r"TPImage[0-9]*", str(name).lstrip("/")):
            continue
        xobjects = page.get("/Resources", {}).get("/XObject", {})
        image = xobjects.get(name)
        image = image.get_object() if image is not None else None
        if image is not None and image.get("/Subtype") == "/Image":
            matrix = operations[1][0]
            if len(matrix) == 6 and float(matrix[1]) == 0 and float(matrix[2]) == 0:
                width, height, x, y = (float(matrix[i]) for i in (0, 3, 4, 5))
                if width > 0 and height > 0:
                    found.append(AddedImagePlacement(str(name).lstrip("/"), x, y, width, height))
    return tuple(found)


def hit_test_added_image(source: Path, page_number: int, x: float, y: float) -> AddedImagePlacement | None:
    """Hit-test supported added image rectangles in lower-left page coordinates."""
    _validate_coordinate(x, "x")
    _validate_coordinate(y, "y")
    placements = list_added_image_placements(source, page_number)
    for item in reversed(placements):
        if item.x <= x <= item.x + item.width and item.y <= y <= item.y + item.height:
            return item
    return None


def inspect_page_content(source: Path, page_number: int) -> PageContentInventory:
    """List bounded text runs and image draws without claiming they are editable.

    Handles are deterministic within the exact source file bytes and become invalid
    after any document revision. Text bounds are approximate; image bounds use the
    content stream CTM and are exact only for un-clipped draw operators.
    """
    source = Path(source).resolve(strict=True)
    if source.stat().st_size > 1_073_741_824:
        raise DocumentOpenError("PDF exceeds the configured input size limit")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    fingerprint = digest.hexdigest()
    reader = _open_reader(source)
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    crop_values = tuple(float(value) for value in page.cropbox)
    if len(crop_values) != 4:
        raise DocumentOpenError("page crop box is invalid")
    crop = crop_values
    rotation = int(page.get("/Rotate", 0)) % 360
    found: list[PageContentObject] = []
    page_index = 0

    def add_object(
        kind: str,
        *,
        text: str | None = None,
        bounds: tuple[float, float, float, float] | None = None,
        resource_name: str | None = None,
        font_name: str | None = None,
        font_size: float | None = None,
        limitation: str,
    ) -> None:
        nonlocal page_index
        if len(found) >= 2000:
            raise DocumentOpenError("page content exceeds the configured inventory object limit")
        material = f"{fingerprint}:{page_number}:{kind}:{page_index}".encode()
        handle = hashlib.sha256(material).hexdigest()[:32]
        found.append(
            PageContentObject(handle, kind, text, bounds, resource_name, font_name, font_size, False, limitation)
        )
        page_index += 1

    def visit_text(text: str, ctm: object, tm: object, font: object, size: float) -> None:
        value = str(text)
        if not value.strip():
            return
        try:
            ctm_values = cast(Sequence[float], ctm)
            tm_values = cast(Sequence[float], tm)
            x = ctm_values[0] * tm_values[4] + ctm_values[2] * tm_values[5] + ctm_values[4]
            y = ctm_values[1] * tm_values[4] + ctm_values[3] * tm_values[5] + ctm_values[5]
            font_size = abs(float(size))
            width = max(font_size * 0.25, len(value) * font_size * 0.55)
            bounds = (x, y - font_size * 0.25, x + width, y + font_size)
            font_dict = font if isinstance(font, DictionaryObject) else None
            base_font = font_dict.get("/BaseFont") if font_dict is not None else None
            font_name = str(base_font) if base_font else None
        except (IndexError, TypeError, ValueError, AttributeError):
            bounds, font_name, font_size = None, None, None
        add_object(
            "text_run",
            text=value,
            bounds=bounds,
            font_name=font_name,
            font_size=font_size,
            limitation="Read-only inventory; approximate text geometry; safe block rewrite is not implemented.",
        )

    def visit_operator(operator: bytes, operands: object, ctm: object, _tm: object) -> None:
        if operator != b"Do" or not isinstance(operands, (list, tuple)) or not operands:
            return
        args = cast(Sequence[object], operands)
        name = args[0]
        resources = page.get("/Resources", {})
        xobjects = resources.get("/XObject", {}) if hasattr(resources, "get") else {}
        reference = xobjects.get(name) if hasattr(xobjects, "get") else None
        obj = reference.get_object() if reference is not None else None
        if obj is None or obj.get("/Subtype") != "/Image":
            return
        bounds: tuple[float, float, float, float] | None
        try:
            ctm_values = cast(Sequence[float], ctm)
            a, b, c, d, e, f = (ctm_values[i] for i in range(6))
            corners = ((e, f), (a + e, b + f), (c + e, d + f), (a + c + e, b + d + f))
            bounds = (
                min(point[0] for point in corners),
                min(point[1] for point in corners),
                max(point[0] for point in corners),
                max(point[1] for point in corners),
            )
            if not all(math.isfinite(value) for value in bounds):
                bounds = None
        except (IndexError, TypeError, ValueError):
            bounds = None
        add_object(
            "image",
            bounds=bounds,
            resource_name=str(name),
            limitation="Read-only inventory; clipping and shared-resource semantics are not yet resolved.",
        )

    page.extract_text(visitor_text=visit_text, visitor_operand_before=visit_operator)
    return PageContentInventory(page_number, fingerprint, rotation, crop, tuple(found))


def transform_added_image(
    source: Path,
    destination: Path,
    page_number: int,
    image_name: str,
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Move or resize a standalone image placement created by TechnoPDF."""
    _validate_coordinate(x, "x")
    _validate_coordinate(y, "y")
    if x < 0 or y < 0:
        raise ValueError("image position must be nonnegative")
    _validate_coordinate(width, "width", positive=True)
    _validate_coordinate(height, "height", positive=True)
    if not re.fullmatch(r"TPImage[0-9]*", image_name) or len(image_name) > 64:
        raise ValueError("image handle is not a supported TechnoPDF image resource")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    _require_simple_page_coordinates(page)
    if x + width > float(page.mediabox.width) or y + height > float(page.mediabox.height):
        raise ValueError("image placement exceeds the selected page bounds")
    if image_name not in list_added_images(source, page_number):
        raise UnsupportedDocumentError("selected image is not a standalone TechnoPDF-added image")
    writer = _copy_document(reader)
    edited_page = writer.pages[index]
    contents = edited_page.get(NameObject("/Contents"))
    if isinstance(contents, ArrayObject):
        writer_contents = contents
    elif contents is not None:
        writer_contents = ArrayObject([contents])
        edited_page[NameObject("/Contents")] = writer_contents
    else:
        raise UnsupportedDocumentError("image content stream structure is ambiguous")
    target_name = NameObject(f"/{image_name}")
    matches: list[int] = []
    for position, reference in enumerate(writer_contents):
        content = ContentStream(reference, writer)
        operations = content.operations
        if len(operations) == 4 and [operator for _, operator in operations] == [b"q", b"cm", b"Do", b"Q"]:
            names = operations[2][0]
            if len(names) == 1 and names[0] == target_name:
                matches.append(position)
                operations[1] = (
                    [
                        FloatObject(width),
                        FloatObject(0),
                        FloatObject(0),
                        FloatObject(height),
                        FloatObject(x),
                        FloatObject(y),
                    ],
                    b"cm",
                )
                content.operations = operations
                replacement = DecodedStreamObject()
                replacement.set_data(content.get_data())
                writer_contents[position] = writer._add_object(replacement)
    if len(matches) != 1:
        raise UnsupportedDocumentError("image placement is shared or ambiguous; no change was made")
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def transform_image_by_handle(
    source: Path,
    destination: Path,
    page_number: int,
    object_handle: str,
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Move/resize a uniquely inventoried image with an isolated q cm Do Q stream."""
    _validate_coordinate(x, "x")
    _validate_coordinate(y, "y")
    _validate_coordinate(width, "width", positive=True)
    _validate_coordinate(height, "height", positive=True)
    source = _approved_path(source, approved_read_roots, must_exist=True)
    inventory = inspect_page_content(source, page_number)
    candidates = [item for item in inventory.objects if item.kind == "image" and item.handle == object_handle]
    if len(candidates) != 1 or candidates[0].resource_name is None:
        raise UnsupportedDocumentError("image handle is stale, unsupported, or ambiguous; no change was made")
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    _require_simple_page_coordinates(page)
    if x + width > float(page.mediabox.width) or y + height > float(page.mediabox.height):
        raise ValueError("image placement exceeds the selected page bounds")
    target_name = NameObject(candidates[0].resource_name)
    xobjects = page.get("/Resources", {}).get("/XObject", {})
    image = xobjects.get(target_name)
    image = image.get_object() if image is not None else None
    if image is None or image.get("/Subtype") != "/Image":
        raise UnsupportedDocumentError("selected object is not a page image XObject")

    contents = page.get("/Contents")
    refs = contents if isinstance(contents, ArrayObject) else [contents]
    matches: list[int] = []
    for position, reference in enumerate(refs):
        if reference is None:
            continue
        operations = ContentStream(reference, reader).operations
        if len(operations) == 4 and [operator for _, operator in operations] == [b"q", b"cm", b"Do", b"Q"]:
            names = operations[2][0]
            if len(names) == 1 and names[0] == target_name:
                matrix = operations[1][0]
                if len(matrix) != 6 or float(matrix[1]) != 0 or float(matrix[2]) != 0:
                    raise UnsupportedDocumentError("rotated or skewed image placement is not supported")
                if float(matrix[0]) <= 0 or float(matrix[3]) <= 0:
                    raise UnsupportedDocumentError("flipped image placement is not supported")
                matches.append(position)
    if len(matches) != 1:
        raise UnsupportedDocumentError("image draw stream is combined, shared, or ambiguous; no change was made")

    target_ref = refs[matches[0]]
    target_identity = (getattr(target_ref, "idnum", None), getattr(target_ref, "generation", None))
    if target_identity[0] is not None:
        for page_index_to_check, other_page in enumerate(reader.pages):
            if page_index_to_check == index:
                continue
            other_contents = other_page.get("/Contents")
            other_refs = other_contents if isinstance(other_contents, ArrayObject) else [other_contents]
            if any(
                ref is not None and (getattr(ref, "idnum", None), getattr(ref, "generation", None)) == target_identity
                for ref in other_refs
            ):
                raise UnsupportedDocumentError("image draw stream is shared with another page")

    writer = _copy_document(reader)
    edited_page = writer.pages[index]
    writer_contents = edited_page.get(NameObject("/Contents"))
    if isinstance(writer_contents, ArrayObject):
        streams = ArrayObject(list(writer_contents))
        edited_page[NameObject("/Contents")] = streams
    elif writer_contents is not None:
        streams = ArrayObject([writer_contents])
        edited_page[NameObject("/Contents")] = streams
    else:
        raise UnsupportedDocumentError("image content stream is missing; no change was made")
    position = matches[0]
    content = ContentStream(streams[position], writer)
    content.operations[1] = (
        [FloatObject(width), FloatObject(0), FloatObject(0), FloatObject(height), FloatObject(x), FloatObject(y)],
        b"cm",
    )
    replacement = DecodedStreamObject()
    replacement.set_data(content.get_data())
    streams[position] = writer._add_object(replacement)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def rotate_image_by_handle(
    source: Path,
    destination: Path,
    page_number: int,
    object_handle: str,
    degrees: float,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Rotate one isolated axis-aligned image draw clockwise about its centre."""
    if (
        isinstance(degrees, bool)
        or not isinstance(degrees, (int, float))
        or not math.isfinite(degrees)
        or abs(degrees) > 360
    ):
        raise ValueError("rotation must be finite and between -360 and 360 degrees")
    angle = math.radians(float(degrees) % 360)
    if abs(math.sin(angle)) < 1e-12 and abs(math.cos(angle) - 1) < 1e-12:
        raise ValueError("rotation must change the image orientation")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    inventory = inspect_page_content(source, page_number)
    candidates = [item for item in inventory.objects if item.kind == "image" and item.handle == object_handle]
    if len(candidates) != 1 or candidates[0].resource_name is None:
        raise UnsupportedDocumentError("image handle is stale, unsupported, or ambiguous; no change was made")
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    _require_simple_page_coordinates(page)
    target_name = NameObject(candidates[0].resource_name)
    contents = page.get("/Contents")
    refs = contents if isinstance(contents, ArrayObject) else [contents]
    matches: list[int] = []
    for position, reference in enumerate(refs):
        if reference is None:
            continue
        operations = ContentStream(reference, reader).operations
        if len(operations) == 4 and [operator for _, operator in operations] == [b"q", b"cm", b"Do", b"Q"]:
            names = operations[2][0]
            if len(names) == 1 and names[0] == target_name:
                values = [float(value) for value in operations[1][0]]
                if len(values) != 6 or not all(math.isfinite(value) for value in values):
                    raise UnsupportedDocumentError("image transform is malformed")
                a, b, c, d, e, f = values
                width, height = math.hypot(a, b), math.hypot(c, d)
                determinant = a * d - b * c
                dot = a * c + b * d
                if width <= 0 or height <= 0 or determinant <= 0 or abs(dot) > width * height * 1e-8:
                    raise UnsupportedDocumentError("only non-flipped, unskewed image rotations are supported")
                matches.append(position)
    if len(matches) != 1:
        raise UnsupportedDocumentError("image draw stream is combined, shared, or ambiguous; no change was made")

    position = matches[0]
    target_ref = refs[position]
    target_identity = (getattr(target_ref, "idnum", None), getattr(target_ref, "generation", None))
    if target_identity[0] is not None:
        for other_index, other_page in enumerate(reader.pages):
            if other_index == index:
                continue
            other_contents = other_page.get("/Contents")
            other_refs = other_contents if isinstance(other_contents, ArrayObject) else [other_contents]
            if any(
                ref is not None and (getattr(ref, "idnum", None), getattr(ref, "generation", None)) == target_identity
                for ref in other_refs
            ):
                raise UnsupportedDocumentError("image draw stream is shared with another page")

    source_operations = ContentStream(target_ref, reader).operations
    a, b, c, d, e, f = (float(value) for value in source_operations[1][0])
    cosine, sine = math.cos(angle), math.sin(angle)
    rotated_a, rotated_b = cosine * a + sine * b, -sine * a + cosine * b
    rotated_c, rotated_d = cosine * c + sine * d, -sine * c + cosine * d
    center_x, center_y = e + (a + c) / 2, f + (b + d) / 2
    rotated_e = center_x - (rotated_a + rotated_c) / 2
    rotated_f = center_y - (rotated_b + rotated_d) / 2
    points = (
        (rotated_e, rotated_f),
        (rotated_a + rotated_e, rotated_b + rotated_f),
        (rotated_c + rotated_e, rotated_d + rotated_f),
        (rotated_a + rotated_c + rotated_e, rotated_b + rotated_d + rotated_f),
    )
    bounds = (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )
    if (
        bounds[0] < 0
        or bounds[1] < 0
        or bounds[2] > float(page.mediabox.width)
        or bounds[3] > float(page.mediabox.height)
    ):
        raise ValueError("rotated image would exceed the page bounds")

    writer = _copy_document(reader)
    edited_page = writer.pages[index]
    writer_contents = edited_page.get(NameObject("/Contents"))
    if isinstance(writer_contents, ArrayObject):
        streams = ArrayObject(list(writer_contents))
        edited_page[NameObject("/Contents")] = streams
    elif writer_contents is not None:
        streams = ArrayObject([writer_contents])
        edited_page[NameObject("/Contents")] = streams
    else:
        raise UnsupportedDocumentError("image content stream is missing; no change was made")
    content = ContentStream(streams[position], writer)
    content.operations[1] = (
        [
            FloatObject(rotated_a),
            FloatObject(rotated_b),
            FloatObject(rotated_c),
            FloatObject(rotated_d),
            FloatObject(rotated_e),
            FloatObject(rotated_f),
        ],
        b"cm",
    )
    replacement = DecodedStreamObject()
    replacement.set_data(content.get_data())
    streams[position] = writer._add_object(replacement)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def replace_image_by_handle(
    source: Path,
    destination: Path,
    page_number: int,
    object_handle: str,
    image_data: bytes,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Replace one isolated raster draw while preserving its placement matrix."""
    if not isinstance(image_data, bytes) or len(image_data) > MAX_IMAGE_INPUT_BYTES:
        raise DocumentWriteError("replacement image exceeds the configured input size limit")
    image = _decode_image_bytes(image_data)
    source = _approved_path(source, approved_read_roots, must_exist=True)
    inventory = inspect_page_content(source, page_number)
    candidates = [item for item in inventory.objects if item.kind == "image" and item.handle == object_handle]
    if len(candidates) != 1 or candidates[0].resource_name is None:
        raise UnsupportedDocumentError("image handle is stale, unsupported, or ambiguous; no change was made")
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    _require_simple_page_coordinates(page)
    target_name = NameObject(candidates[0].resource_name)
    xobjects = page.get("/Resources", {}).get("/XObject", {})
    target = xobjects.get(target_name)
    target = target.get_object() if target is not None else None
    if target is None or target.get("/Subtype") != "/Image":
        raise UnsupportedDocumentError("selected object is not a supported raster image XObject")

    contents = page.get("/Contents")
    refs = contents if isinstance(contents, ArrayObject) else [contents]
    matches: list[int] = []
    for position, reference in enumerate(refs):
        if reference is None:
            continue
        operations = ContentStream(reference, reader).operations
        if len(operations) == 4 and [operator for _, operator in operations] == [b"q", b"cm", b"Do", b"Q"]:
            names = operations[2][0]
            if len(names) == 1 and names[0] == target_name:
                matrix = operations[1][0]
                if len(matrix) != 6 or not all(math.isfinite(float(value)) for value in matrix):
                    raise UnsupportedDocumentError("image placement matrix is malformed")
                matches.append(position)
    if len(matches) != 1:
        raise UnsupportedDocumentError("image draw stream is combined or ambiguous; no change was made")

    writer = _copy_document(reader)
    edited_page = writer.pages[index]
    writer_contents = edited_page.get(NameObject("/Contents"))
    if isinstance(writer_contents, ArrayObject):
        streams = ArrayObject(list(writer_contents))
        edited_page[NameObject("/Contents")] = streams
    elif writer_contents is not None:
        streams = ArrayObject([writer_contents])
        edited_page[NameObject("/Contents")] = streams
    else:
        raise UnsupportedDocumentError("image content stream is missing; no change was made")

    resources_obj = edited_page.get(NameObject("/Resources"))
    resources = resources_obj.get_object() if resources_obj is not None else DictionaryObject()
    resources_copy = DictionaryObject(dict(resources))
    xobjects_obj = resources_copy.get(NameObject("/XObject"))
    xobjects_copy = (
        DictionaryObject(dict(xobjects_obj.get_object())) if xobjects_obj is not None else DictionaryObject()
    )
    resource_name = NameObject("/TPReplacement")
    suffix = 1
    while resource_name in xobjects_copy:
        suffix += 1
        resource_name = NameObject(f"/TPReplacement{suffix}")
    rgb = image.convert("RGB")
    replacement_image = DecodedStreamObject()
    replacement_image.set_data(rgb.tobytes())
    replacement_image[NameObject("/Type")] = NameObject("/XObject")
    replacement_image[NameObject("/Subtype")] = NameObject("/Image")
    replacement_image[NameObject("/Width")] = NumberObject(rgb.width)
    replacement_image[NameObject("/Height")] = NumberObject(rgb.height)
    replacement_image[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
    replacement_image[NameObject("/BitsPerComponent")] = NumberObject(8)
    xobjects_copy[resource_name] = writer._add_object(replacement_image.flate_encode())
    resources_copy[NameObject("/XObject")] = xobjects_copy
    edited_page[NameObject("/Resources")] = resources_copy

    position = matches[0]
    content = ContentStream(streams[position], writer)
    content.operations[2] = ([resource_name], b"Do")
    replacement_stream = DecodedStreamObject()
    replacement_stream.set_data(content.get_data())
    streams[position] = writer._add_object(replacement_stream)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def delete_image_by_handle(
    source: Path,
    destination: Path,
    page_number: int,
    object_handle: str,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Delete one isolated, axis-aligned page image draw identified by its inventory handle."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    inventory = inspect_page_content(source, page_number)
    candidates = [item for item in inventory.objects if item.kind == "image" and item.handle == object_handle]
    if len(candidates) != 1 or candidates[0].resource_name is None:
        raise UnsupportedDocumentError("image handle is stale, unsupported, or ambiguous; no change was made")
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    _require_simple_page_coordinates(page)
    target_name = NameObject(candidates[0].resource_name)
    contents = page.get("/Contents")
    refs = contents if isinstance(contents, ArrayObject) else [contents]
    matches: list[int] = []
    for position, reference in enumerate(refs):
        if reference is None:
            continue
        operations = ContentStream(reference, reader).operations
        if len(operations) == 4 and [operator for _, operator in operations] == [b"q", b"cm", b"Do", b"Q"]:
            names = operations[2][0]
            if len(names) == 1 and names[0] == target_name:
                matrix = operations[1][0]
                if len(matrix) != 6 or float(matrix[1]) != 0 or float(matrix[2]) != 0:
                    raise UnsupportedDocumentError("rotated or skewed image placement is not supported")
                if float(matrix[0]) <= 0 or float(matrix[3]) <= 0:
                    raise UnsupportedDocumentError("flipped image placement is not supported")
                matches.append(position)
    if len(matches) != 1:
        raise UnsupportedDocumentError("image draw stream is combined, shared, or ambiguous; no change was made")
    target_ref = refs[matches[0]]
    target_identity = (getattr(target_ref, "idnum", None), getattr(target_ref, "generation", None))
    if target_identity[0] is not None:
        for page_index_to_check, other_page in enumerate(reader.pages):
            if page_index_to_check == index:
                continue
            other_contents = other_page.get("/Contents")
            other_refs = other_contents if isinstance(other_contents, ArrayObject) else [other_contents]
            if any(
                ref is not None and (getattr(ref, "idnum", None), getattr(ref, "generation", None)) == target_identity
                for ref in other_refs
            ):
                raise UnsupportedDocumentError("image draw stream is shared with another page")

    writer = _copy_document(reader)
    edited_page = writer.pages[index]
    writer_contents = edited_page.get(NameObject("/Contents"))
    if isinstance(writer_contents, ArrayObject):
        streams = ArrayObject(list(writer_contents))
        edited_page[NameObject("/Contents")] = streams
    elif writer_contents is not None:
        streams = ArrayObject([writer_contents])
        edited_page[NameObject("/Contents")] = streams
    else:
        raise UnsupportedDocumentError("image content stream is missing; no change was made")
    del streams[matches[0]]
    if not streams:
        empty = DecodedStreamObject()
        empty.set_data(b"")
        streams.append(writer._add_object(empty))
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def list_added_text(source: Path, page_number: int) -> tuple[tuple[str, str], ...]:
    """List only page text streams explicitly marked as added by this application."""
    reader = _open_reader(Path(source).resolve(strict=True))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    contents = reader.pages[index].get("/Contents")
    streams = contents if isinstance(contents, ArrayObject) else [contents]
    found: list[tuple[str, str]] = []
    for reference in streams:
        if reference is None:
            continue
        stream = reference.get_object()
        if stream.get("/TechnoPDFAddedText") != BooleanObject(True):
            continue
        identifier = str(stream.get("/TechnoPDFTextID", ""))
        if not identifier:
            continue
        content = ContentStream(reference, reader)
        text = "".join(
            str(operands[0])
            for operands, operator in content.operations
            if operator in {b"Tj", b"'", b'"'} and operands
        )
        found.append((identifier, text))
    return tuple(found)


def edit_added_text(
    source: Path,
    destination: Path,
    page_number: int,
    text_id: str,
    text: str,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Replace text in one app-added Helvetica block; source-authored blocks are refused."""
    _validate_overlay(text, 0, 0, 1)
    try:
        text_id = str(UUID(text_id))
    except ValueError as exc:
        raise ValueError("text handle is invalid") from exc
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    original_page = reader.pages[index]
    _require_simple_page_coordinates(original_page)
    contents = original_page.get("/Contents")
    streams = contents if isinstance(contents, ArrayObject) else [contents]
    selected: list[tuple[int, float, float, float, str]] = []
    for position, reference in enumerate(streams):
        if reference is None:
            continue
        stream = reference.get_object()
        if (
            stream.get("/TechnoPDFAddedText") != BooleanObject(True)
            or str(stream.get("/TechnoPDFTextID", "")) != text_id
        ):
            continue
        x = float(stream.get("/TechnoPDFX", -1))
        y = float(stream.get("/TechnoPDFY", -1))
        size = float(stream.get("/TechnoPDFFontSize", 0))
        font_resource = stream.get("/TechnoPDFFontResource")
        if x < 0 or y < 0 or not 1 <= size <= 200 or not str(font_resource).startswith("/TPHelvetica"):
            raise UnsupportedDocumentError("added text metadata is invalid; no change was made")
        selected.append((position, x, y, size, str(font_resource)))
    if not selected:
        raise UnsupportedDocumentError("selected text is not an editable TechnoPDF-added text block")
    if len(selected) != 1:
        raise UnsupportedDocumentError("selected text handle is ambiguous; no change was made")
    position, x, y, size, font_resource = selected[0]
    width = float(original_page.mediabox.width)
    height = float(original_page.mediabox.height)
    max_chars = max(1, int((width - x) / (size * 0.52)))
    lines = _wrap_lines(text, max_chars)
    leading = size * 1.25
    if y > height or y - len(lines) * leading < 0:
        raise ValueError("edited text exceeds the selected page bounds")
    writer = _copy_document(reader)
    page = writer.pages[index]
    writer_contents = page.get(NameObject("/Contents"))
    if not isinstance(writer_contents, ArrayObject):
        raise UnsupportedDocumentError("text content stream structure is ambiguous")
    old_stream = writer_contents[position].get_object()
    replacement = DecodedStreamObject()
    replacement.set_data(_text_stream(lines, x, y, size, leading, font_resource))
    for key in (
        "/TechnoPDFAddedText",
        "/TechnoPDFTextID",
        "/TechnoPDFX",
        "/TechnoPDFY",
        "/TechnoPDFFontSize",
        "/TechnoPDFFontResource",
    ):
        replacement[NameObject(key)] = old_stream[NameObject(key)]
    writer_contents[position] = writer._add_object(replacement)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def replace_source_text_line(
    source: Path,
    destination: Path,
    page_number: int,
    object_handle: str,
    text: str,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Replace an isolated source-authored WinAnsi line only when its text advance is preserved."""
    _validate_overlay(text, 0, 0, 1)
    if not text or any(char in "\r\n\f\t" for char in text):
        raise ValueError("replacement must be one non-empty line")
    encoded = text.encode("cp1252")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    inventory = inspect_page_content(source, page_number)
    candidates = [item for item in inventory.objects if item.kind == "text_run" and item.handle == object_handle]
    if len(candidates) != 1 or candidates[0].text is None:
        raise UnsupportedDocumentError("text handle is stale, unsupported, or ambiguous; no change was made")
    original_text = candidates[0].text
    if not original_text or len(text) != len(original_text):
        raise ValueError("replacement must have the same number of characters as the selected line")

    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    page = reader.pages[index]
    if inventory.rotation_degrees % 360 or tuple(float(value) for value in page.cropbox) != tuple(
        float(value) for value in page.mediabox
    ):
        raise UnsupportedDocumentError("text replacement requires an unrotated page whose crop and media boxes match")
    contents = page.get("/Contents")
    if isinstance(contents, ArrayObject) or contents is None:
        raise UnsupportedDocumentError("text content stream structure is ambiguous; no change was made")
    stream_ref = contents
    if getattr(stream_ref, "idnum", None) is not None:
        for other_index, other_page in enumerate(reader.pages):
            if other_index == index:
                continue
            other_contents = other_page.get("/Contents")
            other_refs = other_contents if isinstance(other_contents, ArrayObject) else [other_contents]
            if any(
                ref is not None
                and (getattr(ref, "idnum", None), getattr(ref, "generation", None))
                == (getattr(stream_ref, "idnum", None), getattr(stream_ref, "generation", None))
                for ref in other_refs
            ):
                raise UnsupportedDocumentError("text content stream is shared with another page")

    content = ContentStream(stream_ref, reader)
    operations = content.operations
    if len(operations) != 5 or [operator for _, operator in operations] not in (
        [b"BT", b"Tf", b"Td", b"Tj", b"ET"],
        [b"BT", b"Tf", b"Tm", b"Tj", b"ET"],
    ):
        raise UnsupportedDocumentError("only a single isolated WinAnsi text line is supported")
    font_operands = operations[1][0]
    position_operands = operations[2][0]
    show_operands = operations[3][0]
    if (
        len(font_operands) != 2
        or not isinstance(font_operands[0], NameObject)
        or len(position_operands) != (2 if operations[2][1] == b"Td" else 6)
        or any(
            not isinstance(value, (int, float, NumberObject, FloatObject)) or not math.isfinite(float(value))
            for value in position_operands
        )
        or len(show_operands) != 1
    ):
        raise UnsupportedDocumentError("selected text line has malformed operands")
    font_name = font_operands[0]
    font_resources = page.get("/Resources", {}).get("/Font", {})
    font_ref = font_resources.get(font_name) if hasattr(font_resources, "get") else None
    font = font_ref.get_object() if font_ref is not None else None
    if (
        font is None
        or font.get("/Subtype") not in {"/Type1", "/TrueType"}
        or str(font.get("/Encoding")) != "/WinAnsiEncoding"
        or font.get("/ToUnicode") is not None
    ):
        raise UnsupportedDocumentError("selected line does not use a supported simple WinAnsi font")
    if len(operations[1][0]) != 2 or not math.isfinite(float(operations[1][0][1])) or float(operations[1][0][1]) <= 0:
        raise UnsupportedDocumentError("selected line has an invalid font size")
    if (
        not isinstance(font_operands[1], (int, float, NumberObject, FloatObject))
        or not math.isfinite(float(font_operands[1]))
        or float(font_operands[1]) <= 0
    ):
        raise UnsupportedDocumentError("selected line has an invalid font size")
    operand = show_operands
    if len(operand) != 1 or not hasattr(operand[0], "get_original_bytes"):
        raise UnsupportedDocumentError("selected line uses a non-literal or unsupported text-show operand")
    try:
        shown_bytes = operand[0].get_original_bytes()
        shown = shown_bytes.decode("cp1252")
    except (AttributeError, UnicodeDecodeError) as exc:
        raise UnsupportedDocumentError("selected line bytes do not match WinAnsi encoding") from exc
    if shown != original_text:
        raise UnsupportedDocumentError("text handle does not identify the isolated source line")
    if shown_bytes.count(b" ") != encoded.count(b" "):
        raise ValueError("replacement must preserve the number of spaces to keep text spacing")

    font_widths = font.get("/Widths")
    if font_widths is not None:
        first_char = font.get("/FirstChar")
        if not isinstance(first_char, (int, NumberObject)) or isinstance(first_char, bool):
            raise UnsupportedDocumentError("font character widths have no valid FirstChar")
        widths = [float(value) for value in font_widths]
        if not all(math.isfinite(value) and value >= 0 for value in widths):
            raise UnsupportedDocumentError("font character widths are malformed")

        def measured_advance(value: bytes) -> float:
            codes = [code for code in value]
            if any(code < first_char or code - first_char >= len(widths) for code in codes):
                raise UnsupportedDocumentError("font does not define widths for every replacement character")
            return sum(widths[code - first_char] for code in codes)

        old_advance = measured_advance(shown_bytes)
        new_advance = measured_advance(encoded)
        if not math.isclose(old_advance, new_advance, rel_tol=1e-9, abs_tol=1e-6):
            raise ValueError("replacement must have the same measured font advance as the selected line")
    elif str(font.get("/BaseFont")) not in {
        "/Courier",
        "/Courier-Bold",
        "/Courier-Oblique",
        "/Courier-BoldOblique",
    }:
        raise UnsupportedDocumentError("selected font has no explicit widths and is not a fixed-width Courier font")

    writer = _copy_document(reader)
    edited_content = ContentStream(writer.pages[index].get("/Contents"), writer)
    edited_content.operations[3] = ([ByteStringObject(encoded)], b"Tj")
    replacement = DecodedStreamObject()
    replacement.set_data(edited_content.get_data())
    writer.pages[index][NameObject("/Contents")] = writer._add_object(replacement)
    return _publish(writer, destination, (source,), approved_write_roots, overwrite)


def _layout_text(text: str, max_chars: int, max_lines: int) -> list[list[str]]:
    pages: list[list[str]] = [[]]
    segments = text.replace("\r\n", "\n").replace("\r", "\n").split("\f")
    for segment_index, segment in enumerate(segments):
        for line in _wrap_lines(segment, max_chars):
            if len(pages[-1]) >= max_lines:
                pages.append([])
            pages[-1].append(line)
        if segment_index + 1 < len(segments):
            pages.append([])
    return pages


def _wrap_lines(text: str, max_chars: int) -> list[str]:
    result: list[str] = []
    for raw_line in text.split("\n"):
        line = ""
        for word in raw_line.expandtabs(4).split():
            while len(word) > max_chars:
                if line:
                    result.append(line)
                    line = ""
                result.append(word[:max_chars])
                word = word[max_chars:]
            candidate = f"{line} {word}" if line else word
            if len(candidate) > max_chars:
                result.append(line)
                line = word
            else:
                line = candidate
        result.append(line)
    return result or [""]


def _text_stream(lines: Sequence[str], x: float, top: float, size: float, leading: float, font_name: str) -> bytes:
    ops = [f"BT {font_name} {size:g} Tf {x:g} {top:g} Td {leading:g} TL"]
    ops.extend(f"<{line.encode('cp1252').hex()}> Tj T*" for line in lines)
    ops.append("ET")
    return "\n".join(ops).encode("ascii")


def _install_font(page: PageObject, writer: PdfWriter, font: DictionaryObject) -> str:
    resources_obj = page.get(NameObject("/Resources"))
    resources = resources_obj.get_object() if resources_obj is not None else DictionaryObject()
    if not isinstance(resources, DictionaryObject):
        raise DocumentWriteError("page resources are not a PDF dictionary")
    fonts_obj = resources.get(NameObject("/Font"))
    fonts = fonts_obj.get_object() if fonts_obj is not None else DictionaryObject()
    if not isinstance(fonts, DictionaryObject):
        raise DocumentWriteError("page font resources are not a PDF dictionary")
    key = NameObject("/TPHelvetica")
    suffix = 1
    while key in fonts:
        suffix += 1
        key = NameObject(f"/TPHelvetica{suffix}")
    fonts[key] = writer._add_object(font)
    resources[NameObject("/Font")] = fonts
    page[NameObject("/Resources")] = resources
    return str(key)


def _add_raster(
    page: PageObject, writer: PdfWriter, image: Image.Image, x: float, y: float, width: float, height: float
) -> None:
    rgb = image.convert("RGB")
    stream = DecodedStreamObject()
    stream.set_data(rgb.tobytes())
    stream[NameObject("/Type")] = NameObject("/XObject")
    stream[NameObject("/Subtype")] = NameObject("/Image")
    stream[NameObject("/Width")] = NumberObject(rgb.width)
    stream[NameObject("/Height")] = NumberObject(rgb.height)
    stream[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
    stream[NameObject("/BitsPerComponent")] = NumberObject(8)
    image_ref = writer._add_object(stream.flate_encode())
    resources_obj = page.get(NameObject("/Resources"))
    resources = resources_obj.get_object() if resources_obj is not None else DictionaryObject()
    xobj_obj = resources.get(NameObject("/XObject"))
    xobjects = xobj_obj.get_object() if xobj_obj is not None else DictionaryObject()
    key = NameObject("/TPImage")
    suffix = 1
    while key in xobjects:
        suffix += 1
        key = NameObject(f"/TPImage{suffix}")
    xobjects[key] = image_ref
    resources[NameObject("/XObject")] = xobjects
    page[NameObject("/Resources")] = resources
    content = DecodedStreamObject()
    content.set_data(f"q {width:g} 0 0 {height:g} {x:g} {y:g} cm {key} Do Q".encode("ascii"))
    _append_content(page, writer, content)


def _append_content(page: PageObject, writer: PdfWriter, stream: DecodedStreamObject) -> None:
    new_ref = writer._add_object(stream)
    existing = page.get(NameObject("/Contents"))
    if existing is None:
        page[NameObject("/Contents")] = new_ref
    elif isinstance(existing, ArrayObject):
        existing.append(new_ref)
    else:
        page[NameObject("/Contents")] = ArrayObject([existing, new_ref])


def _copy_document(reader: PdfReader) -> PdfWriter:
    writer = PdfWriter()
    for page in reader.pages:
        _add_page(writer, page)
    if reader.metadata:
        writer.add_metadata({str(k): str(v) for k, v in reader.metadata.items() if v is not None})
    return writer


def _require_simple_page_coordinates(page: PageObject) -> None:
    if int(page.get("/Rotate", 0)) % 360 != 0:
        raise UnsupportedDocumentError("text/image placement currently supports pages with zero rotation")
    crop = page.get("/CropBox")
    if crop is not None and tuple(float(x) for x in crop) != tuple(float(x) for x in page.mediabox):
        raise UnsupportedDocumentError("text/image placement currently supports pages without a crop box")


def _decode_image(path: Path) -> Image.Image:
    if path.stat().st_size > MAX_IMAGE_INPUT_BYTES:
        raise DocumentOpenError("image exceeds the configured input size limit")
    return _decode_image_bytes(path.read_bytes())


def _decode_image_bytes(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as source:
                if source.format not in {"PNG", "JPEG"}:
                    raise ValueError("only PNG and JPEG images are supported")
                pixels = source.width * source.height
                if not 1 <= pixels <= MAX_IMAGE_PIXELS:
                    raise ValueError(f"image must contain no more than {MAX_IMAGE_PIXELS} pixels")
                source.load()
                oriented = ImageOps.exif_transpose(source)
                rgba = oriented.convert("RGBA")
                background = Image.new("RGBA", rgba.size, "white")
                return Image.alpha_composite(background, rgba).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise DocumentOpenError("image could not be decoded within the configured limits") from exc


def _approved_image_path(path: Path, roots: Sequence[Path]) -> Path:
    candidate = Path(path).expanduser().resolve(strict=True)
    approved = tuple(Path(root).expanduser().resolve(strict=True) for root in roots)
    if not any(candidate == root or root in candidate.parents for root in approved):
        raise DocumentWriteError("image path is outside the approved file roots")
    if not candidate.is_file():
        raise DocumentOpenError("image path is not a file")
    return candidate


def _validate_overlay(text: str, x: float, y: float, font_size: float) -> None:
    if not isinstance(text, str) or len(text.encode("utf-8")) > 100_000:
        raise ValueError("text must be UTF-8 and no larger than 100 KB")
    if any(char not in "\n\r\t" and ord(char) < 32 for char in text):
        raise ValueError("text contains unsupported control characters")
    try:
        text.encode("cp1252")
    except UnicodeEncodeError as exc:
        raise ValueError(f"text contains a character outside Windows-1252: U+{ord(exc.object[exc.start]):04X}") from exc
    _validate_coordinate(x, "x")
    _validate_coordinate(y, "y")
    _validate_font_size(font_size)


def _validate_coordinate(value: float, label: str, *, positive: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    if positive and value <= 0 or not positive and abs(value) > _MAX_SIDE:
        raise ValueError(f"{label} is outside its supported range")


def _validate_page_size(width: float, height: float) -> None:
    if any(
        isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not 3 <= x <= _MAX_SIDE
        for x in (width, height)
    ):
        raise ValueError("page width and height must be between 3 and 14400 points")


def _validate_font_size(size: float) -> None:
    if isinstance(size, bool) or not isinstance(size, (int, float)) or not math.isfinite(size) or not 1 <= size <= 200:
        raise ValueError("font size must be between 1 and 200 points")
