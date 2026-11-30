from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfWriter

from technopdf.errors import DocumentOpenError, InvalidPageError
from technopdf.pdf.render import PdfiumRenderer


def _pdf(
    path: Path,
    sizes: list[tuple[float, float]],
    rotations: list[int] | None = None,
    password: str | None = None,
) -> None:
    writer = PdfWriter()
    for index, size in enumerate(sizes):
        page = writer.add_blank_page(width=size[0], height=size[1])
        if rotations and rotations[index]:
            page.rotate(rotations[index])
    if password:
        writer.encrypt(password)
    with path.open("wb") as stream:
        writer.write(stream)


def _image(data: bytes) -> Image.Image:
    import io

    return Image.open(io.BytesIO(data))


def test_open_inspect_render_and_thumbnail(tmp_path: Path) -> None:
    path = tmp_path / "pages.pdf"
    _pdf(path, [(300, 600), (400, 200)])
    with PdfiumRenderer(path) as renderer:
        assert renderer.info.page_count == 2
        assert renderer.page_info(1).width_points == pytest.approx(300)
        assert renderer.page_info(2).height_points == pytest.approx(200)
        image = _image(renderer.render_page(1, 1.5))
        assert image.size == (450, 900)
        thumb = _image(renderer.render_thumbnail(2, 100))
        assert thumb.size == (100, 50)


def test_rotated_page_has_display_dimensions(tmp_path: Path) -> None:
    path = tmp_path / "rotated.pdf"
    _pdf(path, [(300, 600)], [90])
    with PdfiumRenderer(path) as renderer:
        page = renderer.page_info(1)
        assert page.rotation_degrees == 90
        # PDFium reports display dimensions after applying /Rotate.
        assert page.width_points == pytest.approx(600)
        assert page.height_points == pytest.approx(300)
        assert _image(renderer.render_page(1)).size == (600, 300)


def test_invalid_and_password_protected_files(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"not a pdf")
    with pytest.raises(DocumentOpenError):
        PdfiumRenderer(invalid)

    encrypted = tmp_path / "encrypted.pdf"
    _pdf(encrypted, [(100, 100)], password="secret")
    with pytest.raises(DocumentOpenError):
        PdfiumRenderer(encrypted)
    with PdfiumRenderer(encrypted, password="secret") as renderer:
        assert renderer.info.page_count == 1
        assert renderer.info.is_encrypted


def test_page_scale_and_pixel_limits(tmp_path: Path) -> None:
    path = tmp_path / "large.pdf"
    _pdf(path, [(500, 500)])
    with PdfiumRenderer(path, max_page_pixels=10_000) as renderer:
        with pytest.raises(ValueError, match="pixel limit"):
            renderer.render_page(1, 1)
        with pytest.raises(ValueError):
            renderer.render_page(1, 0)


def test_invalid_page_and_close_lifecycle(tmp_path: Path) -> None:
    path = tmp_path / "one.pdf"
    _pdf(path, [(100, 100)])
    renderer = PdfiumRenderer(path)
    with pytest.raises(InvalidPageError):
        renderer.page_info(2)
    renderer.close()
    renderer.close()
    with pytest.raises(DocumentOpenError, match="closed"):
        renderer.render_page(1)
