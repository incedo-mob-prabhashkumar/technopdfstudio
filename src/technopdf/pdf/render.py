"""Serialized pypdfium2 adapter for safe, bounded page rendering.

PDFium handles are native resources and are not shared with callers. Every native
operation is serialized process-wide; callers receive independent PNG byte strings.
"""

from __future__ import annotations

import io
import math
import threading
from pathlib import Path

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image
from pypdf import PdfReader

from technopdf.errors import DocumentOpenError, InvalidPageError
from technopdf.pdf.models import PdfDocumentInfo, PdfPageInfo

_PDFIUM_LOCK = threading.RLock()


class PdfiumRenderer:
    """Read-only PDFium document with explicit close and bounded PNG rendering."""

    def __init__(
        self,
        path: Path,
        password: str | None = None,
        *,
        max_page_dimension: int = 16_384,
        max_page_pixels: int = 100_000_000,
        max_file_bytes: int = 1_073_741_824,
    ) -> None:
        if max_page_dimension < 1 or max_page_pixels < 1 or max_file_bytes < 1:
            raise ValueError("render limits must be positive")
        self._path = path.expanduser().resolve()
        self._max_page_dimension = max_page_dimension
        self._max_page_pixels = max_page_pixels
        self._document: pdfium.PdfDocument | None = None
        document: pdfium.PdfDocument | None = None
        try:
            if self._path.stat().st_size > max_file_bytes:
                raise DocumentOpenError("PDF exceeds the configured file size limit")
            with _PDFIUM_LOCK:
                document = pdfium.PdfDocument(self._path, password=password)
                page_count = len(document)
                metadata = document.get_metadata_dict(skip_empty=True)
                encrypted = PdfReader(self._path, strict=False).is_encrypted
            self._document = document
            self._info = PdfDocumentInfo(
                source_path=self._path,
                page_count=page_count,
                title=_clean_metadata(metadata.get("Title")),
                author=_clean_metadata(metadata.get("Author")),
                is_encrypted=encrypted,
            )
        except DocumentOpenError:
            if document is not None:
                with _PDFIUM_LOCK:
                    document.close()
            raise
        except (OSError, pdfium.PdfiumError, ValueError, RuntimeError) as exc:
            if document is not None:
                with _PDFIUM_LOCK:
                    document.close()
            raise DocumentOpenError("PDF could not be opened or is invalid") from exc

    @property
    def info(self) -> PdfDocumentInfo:
        """Return immutable metadata captured when the document was opened."""
        self._ensure_open()
        return self._info

    def page_info(self, page_number: int) -> PdfPageInfo:
        """Return displayed page size and rotation for a one-based page number."""
        with _PDFIUM_LOCK:
            document = self._ensure_open()
            page = self._load_page(document, page_number)
            try:
                width, height = page.get_size()
                rotation = page.get_rotation()
            finally:
                page.close()
        return PdfPageInfo(page_number, float(width), float(height), int(rotation))

    def render_page(self, page_number: int, scale: float = 1.0) -> bytes:
        """Render a one-based page to PNG bytes at pixels-per-PDF-point scale."""
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("scale must be a finite positive number")
        with _PDFIUM_LOCK:
            document = self._ensure_open()
            page = self._load_page(document, page_number)
            bitmap = None
            try:
                width_points, height_points = page.get_size()
                width_px = math.ceil(width_points * scale)
                height_px = math.ceil(height_points * scale)
                self._validate_dimensions(width_px, height_px)
                bitmap = page.render(scale=scale, rotation=0, crop=(0, 0, 0, 0))
                # PDFium's PIL view may share native bitmap memory; copy before closing it.
                image = bitmap.to_pil().copy()
                return _encode_png(image)
            except (pdfium.PdfiumError, OSError, ValueError, OverflowError) as exc:
                if isinstance(exc, ValueError) and str(exc).startswith("render exceeds"):
                    raise
                raise DocumentOpenError("PDF page could not be rendered") from exc
            finally:
                try:
                    if bitmap is not None:
                        bitmap.close()
                finally:
                    page.close()

    def render_thumbnail(self, page_number: int, max_dimension: int = 240) -> bytes:
        """Render a proportional thumbnail whose longest edge is bounded."""
        if max_dimension < 1:
            raise ValueError("max_dimension must be positive")
        page = self.page_info(page_number)
        scale = min(max_dimension / page.width_points, max_dimension / page.height_points)
        return self.render_page(page_number, scale)

    def close(self) -> None:
        """Close the native document immediately; safe to call more than once."""
        with _PDFIUM_LOCK:
            document, self._document = self._document, None
            if document is not None:
                document.close()

    def __enter__(self) -> PdfiumRenderer:
        self._ensure_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _ensure_open(self) -> pdfium.PdfDocument:
        if self._document is None:
            raise DocumentOpenError("PDF document is closed")
        return self._document

    @staticmethod
    def _load_page(document: pdfium.PdfDocument, page_number: int) -> pdfium.PdfPage:
        if isinstance(page_number, bool) or not isinstance(page_number, int) or not 1 <= page_number <= len(document):
            raise InvalidPageError(f"page number {page_number!r} is outside the document")
        return document[page_number - 1]

    def _validate_dimensions(self, width: int, height: int) -> None:
        if width < 1 or height < 1 or width > self._max_page_dimension or height > self._max_page_dimension:
            raise ValueError("render exceeds the configured dimension limit")
        if width * height > self._max_page_pixels:
            raise ValueError("render exceeds the configured pixel limit")


def _clean_metadata(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _encode_png(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=False)
    return output.getvalue()
