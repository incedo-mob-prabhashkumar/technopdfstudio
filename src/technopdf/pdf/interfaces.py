"""Backend protocols that keep PDF libraries replaceable and the UI independent."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from technopdf.pdf.models import PdfDocumentInfo


@runtime_checkable
class PdfDocumentReader(Protocol):
    """Read-only access to a document through a backend adapter."""

    @property
    def info(self) -> PdfDocumentInfo: ...

    def page_text(self, page_number: int) -> str: ...


@runtime_checkable
class PdfDocumentWriter(Protocol):
    """Write a new PDF to an explicit destination; adapters may rewrite the whole file."""

    def save_as(self, destination: Path) -> Path: ...


@runtime_checkable
class PageRenderer(Protocol):
    """Render a one-based page into a pixel buffer at a requested scale."""

    def render_page(self, page_number: int, scale: float) -> bytes: ...


@runtime_checkable
class DocumentSession(Protocol):
    """Lifetime boundary for a single open document and its mutations."""

    @property
    def info(self) -> PdfDocumentInfo: ...

    @property
    def is_modified(self) -> bool: ...

    def close(self) -> None: ...
