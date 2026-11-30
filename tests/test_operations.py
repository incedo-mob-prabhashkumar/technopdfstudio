from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, TextStringObject

from technopdf.errors import DocumentOpenError, DocumentWriteError, InvalidPageError
from technopdf.pdf.operations import (
    ManagedPdfSession,
    PageRange,
    UnsupportedDocumentError,
    create_blank_pdf,
    delete_pages,
    duplicate_pages,
    export_pages,
    extract_pages,
    insert_blank_page,
    inspect_pdf,
    merge_pdfs,
    reorder_pages,
    rotate_pages,
    split_pdf,
)
from technopdf.pdf.render import PdfiumRenderer


def _make_pdf(path: Path, markers: list[str], sizes: list[tuple[int, int]], rotations: list[int] | None = None) -> None:
    writer = PdfWriter()
    for index, marker in enumerate(markers):
        page = writer.add_blank_page(width=sizes[index][0], height=sizes[index][1])
        if rotations and rotations[index]:
            page.rotate(rotations[index])
        font = DictionaryObject(
            {
                NameObject("/F1"): DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                    }
                )
            }
        )
        resources = DictionaryObject({NameObject("/Font"): font})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 18 Tf 50 500 Td ({marker}) Tj ET".encode("ascii"))
        page[NameObject("/Resources")] = resources
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_metadata({"/Title": "Operation fixture", "/Author": "TechnoPDF tests"})
    with path.open("wb") as output:
        writer.write(output)


def _texts(path: Path) -> list[str]:
    reader = PdfReader(path)
    return [page.extract_text() or "" for page in reader.pages]


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def fixture_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "source.pdf"
    _make_pdf(path, ["FIRST", "SECOND", "THIRD"], [(300, 500), (600, 400), (400, 700)], [0, 90, 180])
    return path


def test_inspection_and_export_nonconsecutive_pages(fixture_pdf: Path, tmp_path: Path) -> None:
    info = inspect_pdf(fixture_pdf, approved_read_roots=(tmp_path,))
    assert info.page_count == 3
    assert info.title == "Operation fixture"
    assert info.pages[1] == (2, 600.0, 400.0, 90)

    output = tmp_path / "selected.pdf"
    result = export_pages(
        fixture_pdf, output, [3, 1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
    )
    assert result.page_count == 2
    assert ["THIRD" in text for text in _texts(output)] == [True, False]
    assert ["FIRST" in text for text in _texts(output)] == [False, True]


def test_merge_preserves_order_sizes_and_source_hashes(fixture_pdf: Path, tmp_path: Path) -> None:
    second = tmp_path / "second.pdf"
    _make_pdf(second, ["FOURTH"], [(800, 300)])
    before = (_digest(fixture_pdf), _digest(second))
    out = tmp_path / "merged.pdf"

    result = merge_pdfs([fixture_pdf, second], out, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))

    assert result.page_count == 4
    assert [text.strip() for text in _texts(out)] == ["FIRST", "SECOND", "THIRD", "FOURTH"]
    reader = PdfReader(out)
    assert float(reader.pages[0].mediabox.width) == 300
    assert float(reader.pages[3].mediabox.width) == 800
    assert (_digest(fixture_pdf), _digest(second)) == before
    # Validate the generated file with the independent PDFium parser/renderer.
    with PdfiumRenderer(out) as renderer:
        assert renderer.info.page_count == 4
        assert renderer.render_page(2, 0.5).startswith(b"\x89PNG\r\n\x1a\n")


def test_insert_blank_uses_neighbor_size_and_preserves_source(fixture_pdf: Path, tmp_path: Path) -> None:
    before = _digest(fixture_pdf)
    output = tmp_path / "inserted.pdf"
    result = insert_blank_page(
        fixture_pdf, output, 2, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
    )
    reader = PdfReader(output)
    assert result.page_count == 4
    assert [text.strip() for text in _texts(output)] == ["FIRST", "", "SECOND", "THIRD"]
    assert (float(reader.pages[1].mediabox.width), float(reader.pages[1].mediabox.height)) == (600, 400)
    assert _digest(fixture_pdf) == before


