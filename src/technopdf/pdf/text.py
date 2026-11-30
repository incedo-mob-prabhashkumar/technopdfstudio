"""Bounded local text extraction and search, including password-authenticated reads."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from technopdf.errors import DocumentOpenError, DocumentWriteError
from technopdf.pdf.operations import MAX_INPUT_BYTES, MAX_PAGES, _approved_path, _validate_pages

MAX_EXTRACTED_TEXT_CHARS = 20_000_000


@dataclass(frozen=True, slots=True)
class PageText:
    """Text for a page; ``has_text_layer=False`` is expected for scanned/blank pages."""

    page_number: int
    text: str
    has_text_layer: bool


@dataclass(frozen=True, slots=True)
class TextSearchResult:
    """One page hit with its one-based page number and a short context excerpt."""

    page_number: int
    snippet: str
    match_count: int


def extract_page_text(
    source: Path,
    page_number: int,
    *,
    approved_read_roots: Sequence[Path],
    password: str | None = None,
) -> PageText:
    """Extract text from one public one-based page number."""
    reader = _reader(source, approved_read_roots, password=password)
    index = _validate_pages((page_number,), len(reader.pages), allow_duplicates=False)[0]
    text = _extract(reader, index)
    return PageText(page_number, text, bool(text.strip()))


def extract_document_text(
    source: Path,
    *,
    approved_read_roots: Sequence[Path],
    page_numbers: Sequence[int] | None = None,
    password: str | None = None,
) -> tuple[PageText, ...]:
    """Extract document or selected page text; returns one result for each selected page."""
    reader = _reader(source, approved_read_roots, password=password)
    numbers = tuple(page_numbers) if page_numbers is not None else tuple(range(1, len(reader.pages) + 1))
    indexes = _validate_pages(numbers, len(reader.pages), allow_duplicates=True)
    results = []
    total_chars = 0
    for index in indexes:
        text = _extract(reader, index)
        total_chars += len(text)
        if total_chars > MAX_EXTRACTED_TEXT_CHARS:
            raise DocumentOpenError("document text exceeds the configured extraction limit")
        results.append(PageText(index + 1, text, bool(text.strip())))
    return tuple(results)


def find_text(
    source: Path,
    query: str,
    *,
    approved_read_roots: Sequence[Path],
    case_sensitive: bool = False,
    password: str | None = None,
) -> tuple[TextSearchResult, ...]:
    """Search each page and return page-numbered results, with count and matching context."""
    if not query:
        raise ValueError("search query cannot be empty")
    reader = _reader(source, approved_read_roots, password=password)
    needle = query if case_sensitive else query.casefold()
    results: list[TextSearchResult] = []
    total_chars = 0
    for index, _page in enumerate(reader.pages):
        text = _extract(reader, index)
        total_chars += len(text)
        if total_chars > MAX_EXTRACTED_TEXT_CHARS:
            raise DocumentOpenError("document search exceeds the configured text limit")
        haystack = text if case_sensitive else text.casefold()
        count = haystack.count(needle)
        if not count:
            continue
        position = haystack.find(needle)
        start = max(0, position - 60)
        end = min(len(text), position + len(query) + 100)
        results.append(TextSearchResult(index + 1, " ".join(text[start:end].split()), count))
    return tuple(results)


def export_text(
    source: Path,
    destination: Path,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    page_numbers: Sequence[int] | None = None,
    password: str | None = None,
    overwrite: bool = False,
) -> Path:
    """Write selected/document text as UTF-8 using a same-directory atomic publication."""
    source_path = _approved_path(source, approved_read_roots, must_exist=True)
    results = extract_document_text(
        source_path,
        approved_read_roots=approved_read_roots,
        page_numbers=page_numbers,
        password=password,
    )
    output = "\f\n".join(item.text for item in results)
    destination_path = _approved_path(destination, approved_write_roots, must_exist=False)
    if destination_path == source_path:
        raise DocumentWriteError("output path must differ from the input PDF")
    if destination_path.exists() and not overwrite:
        raise DocumentWriteError("output already exists; refusing to overwrite it")
    _atomic_text(output, destination_path, overwrite=overwrite)
    return destination_path


def _reader(source: Path, approved_read_roots: Sequence[Path], *, password: str | None = None) -> PdfReader:
    approved = _approved_path(source, approved_read_roots, must_exist=True)
    try:
        if approved.stat().st_size > MAX_INPUT_BYTES:
            raise DocumentOpenError("PDF exceeds the configured input size limit")
        reader = PdfReader(approved, strict=False)
        if reader.is_encrypted and password is None:
            raise DocumentOpenError("PDF password is required for text extraction")
        if reader.is_encrypted and not reader.decrypt(password or ""):
            raise DocumentOpenError("PDF password was rejected")
        if not reader.pages or len(reader.pages) > MAX_PAGES:
            raise DocumentOpenError("PDF has no readable pages or exceeds the configured page limit")
        return reader
    except DocumentOpenError:
        raise
    except Exception as exc:
        raise DocumentOpenError("PDF could not be opened for text extraction") from exc


def _extract(reader: PdfReader, index: int) -> str:
    try:
        text = reader.pages[index].extract_text(extraction_mode="plain") or ""
    except Exception as exc:
        raise DocumentOpenError(f"text extraction failed for page {index + 1}") from exc
    if len(text) > MAX_EXTRACTED_TEXT_CHARS:
        raise DocumentOpenError("page text exceeds the configured extraction limit")
    return text


def _atomic_text(text: str, destination: Path, *, overwrite: bool) -> None:
    if not destination.parent.is_dir():
        raise DocumentWriteError("text output directory must already exist")
    fd, name = tempfile.mkstemp(prefix=f".{destination.stem}.", suffix=".tmp", dir=destination.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, destination)
        elif os.name == "nt":
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
            temporary.unlink()
    except FileExistsError as exc:
        raise DocumentWriteError("text output already exists; refusing to overwrite it") from exc
    except DocumentWriteError:
        raise
    except Exception as exc:
        raise DocumentWriteError("text output could not be published") from exc
    finally:
        temporary.unlink(missing_ok=True)
