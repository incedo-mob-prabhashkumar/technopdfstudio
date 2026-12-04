from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from technopdf.errors import DocumentOpenError, DocumentWriteError
from technopdf.pdf.export import ImageFormat, export_page_images
from technopdf.pdf.text import export_text, extract_document_text, extract_page_text, find_text


def _make_pdf(path: Path) -> None:
    writer = PdfWriter()
    for marker in ("Red Fox", "RED fox", ""):
        page = writer.add_blank_page(width=100, height=200)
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
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): font})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 18 Tf 10 100 Td ({marker}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as output:
        writer.write(output)


@pytest.fixture
def pdf_path(tmp_path: Path) -> Path:
    path = tmp_path / "text.pdf"
    _make_pdf(path)
    return path


def test_text_extract_case_modes_and_blank_page(pdf_path: Path, tmp_path: Path) -> None:
    pages = extract_document_text(pdf_path, approved_read_roots=(tmp_path,))
    assert len(pages) == 3
    assert "Red Fox" in pages[0].text
    assert pages[0].has_text_layer
    assert not pages[2].has_text_layer
    assert extract_page_text(pdf_path, 2, approved_read_roots=(tmp_path,)).page_number == 2
    assert [hit.page_number for hit in find_text(pdf_path, "red fox", approved_read_roots=(tmp_path,))] == [1, 2]
    assert [
        hit.page_number for hit in find_text(pdf_path, "Red Fox", approved_read_roots=(tmp_path,), case_sensitive=True)
    ] == [1]
    with pytest.raises(ValueError):
        find_text(pdf_path, "", approved_read_roots=(tmp_path,))


def test_utf8_text_export_is_atomic_and_does_not_overwrite(pdf_path: Path, tmp_path: Path) -> None:
    output = tmp_path / "text.txt"
    result = export_text(
        pdf_path,
        output,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        page_numbers=(1, 2),
    )
    text = result.read_text(encoding="utf-8")
    assert "Red Fox" in text and "RED fox" in text
    assert "\f" in text
    with pytest.raises(DocumentWriteError, match="already exists"):
        export_text(
            pdf_path,
            output,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )


@pytest.mark.parametrize(
    "image_format,extension,pillow_format",
    [
        (ImageFormat.PNG, "png", "PNG"),
        (ImageFormat.JPEG, "jpg", "JPEG"),
        (ImageFormat.WEBP, "webp", "WEBP"),
        (ImageFormat.BMP, "bmp", "BMP"),
        (ImageFormat.TIFF, "tiff", "TIFF"),
    ],
)
def test_page_image_export_uses_renderer_and_stable_names(
    pdf_path: Path, tmp_path: Path, image_format: ImageFormat, extension: str, pillow_format: str
) -> None:
    output_dir = tmp_path / "images"
    output_dir.mkdir()
    outputs = export_page_images(
        pdf_path,
        output_dir,
        [2],
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        image_format=image_format,
        dpi=72,
        quality=87,
    )
    assert outputs == (output_dir / f"text_page_0002.{extension}",)
    with Image.open(io.BytesIO(outputs[0].read_bytes())) as image:
        assert image.size == (100, 200)
        assert image.format == pillow_format
    with pytest.raises(ValueError, match="DPI"):
        export_page_images(
            pdf_path,
            output_dir,
            [1],
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
            dpi=1,
        )


def test_export_rejects_paths_outside_approved_roots(pdf_path: Path, tmp_path: Path) -> None:
    other = tmp_path.parent / "outside"
    other.mkdir()
    with pytest.raises(DocumentWriteError, match="outside the approved"):
        export_text(
            pdf_path,
            other / "text.txt",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )


def test_image_batch_limit_rolls_back_staged_pages(
    monkeypatch: pytest.MonkeyPatch, pdf_path: Path, tmp_path: Path
) -> None:
    from technopdf.pdf import export
    from technopdf.pdf.render import PdfiumRenderer

    output_dir = tmp_path / "bounded-images"
    output_dir.mkdir()
    with PdfiumRenderer(pdf_path) as renderer:
        one_page_bytes = len(renderer.render_page(1, 1.0))
    monkeypatch.setattr(export, "MAX_IMAGE_EXPORT_BATCH_BYTES", one_page_bytes + 1)
    with pytest.raises(DocumentWriteError, match="batch byte limit"):
        export_page_images(
            pdf_path,
            output_dir,
            [1, 2, 3],
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert list(output_dir.glob("*.png")) == []
    assert list(output_dir.glob(".*.tmp.png")) == []


def test_password_authenticated_text_read_and_export(pdf_path: Path, tmp_path: Path) -> None:
    encrypted = tmp_path / "encrypted-text.pdf"
    writer = PdfWriter()
    for page in PdfReader(pdf_path).pages:
        writer.add_page(page)
    writer.encrypt("correct horse")
    with encrypted.open("wb") as output:
        writer.write(output)

    with pytest.raises(DocumentOpenError, match="password is required"):
        extract_page_text(encrypted, 1, approved_read_roots=(tmp_path,))
    with pytest.raises(DocumentOpenError) as wrong_password:
        find_text(encrypted, "red", approved_read_roots=(tmp_path,), password="wrong secret")
    assert "wrong secret" not in str(wrong_password.value)

    first = extract_page_text(encrypted, 1, approved_read_roots=(tmp_path,), password="correct horse")
    assert "Red Fox" in first.text
    assert [
        hit.page_number
        for hit in find_text(encrypted, "fox", approved_read_roots=(tmp_path,), password="correct horse")
    ] == [1, 2]

    output = tmp_path / "encrypted-export.txt"
    export_text(
        encrypted,
        output,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        page_numbers=(1,),
        password="correct horse",
    )
    assert "Red Fox" in output.read_text(encoding="utf-8")