@pytest.mark.parametrize("width,height,pages", [(612, 792, 1), (841.89, 595.276, 3), (3, 3, 1)])
def test_create_blank_pdf_validates_page_boxes(width: float, height: float, pages: int, tmp_path: Path) -> None:
    output = tmp_path / "blank.pdf"
    result = create_blank_pdf(output, width, height, pages, approved_write_roots=(tmp_path,))
    reader = PdfReader(output)
    assert result.page_count == pages
    assert len(reader.pages) == pages
    assert float(reader.pages[0].mediabox.width) == width
    assert float(reader.pages[0].mediabox.height) == height


@pytest.mark.parametrize("width,height,pages", [(2, 792, 1), (612, float("inf"), 1), (612, 792, 0)])
def test_create_blank_pdf_rejects_invalid_dimensions_and_counts(
    width: float, height: float, pages: int, tmp_path: Path
) -> None:
    with pytest.raises(ValueError):
        create_blank_pdf(tmp_path / "invalid.pdf", width, height, pages, approved_write_roots=(tmp_path,))


def test_duplicate_pages_inserts_requested_pages_in_order(fixture_pdf: Path, tmp_path: Path) -> None:
    output = tmp_path / "duplicated.pdf"
    result = duplicate_pages(
        fixture_pdf, output, [3, 1], 2, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
    )
    assert result.page_count == 5
    assert [text.strip() for text in _texts(output)] == ["FIRST", "THIRD", "FIRST", "SECOND", "THIRD"]


