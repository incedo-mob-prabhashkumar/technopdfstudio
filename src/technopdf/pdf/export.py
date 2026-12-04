"""Local text and raster export orchestration with safe file publication."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterable, Sequence
from enum import StrEnum
from pathlib import Path

from PIL import Image

from technopdf.errors import DocumentWriteError
from technopdf.pdf.operations import _approved_path, _validate_pages
from technopdf.pdf.render import PdfiumRenderer

MIN_EXPORT_DPI = 36
MAX_EXPORT_DPI = 600
MAX_EXPORTED_IMAGE_BYTES = 128 * 1024 * 1024
MAX_IMAGE_EXPORT_BATCH_BYTES = 512 * 1024 * 1024
MAX_IMAGE_EXPORT_PAGES = 1_000


class ImageFormat(StrEnum):
    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"
    BMP = "bmp"
    TIFF = "tiff"


def export_page_images(
    source: Path,
    output_directory: Path,
    page_numbers: Sequence[int],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    image_format: ImageFormat = ImageFormat.PNG,
    dpi: int = 150,
    quality: int = 95,
    password: str | None = None,
) -> tuple[Path, ...]:
    """Export selected pages as PNG/JPEG/WebP/BMP/TIFF using PDFium and Pillow.

    Filenames are stable: ``<source>_page_<one-based-page:04>.<ext>``. Existing
    outputs are refused; publishing the set is rolled back if any page fails.
    """
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not MIN_EXPORT_DPI <= dpi <= MAX_EXPORT_DPI:
        raise ValueError(f"DPI must be between {MIN_EXPORT_DPI} and {MAX_EXPORT_DPI}")
    if not isinstance(image_format, ImageFormat):
        raise ValueError("image_format must be a supported ImageFormat")
    if isinstance(quality, bool) or not isinstance(quality, int) or not 1 <= quality <= 100:
        raise ValueError("image quality must be between 1 and 100")
    source_path = _approved_path(source, approved_read_roots, must_exist=True)
    output_dir = _approved_path(output_directory, approved_write_roots, must_exist=True)
    if not output_dir.is_dir():
        raise DocumentWriteError("image output path must be an existing directory")
    extension = "jpg" if image_format is ImageFormat.JPEG else image_format.value
    with PdfiumRenderer(source_path, password=password) as renderer:
        indexes = _validate_pages(page_numbers, renderer.info.page_count, allow_duplicates=True)
        if len(indexes) != len(set(indexes)):
            raise ValueError("page numbers must be unique for image export")
        if len(indexes) > MAX_IMAGE_EXPORT_PAGES:
            raise ValueError(f"image export is limited to {MAX_IMAGE_EXPORT_PAGES} pages per batch")
        outputs = tuple(output_dir / f"{source_path.stem}_page_{index + 1:04}.{extension}" for index in indexes)
        return _publish_batch(outputs, _rendered_pages(renderer, indexes, outputs, dpi, image_format, quality))


def _encode_image(png: bytes, image_format: ImageFormat, dpi: int, quality: int) -> bytes:
    import io

    with Image.open(io.BytesIO(png)) as image:
        output = io.BytesIO()
        if image_format is ImageFormat.PNG:
            image.save(output, format="PNG", dpi=(dpi, dpi), compress_level=6)
        elif image_format is ImageFormat.JPEG:
            image.convert("RGB").save(
                output, format="JPEG", quality=quality, dpi=(dpi, dpi), subsampling=0, optimize=False
            )
        elif image_format is ImageFormat.WEBP:
            image.convert("RGB").save(output, format="WEBP", quality=quality, dpi=(dpi, dpi), method=4)
        elif image_format is ImageFormat.BMP:
            image.convert("RGB").save(output, format="BMP", dpi=(dpi, dpi))
        else:
            image.convert("RGB").save(output, format="TIFF", dpi=(dpi, dpi), compression="tiff_adobe_deflate")
        return output.getvalue()


def _rendered_pages(
    renderer: PdfiumRenderer,
    indexes: Sequence[int],
    outputs: Sequence[Path],
    dpi: int,
    image_format: ImageFormat,
    quality: int,
) -> Iterable[tuple[Path, bytes]]:
    for index, output in zip(indexes, outputs, strict=True):
        png = renderer.render_page(index + 1, dpi / 72)
        payload = _encode_image(png, image_format, dpi, quality)
        if len(payload) > MAX_EXPORTED_IMAGE_BYTES:
            raise DocumentWriteError("rendered image exceeds the configured encoded-byte limit")
        yield output, payload


def _publish_batch(outputs: Sequence[Path], files: Iterable[tuple[Path, bytes]]) -> tuple[Path, ...]:
    if any(path.exists() for path in outputs):
        raise DocumentWriteError("one or more image outputs already exist; refusing to overwrite")
    staged: list[tuple[Path, Path]] = []
    published: list[Path] = []
    completed = False
    total_bytes = 0
    try:
        for destination, payload in files:
            total_bytes += len(payload)
            if total_bytes > MAX_IMAGE_EXPORT_BATCH_BYTES:
                raise DocumentWriteError("image export exceeds the configured batch byte limit")
            fd, name = tempfile.mkstemp(
                prefix=f".{destination.stem}.", suffix=f".tmp.{destination.suffix.lstrip('.')}", dir=destination.parent
            )
            temporary = Path(name)
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            staged.append((temporary, destination))
        for temporary, destination in staged:
            if os.name == "nt":
                os.rename(temporary, destination)
            else:
                os.link(temporary, destination)
                temporary.unlink()
            published.append(destination)
        completed = True
        return tuple(published)
    except FileExistsError as exc:
        raise DocumentWriteError("image output appeared during export; refusing to overwrite") from exc
    except Exception as exc:
        if isinstance(exc, DocumentWriteError):
            raise
        raise DocumentWriteError("image export could not be published") from exc
    finally:
        for temporary, _ in staged:
            temporary.unlink(missing_ok=True)
        # Since existing outputs were refused, every published output belongs to this batch.
        if not completed:
            for destination in published:
                destination.unlink(missing_ok=True)
