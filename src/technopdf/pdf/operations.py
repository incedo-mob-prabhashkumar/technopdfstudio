"""Bounded, one-based PDF organization operations using pypdf.

This adapter intentionally supports ordinary, unencrypted documents. It refuses
rewrites that could discard signatures, forms, attachments, annotations, actions,
bookmarks, labels, named destinations, tagged structure, or article threads.
PDFCraft's richer object importer is not reimplemented here.
"""

from __future__ import annotations

import os
import tempfile
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfReader, PdfWriter
from pypdf._page import PageObject
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject

from technopdf.errors import DocumentOpenError, DocumentWriteError, InvalidPageError

MAX_INPUT_BYTES = 1_073_741_824
MAX_OUTPUT_BYTES = 1_073_741_824
MAX_PAGES = 100_000
MAX_MERGE_SOURCES = 100
MAX_SIGNATURE_TREE_OBJECTS = 100_000
MAX_WORKING_REVISIONS = 100
MAX_SESSION_BYTES = 2_147_483_648


class UnsupportedDocumentError(DocumentWriteError):
    """A security or document structure cannot be safely preserved by pypdf."""


@dataclass(frozen=True, slots=True)
class PageRange:
    """Inclusive, one-based page range."""

    first_page: int
    last_page: int

    def __post_init__(self) -> None:
        if isinstance(self.first_page, bool) or isinstance(self.last_page, bool):
            raise ValueError("page numbers must be integers")
        if not isinstance(self.first_page, int) or not isinstance(self.last_page, int):
            raise ValueError("page numbers must be integers")
        if self.first_page < 1 or self.last_page < self.first_page:
            raise ValueError("page range must be an ordered, positive one-based range")

    def page_numbers(self) -> tuple[int, ...]:
        return tuple(range(self.first_page, self.last_page + 1))


@dataclass(frozen=True, slots=True)
class OperationResult:
    """A validated output document and its page count."""

    destination: Path
    page_count: int


@dataclass(frozen=True, slots=True)
class InspectPdfRequest:
    source: Path
    approved_read_roots: tuple[Path, ...]
    password: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class MergePdfRequest:
    sources: tuple[Path, ...]
    destination: Path
    approved_read_roots: tuple[Path, ...]
    approved_write_roots: tuple[Path, ...]
    overwrite: bool = False


@dataclass(frozen=True, slots=True)
class SplitPdfRequest:
    source: Path
    output_directory: Path
    approved_read_roots: tuple[Path, ...]
    approved_write_roots: tuple[Path, ...]
    ranges: tuple[PageRange, ...] | None = None


@dataclass(frozen=True, slots=True)
class PageSelectionRequest:
    source: Path
    destination: Path
    page_numbers: tuple[int, ...]
    approved_read_roots: tuple[Path, ...]
    approved_write_roots: tuple[Path, ...]
    overwrite: bool = False


@dataclass(frozen=True, slots=True)
class RotatePagesRequest(PageSelectionRequest):
    degrees: int = 90


@dataclass(frozen=True, slots=True)
class DocumentInspection:
    """Basic metadata that is safe to expose without backend objects."""

    source_path: Path
    page_count: int | None
    title: str | None
    author: str | None
    pages: tuple[tuple[int, float, float, int], ...]
    has_signatures: bool | None
    is_encrypted: bool