def test_split_ranges_and_individual_pages(fixture_pdf: Path, tmp_path: Path) -> None:
    split_dir = tmp_path / "ranges"
    split_dir.mkdir()
    parts = split_pdf(
        fixture_pdf,
        split_dir,
        [PageRange(1, 2), PageRange(3, 3)],
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    assert [part.page_count for part in parts] == [2, 1]
    assert "SECOND" in _texts(parts[0].destination)[1]
    assert "THIRD" in _texts(parts[1].destination)[0]

    each_dir = tmp_path / "individual"
    each_dir.mkdir()
    individual = split_pdf(fixture_pdf, each_dir, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    assert len(individual) == 3
    assert [result.page_count for result in individual] == [1, 1, 1]


def test_rotate_delete_and_reorder(fixture_pdf: Path, tmp_path: Path) -> None:
    rotated = tmp_path / "rotated.pdf"
    rotate_pages(fixture_pdf, rotated, [1, 2, 3], 90, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    assert [page.get("/Rotate", 0) for page in PdfReader(rotated).pages] == [90, 180, 270]
    for degrees in (0, 90, 180, 270, -90):
        out = tmp_path / f"rotate-{degrees}.pdf"
        rotate_pages(fixture_pdf, out, [1], degrees, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
        assert PdfReader(out).pages[0].get("/Rotate", 0) == degrees % 360

    deleted = tmp_path / "deleted.pdf"
    delete_pages(fixture_pdf, deleted, [2, 2], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    assert ["FIRST" in text for text in _texts(deleted)] == [True, False]
    assert ["THIRD" in text for text in _texts(deleted)] == [False, True]

    reordered = tmp_path / "reordered.pdf"
    reorder_pages(fixture_pdf, reordered, [3, 1, 1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    assert ["THIRD" in text for text in _texts(reordered)] == [True, False, False]
    assert ["FIRST" in text for text in _texts(reordered)] == [False, True, True]


def test_invalid_ranges_pages_and_delete_all_are_rejected(fixture_pdf: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.pdf"
    with pytest.raises(ValueError):
        PageRange(0, 1)
    with pytest.raises(InvalidPageError):
        extract_pages(fixture_pdf, out, [4], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    with pytest.raises(InvalidPageError):
        reorder_pages(fixture_pdf, out, [1, 2, 0], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    with pytest.raises(ValueError, match="cannot delete every page"):
        delete_pages(fixture_pdf, out, [1, 2, 3], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    with pytest.raises(ValueError, match="multiple of 90"):
        rotate_pages(fixture_pdf, out, [1], 45, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    with pytest.raises(ValueError):
        extract_pages(fixture_pdf, out, [], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))


def test_source_never_overwritten_and_existing_output_not_clobbered(fixture_pdf: Path, tmp_path: Path) -> None:
    original = _digest(fixture_pdf)
    with pytest.raises(DocumentWriteError, match="differ"):
        rotate_pages(
            fixture_pdf, fixture_pdf, [1], 90, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
        )
    assert _digest(fixture_pdf) == original

    existing = tmp_path / "existing.pdf"
    existing.write_bytes(b"keep me")
    with pytest.raises(DocumentWriteError, match="already exists"):
        extract_pages(fixture_pdf, existing, [1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    assert existing.read_bytes() == b"keep me"


def test_encrypted_and_invalid_documents_are_refused(fixture_pdf: Path, tmp_path: Path) -> None:
    encrypted = tmp_path / "encrypted.pdf"
    writer = PdfWriter()
    writer.add_page(PdfReader(fixture_pdf).pages[0])
    writer.encrypt("secret")
    with encrypted.open("wb") as output:
        writer.write(output)
    with pytest.raises(UnsupportedDocumentError, match="Encrypted"):
        extract_pages(
            encrypted, tmp_path / "no.pdf", [1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
        )
    inspection = inspect_pdf(encrypted, approved_read_roots=(tmp_path,))
    assert inspection.is_encrypted
    assert inspection.page_count is None
    assert inspection.has_signatures is None
    decrypted_inspection = inspect_pdf(encrypted, approved_read_roots=(tmp_path,), password="secret")
    assert decrypted_inspection.page_count == 1
    assert decrypted_inspection.is_encrypted
    with pytest.raises(DocumentOpenError, match="password was rejected"):
        inspect_pdf(encrypted, approved_read_roots=(tmp_path,), password="wrong")

    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"not a PDF")
    with pytest.raises(DocumentOpenError):
        inspect_pdf(invalid, approved_read_roots=(tmp_path,))


def test_inherited_page_boxes_survive_extraction(fixture_pdf: Path, tmp_path: Path) -> None:
    reader = PdfReader(fixture_pdf)
    first_page = reader.pages[0]
    inherited_media = first_page["/MediaBox"]
    assert inherited_media is not None
    extracted = tmp_path / "inherited.pdf"
    extract_pages(fixture_pdf, extracted, [1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    assert list(PdfReader(extracted).pages[0].mediabox) == list(inherited_media)


def test_inherited_resources_boxes_and_rotation_are_materialized(tmp_path: Path) -> None:
    source = tmp_path / "inherited-source.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=500)
    font = DictionaryObject(
        {
            NameObject("/F1"): DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
        }
    )
    resources = DictionaryObject({NameObject("/Font"): font})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 18 Tf 50 400 Td (INHERITED) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    del page[NameObject("/MediaBox")]
    del page[NameObject("/Resources")]
    page_tree = writer._root_object[NameObject("/Pages")]
    page_tree[NameObject("/MediaBox")] = ArrayObject(
        [NumberObject(0), NumberObject(0), NumberObject(300), NumberObject(500)]
    )
    page_tree[NameObject("/CropBox")] = ArrayObject(
        [NumberObject(10), NumberObject(20), NumberObject(290), NumberObject(480)]
    )
    page_tree[NameObject("/Rotate")] = NumberObject(90)
    page_tree[NameObject("/Resources")] = writer._add_object(resources)
    with source.open("wb") as output:
        writer.write(output)

    source_reader = PdfReader(source)
    parsed = source_reader.pages[0]
    assert list(parsed.mediabox) == [0, 0, 300, 500]
    assert list(parsed.cropbox) == [10, 20, 290, 480]
    assert parsed.rotation == 90
    inherited_resources = source_reader.trailer["/Root"]["/Pages"].get_object()["/Resources"].get_object()
    assert "/F1" in inherited_resources["/Font"]

    extracted = tmp_path / "inherited-output.pdf"
    extract_pages(source, extracted, [1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    copied = PdfReader(extracted).pages[0]
    assert list(copied.mediabox) == [0, 0, 300, 500]
    assert list(copied.cropbox) == [10, 20, 290, 480]
    assert copied.rotation == 90
    assert "INHERITED" in (copied.extract_text() or "")
    assert "/F1" in copied["/Resources"]["/Font"]


def test_signed_and_interactive_documents_are_blocked(tmp_path: Path) -> None:
    signed = tmp_path / "signed.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    field = DictionaryObject(
        {
            NameObject("/FT"): NameObject("/Sig"),
            NameObject("/T"): TextStringObject("Signature"),
        }
    )
    reference = writer._add_object(field)
    form = DictionaryObject({NameObject("/Fields"): ArrayObject([reference])})
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(form)
    with signed.open("wb") as output:
        writer.write(output)
    with pytest.raises(UnsupportedDocumentError, match="Signed PDFs"):
        delete_pages(
            signed, tmp_path / "signed-copy.pdf", [1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
        )

    interactive = tmp_path / "form.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    field = DictionaryObject({NameObject("/FT"): NameObject("/Tx"), NameObject("/T"): TextStringObject("Name")})
    reference = writer._add_object(field)
    form = DictionaryObject({NameObject("/Fields"): ArrayObject([reference])})
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(form)
    with interactive.open("wb") as output:
        writer.write(output)
    with pytest.raises(UnsupportedDocumentError, match="Interactive forms"):
        rotate_pages(
            interactive,
            tmp_path / "form-copy.pdf",
            [1],
            90,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )


def test_failed_writer_operation_leaves_no_temp_files(
    monkeypatch: pytest.MonkeyPatch, fixture_pdf: Path, tmp_path: Path
) -> None:
    from technopdf.pdf import operations

    def fail_write(_stream: object) -> None:
        raise OSError("synthetic disk failure")

    monkeypatch.setattr(operations.PdfWriter, "write", fail_write)
    with pytest.raises(DocumentWriteError):
        extract_pages(
            fixture_pdf, tmp_path / "failed.pdf", [1], approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
        )
    assert not (tmp_path / "failed.pdf").exists()
    assert list(tmp_path.glob(".failed.*.tmp.pdf")) == []


def test_failed_split_rolls_back_published_parts(
    monkeypatch: pytest.MonkeyPatch, fixture_pdf: Path, tmp_path: Path
) -> None:
    from technopdf.pdf import operations

    output = tmp_path / "split-rollback"
    output.mkdir()
    real_publish = operations._publish
    calls = 0

    def fail_second(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise DocumentWriteError("synthetic second part failure")
        return real_publish(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(operations, "_publish", fail_second)
    with pytest.raises(DocumentWriteError, match="second part"):
        split_pdf(
            fixture_pdf,
            output,
            [PageRange(1, 1), PageRange(2, 2)],
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert list(output.glob("*.pdf")) == []
    assert list(output.glob(".*.tmp.pdf")) == []


def test_managed_session_is_copy_on_write_and_saves_as(fixture_pdf: Path, tmp_path: Path) -> None:
    source_hash = _digest(fixture_pdf)
    working_dir = tmp_path / "working-root"
    working_dir.mkdir()
    destination = tmp_path / "saved-copy.pdf"
    session = ManagedPdfSession(
        fixture_pdf,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(working_dir,),
        working_directory=working_dir,
    )
    initial_path = session.current_path
    assert session.page_count == 3
    assert not session.is_modified

    session.apply(rotate_pages, [2], 90)
    assert session.is_modified
    assert session.current_path != initial_path
    assert PdfReader(session.current_path).pages[1].get("/Rotate", 0) == 180
    session.save_as(destination, approved_write_roots=(tmp_path,))
    assert PdfReader(destination).pages[1].get("/Rotate", 0) == 180
    assert _digest(fixture_pdf) == source_hash

    previous = session.current_path
    previous_hash = _digest(previous)
    with pytest.raises(ValueError, match="cannot delete every page"):
        session.apply(delete_pages, [1, 2, 3])
    assert session.current_path == previous
    assert _digest(previous) == previous_hash
    session.close()
    assert not previous.exists()
    assert _digest(fixture_pdf) == source_hash
