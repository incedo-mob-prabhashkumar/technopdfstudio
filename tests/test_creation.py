from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from pypdf import PdfReader, PdfWriter

from technopdf.errors import DocumentOpenError
from technopdf.pdf.creation import (
    add_header_footer,
    add_image_to_page,
    add_page_background,
    add_page_numbers,
    add_preset_stamps,
    add_sticky_note_to_page,
    add_text_to_page,
    add_text_watermark,
    convert_pages_to_grayscale,
    create_image_pdf,
    create_text_pdf,
    delete_image_by_handle,
    edit_added_text,
    hit_test_added_image,
    inspect_page_content,
    invert_page_colors,
    list_added_images,
    list_added_text,
    list_added_text_placements,
    move_added_text,
    replace_image_by_handle,
    replace_source_text_line,
    rotate_image_by_handle,
    transform_added_image,
    transform_image_by_handle,
)
from technopdf.pdf.operations import UnsupportedDocumentError
from technopdf.pdf.render import PdfiumRenderer
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.commands import build_session_executor, execute_desktop_command, execute_desktop_file_command


def test_add_sticky_note_is_standard_bounded_and_survives_rewrite(tmp_path: Path) -> None:
    source = tmp_path / "notes-source.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    page.mediabox.lower_left = (20, 30)
    with source.open("wb") as stream:
        writer.write(stream)

    output = tmp_path / "notes-added.pdf"
    add_sticky_note_to_page(
        source,
        output,
        1,
        72,
        100,
        "Check this paragraph.",
        "Reviewer",
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(output)
    annotation = reader.pages[0]["/Annots"][0].get_object()
    assert annotation["/Subtype"] == "/Text"
    assert annotation["/Contents"] == "Check this paragraph."
    assert annotation["/T"] == "Reviewer"
    assert tuple(float(value) for value in annotation["/Rect"]) == (92.0, 130.0, 112.0, 150.0)

    rewritten = tmp_path / "notes-rewritten.pdf"
    add_text_to_page(
        output,
        rewritten,
        1,
        "Review continues",
        72,
        700,
        12,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    preserved = PdfReader(rewritten).pages[0]["/Annots"][0].get_object()
    assert preserved["/Subtype"] == "/Text"
    assert preserved["/Contents"] == "Check this paragraph."


def test_add_sticky_note_rejects_bounds_and_control_characters(tmp_path: Path) -> None:
    source = tmp_path / "notes-source.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with source.open("wb") as stream:
        writer.write(stream)

    options = {"approved_read_roots": (tmp_path,), "approved_write_roots": (tmp_path,)}
    with pytest.raises(ValueError, match="control characters"):
        add_sticky_note_to_page(source, tmp_path / "invalid.pdf", 1, 10, 10, "bad\x00note", "Reviewer", **options)
    with pytest.raises(ValueError, match="page bounds"):
        add_sticky_note_to_page(source, tmp_path / "invalid.pdf", 1, 600, 10, "Too far", "Reviewer", **options)


def test_create_text_pdf_paginates_extracts_and_renders(tmp_path: Path) -> None:
    output = tmp_path / "text.pdf"
    result = create_text_pdf(
        output,
        "First line with Café.\n" + ("word " * 1200) + "\fSecond page",
        approved_write_roots=(tmp_path,),
    )

    reader = PdfReader(output)
    assert result.page_count == len(reader.pages) == 3
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Café" in extracted
    assert "Second page" in extracted
    renderer = PdfiumRenderer(output)
    try:
        assert renderer.info.page_count == 3
        assert renderer.render_page(1, scale=0.2)
    finally:
        renderer.close()


def test_create_text_rejects_unsupported_scripts_without_output(tmp_path: Path) -> None:
    output = tmp_path / "emoji.pdf"
    with pytest.raises(ValueError, match="Windows-1252"):
        create_text_pdf(output, "Hello 😀", approved_write_roots=(tmp_path,))
    assert not output.exists()


def test_add_text_to_page_is_transactional_and_leaves_source_unchanged(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    create_text_pdf(source, "original", approved_write_roots=(tmp_path,))
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "edited.pdf"
    add_text_to_page(
        source,
        output,
        1,
        "Added text",
        72,
        700,
        16,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    assert "Added text" in (PdfReader(output).pages[0].extract_text() or "")
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


def test_add_page_numbers_rewrites_all_selected_pages_atomically(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    create_text_pdf(source, "First\fSecond\fThird", approved_write_roots=(tmp_path,))
    output = tmp_path / "numbered.pdf"
    add_page_numbers(
        source,
        output,
        [1, 2, 3],
        4,
        "Page ",
        " of 6",
        10,
        24,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    pages = PdfReader(output).pages
    assert [page.extract_text() for page in pages] == [
        "First\nPage 4 of 6\n",
        "Second\nPage 5 of 6\n",
        "Third\nPage 6 of 6\n",
    ]
    assert not list_added_text(source, 1)


def test_add_header_footer_expands_placeholders_skips_cover_and_preserves_source(tmp_path: Path) -> None:
    source = tmp_path / "header-footer-source.pdf"
    create_text_pdf(source, "Cover\fChapter", approved_write_roots=(tmp_path,))
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "header-footer.pdf"
    result = add_header_footer(
        source,
        output,
        [1, 2],
        "Report {page}/{total}",
        "",
        "",
        "",
        "",
        "Page {page}",
        10,
        30,
        True,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    pages = [page.extract_text() or "" for page in PdfReader(output).pages]
    assert result.page_count == 2
    assert "Report" not in pages[0] and "Page 1" not in pages[0]
    assert "Report 2/2" in pages[1] and "Page 2" in pages[1]
    assert "Chapter" in pages[1]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


def test_add_page_numbers_refuses_non_winansi_label_without_output(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    create_text_pdf(source, "Original", approved_write_roots=(tmp_path,))
    output = tmp_path / "numbered.pdf"
    with pytest.raises(ValueError, match="Windows-1252"):
        add_page_numbers(
            source,
            output,
            [1],
            1,
            "Page ",
            " 😀",
            10,
            24,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not output.exists()


def test_add_page_background_is_prepended_and_renders_selected_pages(tmp_path: Path) -> None:
    source = tmp_path / "background-source.pdf"
    create_text_pdf(source, "First page\fSecond page", approved_write_roots=(tmp_path,))
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "background.pdf"
    add_page_background(
        source,
        output,
        [2],
        [1.0, 0.0, 0.0],
        0.5,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(output)
    assert "/TechnoPDFBackground" not in reader.pages[0]["/Contents"].get_object()
    assert bool(reader.pages[1]["/Contents"][0].get_object()["/TechnoPDFBackground"])
    assert "Second page" in (reader.pages[1].extract_text() or "")
    state = next(iter(reader.pages[1]["/Resources"]["/ExtGState"].values())).get_object()
    assert float(state["/ca"]) == pytest.approx(0.5)
    original_renderer = PdfiumRenderer(source)
    output_renderer = PdfiumRenderer(output)
    try:
        original_page = Image.open(BytesIO(original_renderer.render_page(2, scale=0.3))).convert("RGB")
        output_page = Image.open(BytesIO(output_renderer.render_page(2, scale=0.3))).convert("RGB")
        center = output_page.getpixel((output_page.width // 2, output_page.height // 2))
        assert center[0] > center[1] + 80 and center[0] > center[2] + 80
        untouched = Image.open(BytesIO(output_renderer.render_page(1, scale=0.3))).convert("RGB")
        assert untouched.getpixel((untouched.width // 2, untouched.height // 2)) == original_page.getpixel(
            (original_page.width // 2, original_page.height // 2)
        )
    finally:
        original_renderer.close()
        output_renderer.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash


def test_invert_page_colors_rasterizes_only_selected_pages_and_preserves_others(tmp_path: Path) -> None:
    source = tmp_path / "invert-source.pdf"
    create_text_pdf(source, "First page\fSecond page", approved_write_roots=(tmp_path,))
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "inverted.pdf"
    invert_page_colors(
        source,
        output,
        [2],
        0.5,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(output)
    assert len(reader.pages) == 2
    assert "First page" in (reader.pages[0].extract_text() or "")
    assert "Second page" not in (reader.pages[1].extract_text() or "")
    assert reader.pages[0]["/Resources"].get("/XObject") is None
    assert reader.pages[1]["/Rotate"] == 0
    assert len(reader.pages[1]["/Resources"]["/XObject"].get_object()) == 1
    source_renderer = PdfiumRenderer(source)
    output_renderer = PdfiumRenderer(output)
    try:
        before_first = Image.open(BytesIO(source_renderer.render_page(1, scale=0.5))).convert("RGB")
        after_first = Image.open(BytesIO(output_renderer.render_page(1, scale=0.5))).convert("RGB")
        before_second = Image.open(BytesIO(source_renderer.render_page(2, scale=0.5))).convert("RGB")
        after_second = Image.open(BytesIO(output_renderer.render_page(2, scale=0.5))).convert("RGB")
        point = (after_second.width // 2, after_second.height // 2)
        assert after_first.getpixel(point) == before_first.getpixel(point)
        assert min(after_second.getpixel(point)) < 32
        assert max(before_second.getpixel((before_second.width // 2, before_second.height // 2))) > 220
    finally:
        source_renderer.close()
        output_renderer.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash


@pytest.mark.parametrize(("method", "expected_gray"), [("luminosity", 54), ("average", 85), ("lightness", 128)])
def test_grayscale_page_conversion_matches_methods_and_preserves_unselected_page(
    tmp_path: Path, method: str, expected_gray: int
) -> None:
    red_path = tmp_path / "red.png"
    blue_path = tmp_path / "blue.png"
    Image.new("RGB", (16, 12), (255, 0, 0)).save(red_path)
    Image.new("RGB", (16, 12), (0, 0, 255)).save(blue_path)
    source = tmp_path / "color-pages.pdf"
    create_image_pdf(
        (red_path, blue_path), source, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,), dpi=72
    )
    original = source.read_bytes()
    output = tmp_path / "grayscale-pages.pdf"

    result = convert_pages_to_grayscale(
        source,
        output,
        [1],
        1,
        method,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )

    reader = PdfReader(output)
    assert result.page_count == len(reader.pages) == 2
    assert len(reader.pages[0].images) == 1
    assert len(reader.pages[1].images) == 1
    assert source.read_bytes() == original
    before_renderer = PdfiumRenderer(source)
    after_renderer = PdfiumRenderer(output)
    try:
        gray_pixel = Image.open(BytesIO(after_renderer.render_page(1, scale=1))).convert("RGB").getpixel((8, 6))
        blue_before = Image.open(BytesIO(before_renderer.render_page(2, scale=1))).convert("RGB").getpixel((8, 6))
        blue_after = Image.open(BytesIO(after_renderer.render_page(2, scale=1))).convert("RGB").getpixel((8, 6))
        assert gray_pixel == (expected_gray, expected_gray, expected_gray)
        assert blue_after == blue_before and blue_after[2] > blue_after[0] + 200
    finally:
        before_renderer.close()
        after_renderer.close()


def test_grayscale_all_pages_normalizes_rotation_and_refuses_invalid_selection(tmp_path: Path) -> None:
    source = tmp_path / "rotated-gray-source.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792).rotate(90)
    writer.add_blank_page(width=300, height=400)
    with source.open("wb") as stream:
        writer.write(stream)
    output = tmp_path / "rotated-gray-output.pdf"
    result = convert_pages_to_grayscale(
        source, output, [], 1, "luminosity", approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,)
    )
    pages = PdfReader(output).pages
    assert result.page_count == 2
    assert all(int(page.get("/Rotate", 0)) == 0 for page in pages)
    with pytest.raises(ValueError, match="render scale"):
        convert_pages_to_grayscale(
            source,
            tmp_path / "invalid-scale.pdf",
            [1],
            4,
            "luminosity",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    with pytest.raises(ValueError, match="method"):
        convert_pages_to_grayscale(
            source,
            tmp_path / "invalid-method.pdf",
            [1],
            1,
            "threshold",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )


def test_invert_page_colors_normalizes_rotation_and_crop_to_display_geometry(tmp_path: Path) -> None:
    source = tmp_path / "invert-rotated-source.pdf"
    rotated_writer = PdfWriter()
    rotated_writer.add_blank_page(width=612, height=792)
    rotated_writer.pages[0].rotate(90)
    rotated_writer.pages[0].cropbox.lower_left = (20, 30)
    rotated_writer.pages[0].cropbox.upper_right = (580, 760)
    with source.open("wb") as stream:
        rotated_writer.write(stream)
    original_renderer = PdfiumRenderer(source)
    try:
        original_info = original_renderer.page_info(1)
    finally:
        original_renderer.close()
    output = tmp_path / "invert-rotated-output.pdf"
    invert_page_colors(source, output, [1], 0.5, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,))
    page = PdfReader(output).pages[0]
    assert int(page.get("/Rotate", 0)) == 0
    assert float(page.mediabox.width) == pytest.approx(original_info.width_points)
    assert float(page.mediabox.height) == pytest.approx(original_info.height_points)
    rendered = PdfiumRenderer(output)
    try:
        actual = rendered.page_info(1)
        assert (actual.width_points, actual.height_points) == pytest.approx(
            (original_info.width_points, original_info.height_points)
        )
    finally:
        rendered.close()


def test_add_preset_stamp_draws_selected_page_with_position_and_opacity(tmp_path: Path) -> None:
    source = tmp_path / "stamp-source.pdf"
    create_text_pdf(source, "First\fSecond", approved_write_roots=(tmp_path,))
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "stamped.pdf"
    add_preset_stamps(
        source,
        output,
        [2],
        "APPROVED",
        "top-right",
        0.65,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(output)
    assert ["APPROVED" in (page.extract_text() or "") for page in reader.pages] == [False, True]
    page = reader.pages[1]
    assert any(
        float(state.get_object()["/ca"]) == pytest.approx(0.65) for state in page["/Resources"]["/ExtGState"].values()
    )
    stamp_streams = [content.get_object() for content in page["/Contents"]]
    stamp = next(stream for stream in stamp_streams if stream.get("/TechnoPDFPresetStamp") == "APPROVED")
    assert b"426 716 150 40 re S" in stamp.get_data()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash


@pytest.mark.parametrize(
    "preset,position,opacity", [("UNKNOWN", "center", 0.7), ("FINAL", "top-left", 0.7), ("VOID", "center", 1.1)]
)
def test_add_preset_stamp_rejects_invalid_options(tmp_path: Path, preset: str, position: str, opacity: float) -> None:
    source = tmp_path / "stamp-source.pdf"
    create_text_pdf(source, "Original", approved_write_roots=(tmp_path,))
    output = tmp_path / "invalid-stamp.pdf"
    with pytest.raises(ValueError):
        add_preset_stamps(
            source,
            output,
            [1],
            preset,
            position,
            opacity,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not output.exists()


def test_add_text_watermark_adds_centered_translucent_text_to_selected_pages(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    create_text_pdf(source, "First\fSecond", approved_write_roots=(tmp_path,))
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "watermarked.pdf"
    result = add_text_watermark(
        source,
        output,
        [2],
        "CONFIDENTIAL",
        0.3,
        -45,
        48,
        [0.5, 0.5, 0.5],
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(output)
    assert result.page_count == 2
    assert ["CONFIDENTIAL" in (page.extract_text() or "") for page in reader.pages] == [False, True]
    page = reader.pages[1]
    states = page["/Resources"]["/ExtGState"]
    assert any(float(state.get_object()["/ca"]) == pytest.approx(0.3) for state in states.values())
    assert any(b"-0.707107" in content.get_object().get_data() for content in page["/Contents"])
    original_render = PdfiumRenderer(source)
    output_render = PdfiumRenderer(output)
    try:
        original_pixels = Image.open(BytesIO(original_render.render_page(2, scale=1))).convert("RGB")
        output_pixels = Image.open(BytesIO(output_render.render_page(2, scale=1))).convert("RGB")
        difference = ImageChops.difference(original_pixels, output_pixels)
        center_bounds = (
            original_pixels.width // 4,
            original_pixels.height // 4,
            3 * original_pixels.width // 4,
            3 * original_pixels.height // 4,
        )
        center = difference.crop(center_bounds)
        assert center.getbbox() is not None
        assert sum(1 for pixel in center.get_flattened_data() if max(pixel) > 24) > 100
    finally:
        original_render.close()
        output_render.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("opacity,rotation,text", [(-0.1, 0, "X"), (1.1, 0, "X"), (0.3, 361, "X"), (0.3, 0, "😀")])
def test_add_text_watermark_rejects_unsupported_options_without_output(
    tmp_path: Path, opacity: float, rotation: float, text: str
) -> None:
    source = tmp_path / "source.pdf"
    create_text_pdf(source, "original", approved_write_roots=(tmp_path,))
    output = tmp_path / "watermarked.pdf"
    with pytest.raises(ValueError):
        add_text_watermark(
            source,
            output,
            [1],
            text,
            opacity,
            rotation,
            48,
            [0.5, 0.5, 0.5],
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not output.exists()


@pytest.mark.parametrize("mode", ["RGBA", "RGB"])
def test_create_images_embeds_png_and_preserves_page_count(tmp_path: Path, mode: str) -> None:
    image_path = tmp_path / f"sample-{mode}.png"
    color = (255, 0, 0, 0) if mode == "RGBA" else (0, 128, 255)
    img = Image.new(mode, (20, 10), color)
    img.save(image_path)
    output = tmp_path / f"{mode}.pdf"
    result = create_image_pdf(
        (image_path,), output, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,), dpi=72
    )
    reader = PdfReader(output)
    assert result.page_count == len(reader.pages) == 1
    assert float(reader.pages[0].mediabox.width) == 20
    assert float(reader.pages[0].mediabox.height) == 10
    assert reader.pages[0].get("/Resources")["/XObject"]
    renderer = PdfiumRenderer(output)
    try:
        rendered = Image.open(BytesIO(renderer.render_page(1, scale=1)))
        assert rendered.width == 20 and rendered.height == 10
    finally:
        renderer.close()


def test_create_images_to_pdf_supports_fit_margins_and_auto_orientation(tmp_path: Path) -> None:
    landscape = tmp_path / "landscape.png"
    portrait = tmp_path / "portrait.png"
    Image.new("RGB", (400, 200), "red").save(landscape)
    Image.new("RGB", (200, 400), "blue").save(portrait)
    output = tmp_path / "standard-pages.pdf"
    create_image_pdf(
        (landscape, portrait),
        output,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        dpi=72,
        page_size="a4",
        orientation="auto",
        margin=36,
        scale_to_fit=True,
    )
    pages = PdfReader(output).pages
    assert float(pages[0].mediabox.width) > float(pages[0].mediabox.height)
    assert float(pages[1].mediabox.width) < float(pages[1].mediabox.height)
    inventory = inspect_page_content(output, 1)
    image = next(item for item in inventory.objects if item.kind == "image")
    assert image.bounds is not None
    assert image.bounds[0] >= 36 and image.bounds[1] >= 36
    assert image.bounds[2] <= float(pages[0].mediabox.width) - 36
    assert image.bounds[3] <= float(pages[0].mediabox.height) - 36


def test_create_images_to_pdf_refuses_overflow_without_scale_or_output(tmp_path: Path) -> None:
    source = tmp_path / "wide.png"
    Image.new("RGB", (1600, 400), "green").save(source)
    output = tmp_path / "too-large.pdf"
    with pytest.raises(ValueError, match="does not fit"):
        create_image_pdf(
            (source,),
            output,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
            dpi=72,
            page_size="a4",
            orientation="landscape",
            margin=36,
            scale_to_fit=False,
        )
    assert not output.exists()


@pytest.mark.parametrize("image_format,extension", [("WEBP", ".webp"), ("BMP", ".bmp"), ("TIFF", ".tiff")])
def test_create_images_to_pdf_decodes_additional_raster_formats(
    tmp_path: Path, image_format: str, extension: str
) -> None:
    image_path = tmp_path / f"sample{extension}"
    Image.new("RGB", (24, 12), "purple").save(image_path, format=image_format)
    output = tmp_path / f"{image_format.lower()}.pdf"

    result = create_image_pdf(
        (image_path,), output, approved_read_roots=(tmp_path,), approved_write_roots=(tmp_path,), dpi=72
    )

    assert result.page_count == len(PdfReader(output).pages) == 1
    assert len(PdfReader(output).pages[0].images) == 1


def test_add_image_to_page_checks_bounds_before_publishing(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    create_text_pdf(source, "page", approved_write_roots=(tmp_path,))
    image_path = tmp_path / "tiny.png"
    Image.new("RGB", (10, 10), "red").save(image_path)
    data = image_path.read_bytes()
    output = tmp_path / "image-added.pdf"
    with pytest.raises(ValueError, match="bounds"):
        add_image_to_page(
            source,
            output,
            1,
            data,
            600,
            770,
            20,
            20,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not output.exists()


def test_text_and_image_creation_commands_are_executor_reachable(tmp_path: Path) -> None:
    text_output = tmp_path / "from-text.pdf"
    manager = DocumentSessionManager()
    executor = build_session_executor(manager)
    created = execute_desktop_file_command(
        executor,
        name="doc_create_text",
        arguments={"destination": text_output, "text": "Executor text"},
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    assert created.content["page_count"] == 1
    assert "Executor text" in (PdfReader(text_output).pages[0].extract_text() or "")

    image_path = tmp_path / "from-image.png"
    Image.new("RGB", (12, 8), "green").save(image_path)
    image_output = tmp_path / "from-images.pdf"
    images = execute_desktop_file_command(
        executor,
        name="doc_create_images",
        arguments={"image_paths": (image_path,), "destination": image_output, "dpi": 72},
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    assert images.content["page_count"] == 1
    assert PdfReader(image_output).pages[0].get("/Resources")["/XObject"]


def test_added_text_and_image_are_session_revisions_with_undo_redo(tmp_path: Path) -> None:
    source = tmp_path / "session-source.pdf"
    create_text_pdf(source, "Base", approved_write_roots=(tmp_path,))
    work = tmp_path / "work"
    work.mkdir()
    manager = DocumentSessionManager()
    doc_id = manager.open(
        source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    executor = build_session_executor(manager)
    session = manager.get(doc_id)
    execute_desktop_command(
        executor,
        name="text_add",
        document_id=doc_id,
        revision=session.revision,
        arguments={"page_number": 1, "text": "Added", "x": 50, "y": 600, "font_size": 14},
    )
    assert "Added" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    image = tmp_path / "overlay.png"
    Image.new("RGB", (10, 10), "blue").save(image)
    execute_desktop_command(
        executor,
        name="image_add",
        document_id=doc_id,
        revision=session.revision,
        arguments={"page_number": 1, "image_data": image.read_bytes(), "x": 50, "y": 50, "width": 100},
    )
    assert PdfReader(session.current_path).pages[0].get("/Resources")["/XObject"]
    image_names = list_added_images(session.current_path, 1)
    execute_desktop_command(
        executor,
        name="image_transform_added",
        document_id=doc_id,
        revision=session.revision,
        arguments={"page_number": 1, "image_name": image_names[0], "x": 80, "y": 80, "width": 100, "height": 100},
    )
    text_id = list_added_text(session.current_path, 1)[0][0]
    execute_desktop_command(
        executor,
        name="text_edit_added",
        document_id=doc_id,
        revision=session.revision,
        arguments={"page_number": 1, "text_id": text_id, "text": "Revised session text"},
    )
    assert "Revised session text" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    execute_desktop_command(executor, name="doc_undo", document_id=doc_id, revision=session.revision, arguments={})
    assert "Added" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    execute_desktop_command(executor, name="doc_redo", document_id=doc_id, revision=session.revision, arguments={})
    assert "Revised session text" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    execute_desktop_command(executor, name="doc_undo", document_id=doc_id, revision=session.revision, arguments={})
    execute_desktop_command(executor, name="doc_undo", document_id=doc_id, revision=session.revision, arguments={})
    execute_desktop_command(executor, name="doc_undo", document_id=doc_id, revision=session.revision, arguments={})
    assert not PdfReader(session.current_path).pages[0].get("/Resources", {}).get("/XObject")
    execute_desktop_command(executor, name="doc_redo", document_id=doc_id, revision=session.revision, arguments={})
    assert PdfReader(session.current_path).pages[0].get("/Resources")["/XObject"]
    manager.close_all()


def test_app_added_image_can_be_moved_and_resized_transactionally(tmp_path: Path) -> None:
    source = tmp_path / "image-source.pdf"
    create_text_pdf(source, "Base", approved_write_roots=(tmp_path,))
    image = tmp_path / "overlay.png"
    Image.new("RGB", (10, 8), "blue").save(image)
    added = tmp_path / "image-added.pdf"
    add_image_to_page(
        source,
        added,
        1,
        image.read_bytes(),
        20,
        30,
        100,
        None,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    before = hashlib.sha256(added.read_bytes()).hexdigest()
    assert list_added_images(added, 1) == ("TPImage",)
    assert hit_test_added_image(added, 1, 25, 35).name == "TPImage"
    assert hit_test_added_image(added, 1, 500, 500) is None
    output = tmp_path / "image-moved.pdf"
    transform_added_image(
        added,
        output,
        1,
        "TPImage",
        80.25,
        90,
        120,
        96,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    page = PdfReader(output).pages[0]
    from pypdf.generic import ContentStream

    contents = page.get("/Contents")
    matrices = [
        ContentStream(ref, PdfReader(output)).operations[1][0]
        for ref in contents
        if len(ContentStream(ref, PdfReader(output)).operations) == 4
    ]
    assert [float(item) for item in matrices[-1]] == [120, 0, 0, 96, 80.25, 90]
    assert hashlib.sha256(added.read_bytes()).hexdigest() == before


def test_page_content_inventory_lists_text_and_image_with_revision_scoped_handles(tmp_path: Path) -> None:
    source = tmp_path / "inventory-source.pdf"
    create_text_pdf(source, "Inventory source text", approved_write_roots=(tmp_path,))
    image = tmp_path / "inventory.png"
    Image.new("RGB", (8, 6), "purple").save(image)
    with_image = tmp_path / "inventory-with-image.pdf"
    add_image_to_page(
        source,
        with_image,
        1,
        image.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )

    inventory = inspect_page_content(with_image, 1)
    assert inventory.page_number == 1
    assert len(inventory.revision_fingerprint) == 64
    assert any(item.kind == "text_run" and "Inventory source text" in (item.text or "") for item in inventory.objects)
    image_items = [item for item in inventory.objects if item.kind == "image"]
    assert len(image_items) == 1
    assert image_items[0].bounds == pytest.approx((40, 50, 120, 110))
    assert image_items[0].editable is False
    assert all(not item.editable for item in inventory.objects)
    assert inventory.objects == inspect_page_content(with_image, 1).objects

    revised = tmp_path / "inventory-revised.pdf"
    transform_added_image(
        with_image,
        revised,
        1,
        "TPImage",
        45,
        55,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    revised_inventory = inspect_page_content(revised, 1)
    assert revised_inventory.revision_fingerprint != inventory.revision_fingerprint
    assert revised_inventory.objects[0].handle != inventory.objects[0].handle

    image_item = next(item for item in inventory.objects if item.kind == "image")
    work = tmp_path / "inventory-work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        with_image,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    session = manager.get(document_id)
    execute_desktop_command(
        build_session_executor(manager),
        name="image_transform_selected",
        document_id=document_id,
        revision=session.revision,
        arguments={
            "page_number": 1,
            "object_handle": image_item.handle,
            "x": 45,
            "y": 55,
            "width": 80,
            "height": 60,
        },
    )
    moved = session.current_path
    assert session.revision == 1
    moved_inventory = inspect_page_content(moved, 1)
    moved_image = next(item for item in moved_inventory.objects if item.kind == "image")
    assert moved_image.bounds == pytest.approx((45, 55, 125, 115))

    stale_output = tmp_path / "stale-handle.pdf"
    with pytest.raises(UnsupportedDocumentError, match="stale"):
        transform_image_by_handle(
            moved,
            stale_output,
            1,
            image_item.handle,
            45,
            55,
            80,
            60,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not stale_output.exists()
    manager.close_all()


def test_selected_image_delete_is_revision_bound_undoable_and_source_preserving(tmp_path: Path) -> None:
    source = tmp_path / "delete-image-source.pdf"
    create_text_pdf(source, "Keep this text", approved_write_roots=(tmp_path,))
    image = tmp_path / "delete-image.png"
    Image.new("RGB", (12, 8), "orange").save(image)
    with_image = tmp_path / "delete-image-added.pdf"
    add_image_to_page(
        source,
        with_image,
        1,
        image.read_bytes(),
        30,
        40,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    before_hash = hashlib.sha256(with_image.read_bytes()).hexdigest()
    selected = next(item for item in inspect_page_content(with_image, 1).objects if item.kind == "image")
    work = tmp_path / "delete-image-work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        with_image,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    session = manager.get(document_id)
    executor = build_session_executor(manager)
    execute_desktop_command(
        executor,
        name="image_delete_selected",
        document_id=document_id,
        revision=session.revision,
        arguments={"page_number": 1, "object_handle": selected.handle},
    )
    deleted_reader = PdfReader(session.current_path)
    assert "Keep this text" in (deleted_reader.pages[0].extract_text() or "")
    assert not [item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image"]
    execute_desktop_command(executor, name="doc_undo", document_id=document_id, revision=session.revision, arguments={})
    assert len([item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image"]) == 1
    execute_desktop_command(executor, name="doc_redo", document_id=document_id, revision=session.revision, arguments={})
    assert not [item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image"]
    assert hashlib.sha256(with_image.read_bytes()).hexdigest() == before_hash
    with pytest.raises(UnsupportedDocumentError, match="stale"):
        delete_image_by_handle(
            session.current_path,
            tmp_path / "delete-stale.pdf",
            1,
            selected.handle,
            approved_read_roots=(work,),
            approved_write_roots=(tmp_path,),
        )
    assert not (tmp_path / "delete-stale.pdf").exists()
    manager.close_all()


def test_selected_image_rotation_is_revision_bound_undoable_and_source_preserving(tmp_path: Path) -> None:
    source = tmp_path / "rotate-image-source.pdf"
    create_text_pdf(source, "Keep this text", approved_write_roots=(tmp_path,))
    image = tmp_path / "rotate-image.png"
    Image.new("RGB", (12, 8), "orange").save(image)
    with_image = tmp_path / "rotate-image-added.pdf"
    add_image_to_page(
        source,
        with_image,
        1,
        image.read_bytes(),
        30,
        40,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    before_hash = hashlib.sha256(with_image.read_bytes()).hexdigest()
    selected = next(item for item in inspect_page_content(with_image, 1).objects if item.kind == "image")
    work = tmp_path / "rotate-image-work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        with_image,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    session = manager.get(document_id)
    executor = build_session_executor(manager)
    execute_desktop_command(
        executor,
        name="image_rotate_selected",
        document_id=document_id,
        revision=session.revision,
        arguments={"page_number": 1, "object_handle": selected.handle, "degrees": 90.0},
    )
    rotated = next(item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image")
    assert rotated.bounds == pytest.approx((40, 30, 100, 110))
    page_reader = PdfReader(session.current_path)
    from pypdf.generic import ArrayObject, ContentStream, NameObject

    page = page_reader.pages[0]
    matrix = next(
        ContentStream(ref, page_reader).operations[1][0]
        for ref in (
            page.get("/Contents") if isinstance(page.get("/Contents"), ArrayObject) else [page.get("/Contents")]
        )
        if ref is not None
        and len(ContentStream(ref, page_reader).operations) == 4
        and ContentStream(ref, page_reader).operations[2][0] == [NameObject("/TPImage")]
    )
    assert [float(value) for value in matrix] == pytest.approx([0, -80, 60, 0, 40, 110])
    assert "Keep this text" in (page.extract_text() or "")
    renderer = PdfiumRenderer(session.current_path)
    try:
        assert renderer.render_page(1, scale=0.2)
    finally:
        renderer.close()
    execute_desktop_command(executor, name="doc_undo", document_id=document_id, revision=session.revision, arguments={})
    assert next(
        item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image"
    ).bounds == pytest.approx((30, 40, 110, 100))
    execute_desktop_command(executor, name="doc_redo", document_id=document_id, revision=session.revision, arguments={})
    assert next(
        item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image"
    ).bounds == pytest.approx((40, 30, 100, 110))
    assert hashlib.sha256(with_image.read_bytes()).hexdigest() == before_hash

    edge = tmp_path / "edge-rotate.pdf"
    add_image_to_page(
        source,
        edge,
        1,
        image.read_bytes(),
        20,
        20,
        100,
        50,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    edge_handle = next(item for item in inspect_page_content(edge, 1).objects if item.kind == "image").handle
    refused = tmp_path / "edge-rotate-refused.pdf"
    with pytest.raises(ValueError, match="page bounds"):
        rotate_image_by_handle(
            edge,
            refused,
            1,
            edge_handle,
            90,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not refused.exists()
    manager.close_all()


def test_selected_image_replacement_keeps_placement_and_is_revision_bound(tmp_path: Path) -> None:
    from pypdf.generic import ArrayObject, ContentStream, NameObject

    source = tmp_path / "replace-image-source.pdf"
    create_text_pdf(source, "Retain neighboring content", approved_write_roots=(tmp_path,))
    image = tmp_path / "replace-image-original.png"
    Image.new("RGB", (12, 8), "orange").save(image)
    with_image = tmp_path / "replace-image-added.pdf"
    add_image_to_page(
        source,
        with_image,
        1,
        image.read_bytes(),
        30,
        40,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    before_hash = hashlib.sha256(with_image.read_bytes()).hexdigest()
    original = next(item for item in inspect_page_content(with_image, 1).objects if item.kind == "image")
    replacement_image = tmp_path / "replacement-blue.jpg"
    Image.new("RGB", (5, 7), (20, 60, 230)).save(replacement_image, quality=100)
    work = tmp_path / "replace-image-work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        with_image,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    session = manager.get(document_id)
    executor = build_session_executor(manager)
    execute_desktop_command(
        executor,
        name="image_replace_selected",
        document_id=document_id,
        revision=session.revision,
        arguments={"page_number": 1, "object_handle": original.handle, "image_data": replacement_image.read_bytes()},
    )
    updated_inventory = inspect_page_content(session.current_path, 1)
    updated = next(item for item in updated_inventory.objects if item.kind == "image")
    assert updated.bounds == pytest.approx(original.bounds)
    assert updated.resource_name != original.resource_name
    written_reader = PdfReader(session.current_path)
    written_page = written_reader.pages[0]
    written_xobjects = written_page["/Resources"]["/XObject"]
    assert NameObject(original.resource_name) in written_xobjects
    image_matrix = next(
        ContentStream(reference, written_reader).operations[1][0]
        for reference in (
            written_page.get("/Contents")
            if isinstance(written_page.get("/Contents"), ArrayObject)
            else [written_page.get("/Contents")]
        )
        if reference is not None
        and len(ContentStream(reference, written_reader).operations) == 4
        and ContentStream(reference, written_reader).operations[2][0] == [NameObject(updated.resource_name)]
    )
    assert [float(value) for value in image_matrix] == pytest.approx([80, 0, 0, 60, 30, 40])
    assert "Retain neighboring content" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    renderer = PdfiumRenderer(session.current_path)
    try:
        rendered = Image.open(BytesIO(renderer.render_page(1, scale=0.2))).convert("RGB")
        center_pixel = rendered.getpixel((14, 144))
        assert center_pixel[2] > center_pixel[0] and center_pixel[2] > center_pixel[1]
    finally:
        renderer.close()
    execute_desktop_command(executor, name="doc_undo", document_id=document_id, revision=session.revision, arguments={})
    undone = next(item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image")
    assert undone.resource_name == original.resource_name
    execute_desktop_command(executor, name="doc_redo", document_id=document_id, revision=session.revision, arguments={})
    redone = next(item for item in inspect_page_content(session.current_path, 1).objects if item.kind == "image")
    assert redone.bounds == pytest.approx(original.bounds)
    assert redone.resource_name != original.resource_name
    assert hashlib.sha256(with_image.read_bytes()).hexdigest() == before_hash

    invalid = tmp_path / "invalid-replacement.pdf"
    with pytest.raises(DocumentOpenError):
        replace_image_by_handle(
            with_image,
            invalid,
            1,
            original.handle,
            b"not an image",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not invalid.exists()
    manager.close_all()


def test_source_courier_line_replacement_is_revision_bound_and_undoable(tmp_path: Path) -> None:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Courier"),
                            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
                        }
                    )
                }
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 14 Tf 72 700 Td (ABCDE) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    source = tmp_path / "source-courier.pdf"
    with source.open("wb") as output:
        writer.write(output)
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    inventory = inspect_page_content(source, 1)
    selected = next(item for item in inventory.objects if item.kind == "text_run")
    assert selected.text == "ABCDE"

    work = tmp_path / "source-courier-work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    session = manager.get(document_id)
    executor = build_session_executor(manager)
    execute_desktop_command(
        executor,
        name="text_replace_source_line",
        document_id=document_id,
        revision=session.revision,
        arguments={"page_number": 1, "object_handle": selected.handle, "text": "VWXYZ"},
    )
    assert "VWXYZ" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    assert "ABCDE" not in (PdfReader(session.current_path).pages[0].extract_text() or "")
    renderer = PdfiumRenderer(session.current_path)
    try:
        assert renderer.render_page(1, scale=0.2)
    finally:
        renderer.close()
    execute_desktop_command(executor, name="doc_undo", document_id=document_id, revision=session.revision, arguments={})
    assert "ABCDE" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    execute_desktop_command(executor, name="doc_redo", document_id=document_id, revision=session.revision, arguments={})
    assert "VWXYZ" in (PdfReader(session.current_path).pages[0].extract_text() or "")
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash

    wrong_length = tmp_path / "source-courier-wrong-length.pdf"
    with pytest.raises(ValueError, match="same number of characters"):
        replace_source_text_line(
            source,
            wrong_length,
            1,
            selected.handle,
            "TOO LONG",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not wrong_length.exists()

    clipped_writer = PdfWriter(clone_from=source)
    clipped_stream = DecodedStreamObject()
    clipped_stream.set_data(b"BT /F1 14 Tf 72 700 Td 4 Tr (ABCDE) Tj ET")
    clipped_writer.pages[0][NameObject("/Contents")] = clipped_writer._add_object(clipped_stream)
    clipped_source = tmp_path / "source-courier-clipped.pdf"
    with clipped_source.open("wb") as output:
        clipped_writer.write(output)
    clipped_item = next(item for item in inspect_page_content(clipped_source, 1).objects if item.kind == "text_run")
    clipped_output = tmp_path / "source-courier-clipped-output.pdf"
    with pytest.raises(UnsupportedDocumentError, match="isolated WinAnsi text line"):
        replace_source_text_line(
            clipped_source,
            clipped_output,
            1,
            clipped_item.handle,
            "VWXYZ",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not clipped_output.exists()

    stale_path = tmp_path / "source-courier-stale.pdf"
    with pytest.raises(UnsupportedDocumentError, match="stale"):
        replace_source_text_line(
            session.current_path,
            stale_path,
            1,
            selected.handle,
            "VWXYZ",
            approved_read_roots=(work,),
            approved_write_roots=(tmp_path,),
        )
    assert not stale_path.exists()
    manager.close_all()


def test_source_text_replacement_supports_explicit_equal_width_simple_font(tmp_path: Path) -> None:
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject

    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/MeasuredFixture"),
                            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
                            NameObject("/FirstChar"): NumberObject(65),
                            NameObject("/Widths"): ArrayObject([NumberObject(500), NumberObject(600)]),
                        }
                    )
                }
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 72 700 Td (AB) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    source = tmp_path / "measured-font-source.pdf"
    with source.open("wb") as output:
        writer.write(output)
    before_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    selected = next(item for item in inspect_page_content(source, 1).objects if item.kind == "text_run")
    destination = tmp_path / "measured-font-edited.pdf"
    replace_source_text_line(
        source,
        destination,
        1,
        selected.handle,
        "BA",
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(destination)
    assert "BA" in (reader.pages[0].extract_text() or "")
    assert "AB" not in (reader.pages[0].extract_text() or "")
    renderer = PdfiumRenderer(destination)
    try:
        assert renderer.render_page(1, scale=0.2)
    finally:
        renderer.close()
    refused = tmp_path / "measured-font-refused.pdf"
    with pytest.raises(ValueError, match="measured font advance"):
        replace_source_text_line(
            source,
            refused,
            1,
            selected.handle,
            "AA",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not refused.exists()
    spacing_refused = tmp_path / "measured-font-spacing-refused.pdf"
    with pytest.raises(ValueError, match="number of spaces"):
        replace_source_text_line(
            source,
            spacing_refused,
            1,
            selected.handle,
            "A ",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not spacing_refused.exists()
    undefined_width = tmp_path / "measured-font-undefined-width.pdf"
    with pytest.raises(UnsupportedDocumentError, match="does not define widths"):
        replace_source_text_line(
            source,
            undefined_width,
            1,
            selected.handle,
            "AC",
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not undefined_width.exists()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before_hash


def test_app_added_image_edit_refuses_out_of_bounds_without_output(tmp_path: Path) -> None:
    source = tmp_path / "image-source.pdf"
    create_text_pdf(source, "Base", approved_write_roots=(tmp_path,))
    image = tmp_path / "overlay.png"
    Image.new("RGB", (10, 8), "blue").save(image)
    added = tmp_path / "image-added.pdf"
    add_image_to_page(
        source,
        added,
        1,
        image.read_bytes(),
        20,
        30,
        100,
        None,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    output = tmp_path / "invalid-move.pdf"
    with pytest.raises(ValueError, match="bounds"):
        transform_added_image(
            added,
            output,
            1,
            "TPImage",
            600,
            700,
            200,
            100,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not output.exists()


def test_app_added_text_can_be_edited_without_rewriting_source_text(tmp_path: Path) -> None:
    source = tmp_path / "text-source.pdf"
    create_text_pdf(source, "Source-authored text", approved_write_roots=(tmp_path,))
    added = tmp_path / "text-added.pdf"
    add_text_to_page(
        source,
        added,
        1,
        "Initial added text",
        72,
        700,
        12,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    blocks = list_added_text(added, 1)
    assert len(blocks) == 1 and blocks[0][1].startswith("Initial added text")
    output = tmp_path / "text-edited.pdf"
    edit_added_text(
        added,
        output,
        1,
        blocks[0][0],
        "Revised added text",
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    extracted = PdfReader(output).pages[0].extract_text() or ""
    assert "Source-authored text" in extracted
    assert "Revised added text" in extracted
    assert "Initial added text" not in extracted


def test_app_added_text_moves_as_one_tagged_block_and_preserves_other_content(tmp_path: Path) -> None:
    source = tmp_path / "move-text-source.pdf"
    create_text_pdf(source, "Source-authored text", approved_write_roots=(tmp_path,))
    first = tmp_path / "move-text-first.pdf"
    add_text_to_page(
        source,
        first,
        1,
        "Move this block",
        72,
        700,
        12,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    second = tmp_path / "move-text-second.pdf"
    add_text_to_page(
        first,
        second,
        1,
        "Leave this block",
        280,
        600,
        16,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    original = list_added_text_placements(second, 1)
    assert len(original) == 2
    output = tmp_path / "move-text-output.pdf"

    move_added_text(
        second,
        output,
        1,
        original[0].text_id,
        35,
        -40,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )

    moved = list_added_text_placements(output, 1)
    assert len(moved) == 2
    assert moved[0].text_id == original[0].text_id
    assert moved[0].text == original[0].text
    assert moved[0].bounds == pytest.approx(
        tuple(v + d for v, d in zip(original[0].bounds, (35, -40, 35, -40), strict=True))
    )
    assert moved[1] == original[1]
    extracted = PdfReader(output).pages[0].extract_text() or ""
    assert "Source-authored text" in extracted
    assert "Move this block" in extracted
    assert "Leave this block" in extracted
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash

    stale_output = tmp_path / "move-text-stale.pdf"
    with pytest.raises(UnsupportedDocumentError, match="stale"):
        move_added_text(
            output,
            stale_output,
            1,
            "97bc32f9-845f-45fb-9cf3-7af002b4cce1",
            1,
            1,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not stale_output.exists()

    rotated = tmp_path / "move-text-rotated.pdf"
    rotated_writer = PdfWriter()
    rotated_writer.append(PdfReader(second))
    rotated_writer.pages[0].rotate(90)
    with rotated.open("wb") as stream:
        rotated_writer.write(stream)
    rotated_output = tmp_path / "move-text-rotated-output.pdf"
    with pytest.raises(UnsupportedDocumentError):
        move_added_text(
            rotated,
            rotated_output,
            1,
            original[0].text_id,
            1,
            1,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(tmp_path,),
        )
    assert not rotated_output.exists()