class ManagedPdfSession:
    """Copy-on-write working revision that never mutates the selected source.

    The caller supplies an existing working directory under an approved write
    root. Each successful operation publishes a new validated revision; failure
    leaves ``current_path`` pointing at the previous valid revision. ``save_as``
    copies only to an explicitly approved destination.
    """

    def __init__(
        self,
        source: Path,
        *,
        approved_read_roots: Sequence[Path],
        approved_write_roots: Sequence[Path],
        working_directory: Path,
    ) -> None:
        self.source_path = _approved_path(source, approved_read_roots, must_exist=True)
        working_root = _approved_path(working_directory, approved_write_roots, must_exist=True)
        if not working_root.is_dir():
            raise DocumentWriteError("working directory must be an existing directory")
        if self.source_path.stat().st_size > MAX_INPUT_BYTES:
            raise DocumentOpenError("PDF exceeds the configured input size limit")
        self._read_roots = (*approved_read_roots, working_root)
        self._write_roots = (*approved_write_roots, working_root)
        self._temporary = TemporaryDirectory(prefix="technopdf-session-", dir=working_root)
        self._workspace = Path(self._temporary.name).resolve(strict=True)
        self._revision = 0
        self._history_index = 0
        self._saved_revision = 0
        self._lock = threading.RLock()
        self._closed = False
        self.current_path = self._workspace / "revision-000.pdf"
        try:
            _copy_source_revision(self.source_path, self.current_path)
            self._revisions = [self.current_path]
        except Exception:
            self._temporary.cleanup()
            self._closed = True
            raise

    @property
    def is_modified(self) -> bool:
        with self._lock:
            return self._history_index != self._saved_revision

    @property
    def revision(self) -> int:
        with self._lock:
            self._ensure_open()
            return self._revision

    @property
    def can_undo(self) -> bool:
        return not self._closed and self._history_index > 0

    @property
    def can_redo(self) -> bool:
        return not self._closed and self._history_index + 1 < len(self._revisions)

    @property
    def page_count(self) -> int:
        self._ensure_open()
        try:
            reader = PdfReader(self.current_path, strict=False)
            if reader.is_encrypted:
                return 0
            return len(reader.pages)
        except Exception as exc:
            raise DocumentOpenError("working PDF revision could not be inspected") from exc

    def apply(
        self,
        operation: Callable[..., OperationResult],
        *args: object,
        expected_revision: int | None = None,
        **kwargs: object,
    ) -> OperationResult:
        """Apply a unary page operation to a new revision transactionally."""
        with self._lock:
            self._ensure_open()
            self._check_revision(expected_revision)
            if self._history_index + 1 >= MAX_WORKING_REVISIONS:
                raise DocumentWriteError("working revision limit reached")
            next_revision = self._history_index + 1
            destination = self._workspace / f"revision-{self._revision + 1:03}.pdf"
            result = operation(
                self.current_path,
                destination,
                *args,
                approved_read_roots=self._read_roots,
                approved_write_roots=self._write_roots,
                **kwargs,
            )
            retained_bytes = sum(path.stat().st_size for path in self._revisions[: self._history_index + 1])
            if retained_bytes + result.destination.stat().st_size > MAX_SESSION_BYTES:
                result.destination.unlink(missing_ok=True)
                raise DocumentWriteError("working revision storage limit reached")
            for stale in self._revisions[next_revision:]:
                stale.unlink(missing_ok=True)
            if self._saved_revision >= next_revision:
                self._saved_revision = -1
            self._revisions = self._revisions[:next_revision] + [result.destination]
            self._revision += 1
            self._history_index = next_revision
            self.current_path = result.destination
            return result

    def undo(self, *, expected_revision: int | None = None) -> int:
        with self._lock:
            self._ensure_open()
            self._check_revision(expected_revision)
            if not self.can_undo:
                raise DocumentWriteError("nothing to undo")
            self._history_index -= 1
            self._revision += 1
            self.current_path = self._revisions[self._history_index]
            return self._history_index

    def redo(self, *, expected_revision: int | None = None) -> int:
        with self._lock:
            self._ensure_open()
            self._check_revision(expected_revision)
            if not self.can_redo:
                raise DocumentWriteError("nothing to redo")
            self._history_index += 1
            self._revision += 1
            self.current_path = self._revisions[self._history_index]
            return self._history_index

    def _check_revision(self, expected_revision: int | None) -> None:
        if expected_revision is not None and expected_revision != self._revision:
            raise DocumentWriteError("document revision is stale")

    def save_as(
        self,
        destination: Path,
        *,
        approved_write_roots: Sequence[Path] | None = None,
        overwrite: bool = False,
    ) -> Path:
        """Atomically save the current valid revision to a distinct approved path."""
        with self._lock:
            self._ensure_open()
            roots = (*self._write_roots, *(approved_write_roots or ()))
            output = _approved_path(destination, roots, must_exist=False)
            if output == self.source_path:
                raise DocumentWriteError("Save As destination must differ from the original source")
            _copy_validated_atomic(self.current_path, output, overwrite=overwrite)
            self._saved_revision = self._history_index
            return output

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._temporary.cleanup()

    def _ensure_open(self) -> None:
        if self._closed:
            raise DocumentWriteError("working PDF session is closed")

    def __enter__(self) -> ManagedPdfSession:
        self._ensure_open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def inspect_pdf(path: Path, *, approved_read_roots: Sequence[Path], password: str | None = None) -> DocumentInspection:
    """Read metadata; protected PDFs report unknown page/security fields without a password."""
    path = _approved_path(path, approved_read_roots, must_exist=True)
    try:
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise DocumentOpenError("PDF exceeds the configured input size limit")
        reader = PdfReader(path, strict=False)
        encrypted = reader.is_encrypted
        if encrypted and password is None:
            return DocumentInspection(path, None, None, None, (), None, True)
        if encrypted and not reader.decrypt(password or ""):
            raise DocumentOpenError("PDF password was rejected")
        if not reader.pages or len(reader.pages) > MAX_PAGES:
            raise DocumentOpenError("PDF has no readable pages or exceeds the configured page limit")
        signed = _has_signatures(reader)
        pages = tuple(
            (
                index + 1,
                float(page.mediabox.width),
                float(page.mediabox.height),
                int(page.get("/Rotate", 0)) % 360,
            )
            for index, page in enumerate(reader.pages)
        )
        metadata: Mapping[str, object] = reader.metadata or {}
        return DocumentInspection(
            source_path=path,
            page_count=len(reader.pages),
            title=_metadata_string(metadata.get("/Title")),
            author=_metadata_string(metadata.get("/Author")),
            pages=pages,
            has_signatures=signed,
            is_encrypted=encrypted,
        )
    except DocumentOpenError:
        raise
    except Exception as exc:
        raise DocumentOpenError("PDF could not be inspected") from exc


