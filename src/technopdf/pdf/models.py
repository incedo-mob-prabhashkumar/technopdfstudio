"""Initial immutable document metadata models; these are not full PDF object models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class PdfPageInfo:
    """Metadata for one page; page_number is one-based at the public boundary."""

    page_number: int
    width_points: float
    height_points: float
    rotation_degrees: int = 0

    def __post_init__(self) -> None:
        if self.page_number < 1:
            raise ValueError("page_number must be one-based")
        if self.width_points <= 0 or self.height_points <= 0:
            raise ValueError("page dimensions must be positive")
        if self.rotation_degrees % 90 != 0:
            raise ValueError("rotation_degrees must be a multiple of 90")


@dataclass(frozen=True, slots=True)
class PdfDocumentInfo:
    """Read-only summary of an opened PDF, separate from backend-specific objects."""

    source_path: Path | None
    page_count: int
    title: str | None = None
    author: str | None = None
    is_encrypted: bool = False
    is_signed: bool = False

    def __post_init__(self) -> None:
        if self.page_count < 0:
            raise ValueError("page_count cannot be negative")