def merge_pdfs(
    sources: Sequence[Path],
    destination: Path,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Merge source PDFs in order. Document metadata is taken from the first source."""
    if len(sources) < 2:
        raise ValueError("merge requires at least two source PDFs")
    source_paths = tuple(_approved_path(source, approved_read_roots, must_exist=True) for source in sources)
    if len(source_paths) > MAX_MERGE_SOURCES:
        raise DocumentWriteError("merge exceeds the configured source count limit")
    if sum(path.stat().st_size for path in source_paths) > MAX_INPUT_BYTES:
        raise DocumentWriteError("merge inputs exceed the configured combined size limit")
    readers = [_open_reader(source) for source in source_paths]
    _ensure_safe_rewrite(readers)
    if sum(len(reader.pages) for reader in readers) > MAX_PAGES:
        raise DocumentWriteError("merged PDF exceeds the configured page limit")
    writer = PdfWriter()
    for reader in readers:
        for page in reader.pages:
            _add_page(writer, page)
    _copy_metadata(readers[0], writer)
    return _publish(writer, Path(destination), source_paths, approved_write_roots, overwrite)


def extract_pages(
    source: Path,
    destination: Path,
    page_numbers: Sequence[int],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Copy selected pages in caller order; repeated page numbers create repeated pages."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    indexes = _validate_pages(page_numbers, len(reader.pages), allow_duplicates=True)
    writer = PdfWriter()
    for index in indexes:
        _add_page(writer, reader.pages[index])
    _copy_metadata(reader, writer)
    return _publish(writer, Path(destination), (source,), approved_write_roots, overwrite)


def split_pdf(
    source: Path,
    output_directory: Path,
    ranges: Sequence[PageRange] | None = None,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> tuple[OperationResult, ...]:
    """Split by inclusive page ranges; absent ranges produce one output per page."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    if overwrite:
        raise ValueError("split outputs do not support overwrite because batch publication is transactional")
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    page_count = len(reader.pages)
    selected_ranges = tuple(ranges) if ranges is not None else tuple(PageRange(n, n) for n in range(1, page_count + 1))
    if not selected_ranges:
        raise ValueError("at least one split range is required")
    all_pages = tuple(page for page_range in selected_ranges for page in page_range.page_numbers())
    _validate_pages(all_pages, page_count, allow_duplicates=True)
    directory = _resolved_directory(output_directory, approved_write_roots)
    stem = Path(source).stem
    results: list[OperationResult] = []
    try:
        for index, page_range in enumerate(selected_ranges, start=1):
            destination = directory / f"{stem}_part_{index:03d}.pdf"
            writer = PdfWriter()
            for page_number in page_range.page_numbers():
                _add_page(writer, reader.pages[page_number - 1])
            _copy_metadata(reader, writer)
            results.append(_publish(writer, destination, (source,), approved_write_roots, False))
        return tuple(results)
    except Exception:
        for result in results:
            result.destination.unlink(missing_ok=True)
        raise


def rotate_pages(
    source: Path,
    destination: Path,
    page_numbers: Sequence[int],
    degrees: int,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Rotate selected pages clockwise by a multiple of 90 degrees."""
    if isinstance(degrees, bool) or not isinstance(degrees, int) or degrees % 90:
        raise ValueError("rotation must be an integer multiple of 90 degrees")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    indexes = _validate_pages(page_numbers, len(reader.pages), allow_duplicates=False)
    writer = _copy_all(reader)
    delta = degrees % 360
    for index in indexes:
        writer.pages[index].rotate(delta)
    return _publish(writer, Path(destination), (source,), approved_write_roots, overwrite)


def insert_blank_page(
    source: Path,
    destination: Path,
    at: int,
    width: float | None = None,
    height: float | None = None,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Insert a blank page before one-based position ``at`` (or append at count + 1)."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    if isinstance(at, bool) or not isinstance(at, int) or not 1 <= at <= len(reader.pages) + 1:
        raise InvalidPageError(f"insertion position must be in 1..{len(reader.pages) + 1}")
    near = reader.pages[at - 1] if at <= len(reader.pages) else (reader.pages[0] if reader.pages else None)
    page_width = float(width if width is not None else (near.mediabox.width if near else 612.0))
    page_height = float(height if height is not None else (near.mediabox.height if near else 792.0))
    if not (3.0 <= page_width <= 14400.0 and 3.0 <= page_height <= 14400.0):
        raise ValueError("page width and height must be between 3 and 14400 points")
    if len(reader.pages) >= 10000:
        raise DocumentWriteError("document exceeds the configured page limit")
    writer = _copy_all(reader)
    writer.insert_blank_page(width=page_width, height=page_height, index=at - 1)
    _copy_metadata(reader, writer)
    return _publish(writer, Path(destination), (source,), approved_write_roots, overwrite)


def create_blank_pdf(
    destination: Path,
    width: float,
    height: float,
    pages: int,
    *,
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Create a validated blank PDF with explicit point dimensions and page count."""
    if (
        isinstance(width, bool)
        or isinstance(height, bool)
        or not isinstance(width, (int, float))
        or not isinstance(height, (int, float))
        or not 3 <= width <= 14400
        or not 3 <= height <= 14400
    ):
        raise ValueError("page width and height must be between 3 and 14400 points")
    if isinstance(pages, bool) or not isinstance(pages, int) or not 1 <= pages <= 10000:
        raise ValueError("page count must be between 1 and 10000")
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=float(width), height=float(height))
    return _publish(writer, Path(destination), (), approved_write_roots, overwrite)


def duplicate_pages(
    source: Path,
    destination: Path,
    page_numbers: Sequence[int],
    at: int,
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Duplicate selected one-based pages, inserting copies at one-based position ``at``."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    indexes = _validate_pages(page_numbers, len(reader.pages), allow_duplicates=False)
    if isinstance(at, bool) or not isinstance(at, int) or not 1 <= at <= len(reader.pages) + 1:
        raise InvalidPageError(f"insertion position must be in 1..{len(reader.pages) + 1}")
    if len(reader.pages) + len(indexes) > 10000:
        raise DocumentWriteError("document exceeds the configured page limit")
    writer = PdfWriter()
    insertion = at - 1
    for index in range(len(reader.pages) + 1):
        if index == insertion:
            for selected in indexes:
                _add_page(writer, reader.pages[selected])
        if index < len(reader.pages):
            _add_page(writer, reader.pages[index])
    _copy_metadata(reader, writer)
    return _publish(writer, Path(destination), (source,), approved_write_roots, overwrite)


def delete_pages(
    source: Path,
    destination: Path,
    page_numbers: Sequence[int],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Delete selected one-based pages; duplicate targets are treated as one page."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    indexes = _validate_pages(page_numbers, len(reader.pages), allow_duplicates=True)
    unique = set(indexes)
    if len(unique) == len(reader.pages):
        raise ValueError("cannot delete every page from a PDF")
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index not in unique:
            _add_page(writer, page)
    _copy_metadata(reader, writer)
    return _publish(writer, Path(destination), (source,), approved_write_roots, overwrite)


def reorder_pages(
    source: Path,
    destination: Path,
    page_order: Sequence[int],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Write pages in the specified one-based order; repeats intentionally duplicate pages."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    _ensure_safe_rewrite((reader,))
    indexes = _validate_pages(page_order, len(reader.pages), allow_duplicates=True)
    writer = PdfWriter()
    for index in indexes:
        _add_page(writer, reader.pages[index])
    _copy_metadata(reader, writer)
    return _publish(writer, Path(destination), (source,), approved_write_roots, overwrite)


def export_pages(
    source: Path,
    destination: Path,
    page_numbers: Sequence[int],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Export selected pages to a new PDF, preserving their requested sequence."""
    return extract_pages(
        source,
        destination,
        page_numbers,
        approved_read_roots=approved_read_roots,
        approved_write_roots=approved_write_roots,
        overwrite=overwrite,
    )


def _open_reader(path: Path) -> PdfReader:
    resolved = Path(path)
    try:
        if resolved.stat().st_size > MAX_INPUT_BYTES:
            raise DocumentOpenError("PDF exceeds the configured input size limit")
        reader = PdfReader(resolved, strict=False)
        if reader.is_encrypted:
            raise UnsupportedDocumentError("Encrypted PDFs are not rewritten by this operation backend")
        if not reader.pages:
            raise DocumentOpenError("PDF has no readable pages")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentOpenError("PDF exceeds the configured page limit")
        return reader
    except (DocumentOpenError, UnsupportedDocumentError):
        raise
    except Exception as exc:
        raise DocumentOpenError("PDF could not be parsed") from exc


def _ensure_safe_rewrite(readers: Iterable[PdfReader]) -> None:
    """Refuse structures this dependency-replacement adapter cannot preserve."""
    for reader in readers:
        if _has_signatures(reader):
            raise UnsupportedDocumentError("Signed PDFs cannot be rewritten because rewriting invalidates signatures")
        root = reader.trailer.get("/Root")
        if root is None:
            continue
        root_object = root.get_object()
        if root_object.get("/AcroForm") is not None:
            raise UnsupportedDocumentError("Interactive forms are not rewritten by this operation backend")
        names = root_object.get("/Names")
        names_dict = names.get_object() if names is not None else DictionaryObject()
        if (
            root_object.get("/EmbeddedFiles") is not None
            or root_object.get("/AF") is not None
            or names_dict.get("/EmbeddedFiles") is not None
        ):
            raise UnsupportedDocumentError("Embedded files are not preserved by this operation backend")
        unsupported_catalog_entries = (
            "/Outlines",
            "/PageLabels",
            "/OpenAction",
            "/AA",
            "/StructTreeRoot",
            "/Threads",
        )
        if any(root_object.get(name) is not None for name in unsupported_catalog_entries):
            raise UnsupportedDocumentError("Bookmarks, labels, actions, tagged structure, or threads are not preserved")
        if names_dict.get("/Dests") is not None or names_dict.get("/JavaScript") is not None:
            raise UnsupportedDocumentError("Named destinations or embedded JavaScript are not preserved")
        if any(page.get("/Annots") is not None for page in reader.pages):
            raise UnsupportedDocumentError("Page annotations and links are not rewritten by this operation backend")


def _has_signatures(reader: PdfReader) -> bool:
    root = reader.trailer.get("/Root")
    if root is None:
        return False
    catalog = root.get_object()
    permissions = catalog.get("/Perms")
    if permissions is not None:
        permission_dict = permissions.get_object()
        if permission_dict.get("/DocMDP") is not None or permission_dict.get("/UR3") is not None:
            return True
    acroform = catalog.get("/AcroForm")
    if acroform is None:
        return False
    stack = list(acroform.get_object().get("/Fields", []))
    seen: set[tuple[int, int] | int] = set()
    visits = 0
    while stack:
        ref = stack.pop()
        if isinstance(ref, IndirectObject):
            key: tuple[int, int] | int = (ref.idnum, ref.generation)
        else:
            key = id(ref)
        if key in seen:
            continue
        seen.add(key)
        visits += 1
        if visits > MAX_SIGNATURE_TREE_OBJECTS:
            raise DocumentOpenError("PDF form tree exceeds the inspection limit")
        field = ref.get_object()
        if not isinstance(field, DictionaryObject):
            continue
        if field.get("/FT") == "/Sig":
            return True
        value = field.get("/V")
        if value is not None:
            value_object = value.get_object()
            if isinstance(value_object, DictionaryObject) and value_object.get("/Type") == "/Sig":
                return True
        kids = field.get("/Kids")
        if isinstance(kids, ArrayObject):
            stack.extend(kids)
    return False


def _validate_pages(page_numbers: Sequence[int], page_count: int, *, allow_duplicates: bool) -> tuple[int, ...]:
    if not page_numbers:
        raise ValueError("at least one page number is required")
    indexes: list[int] = []
    seen: set[int] = set()
    for page_number in page_numbers:
        if isinstance(page_number, bool) or not isinstance(page_number, int):
            raise InvalidPageError("page numbers must be integers")
        if not 1 <= page_number <= page_count:
            raise InvalidPageError(f"page number {page_number} is outside 1..{page_count}")
        index = page_number - 1
        if not allow_duplicates and index in seen:
            continue
        indexes.append(index)
        seen.add(index)
    return tuple(indexes)


def _copy_all(reader: PdfReader) -> PdfWriter:
    writer = PdfWriter()
    for page in reader.pages:
        _add_page(writer, page)
    _copy_metadata(reader, writer)
    return writer


def _add_page(writer: PdfWriter, page: PageObject) -> None:
    """Materialize the nearest inherited PDF page-tree attributes before import."""
    inheritable = ("/Resources", "/MediaBox", "/CropBox", "/Rotate")
    parent = page.raw_get("/Parent")
    seen: set[tuple[int, int] | int] = set()
    depth = 0
    while parent is not None:
        if isinstance(parent, IndirectObject):
            key: tuple[int, int] | int = (parent.idnum, parent.generation)
        else:
            key = id(parent)
        if key in seen:
            raise DocumentOpenError("cyclic PDF page tree encountered")
        seen.add(key)
        depth += 1
        if depth > 1_000_000:
            raise DocumentOpenError("PDF page tree exceeds the traversal limit")
        parent_object = parent.get_object()
        if not isinstance(parent_object, DictionaryObject):
            raise DocumentOpenError("PDF page tree contains an invalid parent node")
        for name in inheritable:
            key_name = NameObject(name)
            if key_name not in page and key_name in parent_object:
                page[key_name] = parent_object.raw_get(key_name)
        if all(NameObject(name) in page for name in inheritable):
            break
        parent = parent_object.raw_get("/Parent") if "/Parent" in parent_object else None
    writer.add_page(page)


def _copy_metadata(reader: PdfReader, writer: PdfWriter) -> None:
    metadata = reader.metadata
    if metadata:
        clean = {str(key): str(value) for key, value in metadata.items() if value is not None}
        if clean:
            writer.add_metadata(clean)


def _publish(
    writer: PdfWriter,
    destination: Path,
    sources: Sequence[Path],
    approved_roots: Sequence[Path],
    overwrite: bool,
) -> OperationResult:
    destination_path = _approved_path(destination, approved_roots, must_exist=False)
    if not destination_path.parent.is_dir():
        raise DocumentWriteError("output directory must already exist")
    source_paths = {Path(source).expanduser().resolve() for source in sources}
    if destination_path in source_paths:
        raise DocumentWriteError("output path must differ from every source PDF")
    if destination_path.exists() and not overwrite:
        raise DocumentWriteError("output already exists; set overwrite=True to replace it")

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination_path.stem}.", suffix=".tmp.pdf", dir=destination_path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            writer.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        size = temporary_path.stat().st_size
        if size > MAX_OUTPUT_BYTES:
            raise DocumentWriteError("output PDF exceeds the configured size limit")
        validated = PdfReader(temporary_path, strict=True)
        if validated.is_encrypted or not validated.pages or len(validated.pages) > MAX_PAGES:
            raise DocumentWriteError("generated PDF failed structural validation")
        count = len(validated.pages)
        if overwrite:
            os.replace(temporary_path, destination_path)
        else:
            # Windows rename is atomic and refuses to replace an existing destination.
            # POSIX hard-link publication provides the same no-clobber guarantee.
            if os.name == "nt":
                os.rename(temporary_path, destination_path)
            else:
                os.link(temporary_path, destination_path)
                temporary_path.unlink()
        return OperationResult(destination_path, count)
    except FileExistsError as exc:
        raise DocumentWriteError("output already exists; refusing to overwrite it") from exc
    except DocumentWriteError:
        raise
    except Exception as exc:
        raise DocumentWriteError("PDF output could not be validated or published") from exc
    finally:
        temporary_path.unlink(missing_ok=True)


def _resolved_directory(path: Path, approved_roots: Sequence[Path]) -> Path:
    resolved = _approved_path(path, approved_roots, must_exist=True)
    if not resolved.is_dir():
        raise DocumentWriteError("split output path must be an existing directory")
    return resolved


def _approved_path(path: Path, approved_roots: Sequence[Path], *, must_exist: bool) -> Path:
    if not approved_roots:
        raise DocumentWriteError("at least one approved file root is required")
    candidate = Path(path).expanduser()
    try:
        if must_exist:
            candidate = candidate.resolve(strict=True)
        else:
            parent = candidate.parent.resolve(strict=True)
            candidate = parent / candidate.name
        roots = tuple(Path(root).expanduser().resolve(strict=True) for root in approved_roots)
    except OSError as exc:
        raise DocumentWriteError("PDF path or approved root could not be resolved") from exc
    if not any(candidate == root or root in candidate.parents for root in roots):
        raise DocumentWriteError("PDF path is outside the approved file roots")
    return candidate


def _copy_source_revision(source: Path, destination: Path) -> None:
    try:
        reader = PdfReader(source, strict=False)
        if not reader.is_encrypted and (not reader.pages or len(reader.pages) > MAX_PAGES):
            raise DocumentOpenError("source PDF has no pages or exceeds the configured page limit")
        with source.open("rb") as incoming, destination.open("xb") as outgoing:
            while chunk := incoming.read(1024 * 1024):
                outgoing.write(chunk)
            outgoing.flush()
            os.fsync(outgoing.fileno())
    except DocumentOpenError:
        raise
    except Exception as exc:
        raise DocumentOpenError("source PDF could not be copied into a working revision") from exc


def _copy_validated_atomic(source: Path, destination: Path, *, overwrite: bool) -> None:
    if not destination.parent.is_dir():
        raise DocumentWriteError("Save As output directory must already exist")
    if destination.exists() and not overwrite:
        raise DocumentWriteError("Save As destination already exists; refusing to overwrite it")
    fd, temporary_name = tempfile.mkstemp(prefix=f".{destination.stem}.", suffix=".tmp.pdf", dir=destination.parent)
    temporary = Path(temporary_name)
    try:
        with source.open("rb") as incoming, os.fdopen(fd, "wb") as outgoing:
            while chunk := incoming.read(1024 * 1024):
                outgoing.write(chunk)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        if temporary.stat().st_size > MAX_OUTPUT_BYTES:
            raise DocumentWriteError("Save As output exceeds the configured size limit")
        validated = PdfReader(temporary, strict=True)
        if not validated.is_encrypted and (not validated.pages or len(validated.pages) > MAX_PAGES):
            raise DocumentWriteError("Save As PDF failed structural validation")
        if overwrite:
            os.replace(temporary, destination)
        elif os.name == "nt":
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
            temporary.unlink()
    except FileExistsError as exc:
        raise DocumentWriteError("Save As destination appeared during save; refusing to overwrite") from exc
    except DocumentWriteError:
        raise
    except Exception as exc:
        raise DocumentWriteError("Save As output could not be validated or published") from exc
    finally:
        temporary.unlink(missing_ok=True)


def _metadata_string(value: object) -> str | None:
    return str(value) if value else None
