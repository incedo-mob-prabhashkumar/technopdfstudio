"""Offscreen Qt smoke tests for viewer state and stale render handling."""

from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox, QPushButton, QToolButton

from technopdf.pdf.models import PdfDocumentInfo, PdfPageInfo
from technopdf.ui.window import MainWindow


class _FakeRenderer:
    def __init__(self, path: Path) -> None:
        self.info = PdfDocumentInfo(source_path=path, page_count=4)
        self.closed = False

    def page_info(self, page_number: int) -> PdfPageInfo:
        return PdfPageInfo(page_number, 400, 600, rotation_degrees=90 if page_number == 2 else 0)

    def render_page(self, page_number: int, scale: float) -> bytes:
        del page_number, scale
        image = QImage(80, 120, QImage.Format.Format_RGB32)
        image.fill(0xFF336699)
        output = QByteArray()
        buffer = QBuffer(output)
        assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        assert image.save(buffer, "PNG")
        return bytes(output)

    def close(self) -> None:
        self.closed = True


class _FakeDocument:
    def __init__(self, path: Path) -> None:
        self.info = PdfDocumentInfo(source_path=path, page_count=4)
        self.renderer = _FakeRenderer(path)
        self.closed = False

    def close(self) -> None:
        self.closed = True
        self.renderer.close()


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def _add_document(window: MainWindow, path: Path) -> _FakeDocument:
    document = _FakeDocument(path)
    resolved = path.resolve()
    window._opening_generations[resolved] = 1
    window._open_finished(str(resolved), 1, document, "")
    return document


def _wait_until(qapp: QApplication, predicate: object, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():  # type: ignore[operator]
        qapp.processEvents()
        if time.monotonic() >= deadline:
            raise AssertionError("timed out waiting for the Qt worker result")
        time.sleep(0.01)


def _canvas_point_for_pdf(pane: object, x: float, y: float, page_width: float, page_height: float) -> QPoint:
    """Map known PDF user coordinates to the canvas widget's local Qt coordinates."""
    page_label = pane.page_label  # type: ignore[attr-defined]
    pixmap = page_label.pixmap()
    assert pixmap is not None and not pixmap.isNull()
    size = pixmap.deviceIndependentSize()
    origin_x = max(0.0, (page_label.width() - size.width()) / 2)
    origin_y = max(0.0, (page_label.height() - size.height()) / 2)
    return QPoint(
        round(origin_x + x / page_width * size.width()),
        round(origin_y + (1 - y / page_height) * size.height()),
    )


def _write_pdf(path: Path, password: str | None = None) -> None:
    writer = PdfWriter()
    for width, height in ((300, 500), (600, 400), (400, 700)):
        writer.add_blank_page(width=width, height=height)
    if password:
        writer.encrypt(password)
    with path.open("wb") as stream:
        writer.write(stream)


def test_workspace_shell_exposes_reference_modes_and_interactive_tool_rail(qapp: QApplication) -> None:
    window = MainWindow()
    assert [window.workspace_modes.tabText(i) for i in range(window.workspace_modes.count())] == [
        "All Tools",
        "Read",
        "Edit",
        "Convert",
        "E-Sign",
    ]
    assert window.workspace_modes.currentIndex() == 1
    assert window.tool_select_text.isEnabled()
    assert window.tool_select_image.isEnabled()
    assert window.tabs.documentMode()
    assert window.tabs.isMovable()
    assert window.document_tabs.count() == 0
    assert window.home_button.text() == "Home"
    assert window.open_button.text() == "Open"
    assert window.menu_button.menu() is not None
    assert window.tool_select_text.width() == 36
    assert window.inspector.isHidden()
    assert window.layout_mode.count() == 4
    assert window.layout_mode.isEnabled()
    assert window.dark_action.isChecked()
    window.tool_select_text.click()
    assert window.select_source_text_action.isChecked()
    window.tool_select_image.click()
    assert window.select_added_image_action.isChecked()
    window.close()


def test_home_surface_routes_selected_action_after_dialog_closes(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    opened: list[bool] = []
    window.open_dialog = lambda: opened.append(True)  # type: ignore[method-assign]

    def choose_open(dialog: QDialog) -> QDialog.DialogCode:
        button = next(item for item in dialog.findChildren(QPushButton) if item.text() == "Open PDF…")
        button.click()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", choose_open)
    window.show_home()
    assert opened == [True]
    window.close()


def test_inspector_rail_toggles_properties_panel(qapp: QApplication) -> None:
    window = MainWindow()
    button = next(item for item in window.inspector_rail.findChildren(QToolButton))
    assert window.inspector.isHidden()
    button.click()
    assert not window.inspector.isHidden()
    button.click()
    assert window.inspector.isHidden()
    window.close()


def test_pages_rail_toggles_thumbnails_without_replacing_document_view(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    _add_document(window, tmp_path / "pages.pdf")
    pane = window._active_pane()
    assert pane is not None and pane.thumbnails.isHidden()
    button = next(
        item
        for item in window.inspector_rail.findChildren(QToolButton)
        if item.toolTip() == "Show or hide page thumbnails"
    )
    button.click()
    assert not pane.thumbnails.isHidden()
    assert window._active_pane() is pane
    button.click()
    assert pane.thumbnails.isHidden()
    window.close()


def test_inspector_tracks_active_page_and_zoom(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    _add_document(window, tmp_path / "inspector.pdf")
    window._toggle_inspector()
    assert "Page 1 of 4" in window.inspector_details.text()
    window.zoom_by(1.2)
    assert window.zoom_label.text() == "120%"
    assert "Zoom 120%" in window.inspector_details.text()
    window.set_page(2)
    assert "Page 2 of 4" in window.inspector_details.text()
    window.close()


def test_tabs_navigation_zoom_and_close(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    first = _add_document(window, tmp_path / "one.pdf")
    second = _add_document(window, tmp_path / "two.pdf")
    qapp.processEvents()

    assert window.tabs.count() == 2
    assert window.document_tabs.count() == 2
    assert window.document_tabs.tabText(0) == "one.pdf"
    assert window.document_tabs.tabText(1) == "two.pdf"
    assert window._active_pane() is not None
    window.document_tabs.setCurrentIndex(0)
    assert window._active_state is not None and window._active_state.document is first
    window.set_page(3)
    assert window._active_state is not None and window._active_state.page == 3
    old_zoom = window._active_state.zoom
    window.zoom_by(1.2)
    assert window._active_state.zoom > old_zoom

    window.close_tab(0)
    assert first.closed
    assert not second.closed
    window.close()
    qapp.processEvents()


def test_multipage_layout_geometry_scroll_cover_and_bounded_rendering(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    _add_document(window, tmp_path / "layouts.pdf")
    window.show()
    pane = window._active_pane()
    assert pane is not None
    window.layout_mode.setCurrentIndex(1)
    qapp.processEvents()
    assert len(pane.page_rects) == 4
    assert pane.page_rects[2].top() > pane.page_rects[1].bottom()
    _wait_until(qapp, lambda: bool(pane.visible_canvases) and not window._jobs)
    assert len(pane.visible_canvases) <= 8
    window.set_page(4)
    qapp.processEvents()
    assert pane.scroll_area.verticalScrollBar().value() > 0
    window.layout_mode.setCurrentIndex(2)
    qapp.processEvents()
    assert set(pane.page_rects) == {3, 4}
    assert pane.page_rects[3].top() == pane.page_rects[4].top()
    assert pane.page_rects[4].left() > pane.page_rects[3].right()
    window.step_page(-1)
    assert set(pane.page_rects) == {1, 2}
    window.step_page(1)
    assert set(pane.page_rects) == {3, 4}
    window.cover_checkbox.setChecked(True)
    window.set_page(1)
    assert set(pane.page_rects) == {1}
    window.set_page(2)
    assert set(pane.page_rects) == {2, 3}
    window.layout_mode.setCurrentIndex(3)
    assert len(pane.page_rects) == 4
    assert pane.page_rects[1].top() < pane.page_rects[2].top()
    assert pane.page_rects[2].top() == pane.page_rects[3].top()
    window.layout_mode.setCurrentIndex(0)
    assert pane.scroll_area.widget() is pane.single_canvas
    window.close()


def test_navigation_indicator_does_not_reenter_and_selection_modes_are_exclusive(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    _add_document(window, tmp_path / "events.pdf")
    scheduled: list[int] = []
    monkeypatch.setattr(
        window,
        "_schedule_render",
        lambda state, page, scale, thumbnail: scheduled.append(page) if not thumbnail else None,
    )
    window.set_page(3)
    assert scheduled == [3]
    assert window.page_spin.value() == 3
    window.select_source_text_action.setChecked(True)
    window.select_added_image_action.setChecked(True)
    assert not window.select_source_text_action.isChecked()
    assert window.select_added_image_action.isChecked()
    window.close()


def test_stale_render_result_is_discarded(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    _add_document(window, tmp_path / "stale.pdf")
    state = window._active_state
    assert state is not None
    window._schedule_render(state, 1, 1.0, False)
    request = window._active_request
    state.generation = -1

    image = QImage(8, 8, QImage.Format.Format_RGB32)
    payload = QByteArray()
    buffer = QBuffer(payload)
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    window._render_finished(request, 1, 0, bytes(payload), "")

    assert (1, 100) not in state.cache
    window.close()
    qapp.processEvents()


def test_selected_text_properties_persist_and_undo_through_inspector(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from technopdf.pdf.creation import add_text_to_page, list_added_text_placements
    from technopdf.pdf.operations import create_blank_pdf

    blank, source = tmp_path / "blank.pdf", tmp_path / "text.pdf"
    create_blank_pdf(blank, 612, 792, 1, approved_write_roots=(tmp_path,))
    add_text_to_page(
        blank,
        source,
        1,
        "Inspector text",
        x=72,
        y=600,
        font_size=12,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    original = source.read_bytes()
    window = MainWindow()
    window.open_path(source)
    _wait_until(qapp, lambda: window._active_state is not None)
    state = window._active_state
    pane = window._active_pane()
    assert state is not None and pane is not None and state.document.session is not None
    session = state.document.session
    window.select_source_text_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 604 / 792)
    assert window.text_size_button.isEnabled()
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *_args: (18.0, True))
    window.text_size_button.click()
    _wait_until(qapp, lambda: session.revision == 1 and not window._busy_documents)
    font_sizes = [
        float(op[0][1]) for op in PdfReader(session.current_path).pages[0].get_contents().operations if op[1] == b"Tf"
    ]
    assert 18 in font_sizes
    window.select_source_text_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 604 / 792)
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    window.delete_text_button.click()
    _wait_until(qapp, lambda: session.revision == 2 and not window._busy_documents)
    assert list_added_text_placements(session.current_path, 1) == ()
    window.undo_document()
    _wait_until(qapp, lambda: bool(list_added_text_placements(session.current_path, 1)) and not window._busy_documents)
    output = tmp_path / "saved.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args: (str(output), ""))
    window.save_as()
    _wait_until(qapp, lambda: output.is_file() and not window._busy_documents)
    assert "Inspector text" in PdfReader(output).pages[0].extract_text()
    assert source.read_bytes() == original
    window.close()


def test_open_worker_is_retained_and_opens_real_pdf(qapp: QApplication, tmp_path: Path) -> None:
    path = tmp_path / "three-pages.pdf"
    _write_pdf(path)
    window = MainWindow()
    window.open_path(path)

    _wait_until(qapp, lambda: window._active_state is not None)

    assert window.tabs.count() == 1
    assert window._active_state is not None
    assert window._active_state.document.info.page_count == 3
    assert window._active_state.document.session is not None
    assert window._active_state.document.unavailable_reason is None
    assert not window._open_jobs
    window.close()
    qapp.processEvents()


def test_inspect_page_content_action_shows_real_revision_inventory(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from technopdf.pdf.creation import create_text_pdf

    path = tmp_path / "content-inventory.pdf"
    create_text_pdf(path, "Native inventory text", approved_write_roots=(tmp_path,))
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    state = window._active_state
    assert state is not None and state.document.session is not None
    revision = state.document.session.revision
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "information", lambda _parent, title, text: shown.append((title, text)))

    window.inspect_page_content_dialog()

    assert shown and shown[0][0] == "Page Content Inventory"
    assert "Native inventory text" in shown[0][1]
    assert "Read-only inventory" in shown[0][1]
    assert state.document.session.revision == revision
    window.close()
    qapp.processEvents()


def test_supported_image_canvas_click_selects_unrotated_source_image(qapp: QApplication, tmp_path: Path) -> None:
    from PIL import Image

    from technopdf.pdf.creation import add_image_to_page, create_text_pdf

    source = tmp_path / "canvas-source.pdf"
    create_text_pdf(source, "Canvas source", approved_write_roots=(tmp_path,))
    image = tmp_path / "canvas-image.png"
    Image.new("RGB", (8, 6), "orange").save(image)
    path = tmp_path / "canvas-image.pdf"
    add_image_to_page(
        source,
        path,
        1,
        image.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)

    window._handle_canvas_click(pane, 80 / 612, 1 - 80 / 792)
    assert window._selected_image is not None

    assert pane.page_label._selection == pytest.approx((40 / 612, 1 - 110 / 792, 120 / 612, 1 - 50 / 792))
    assert window._selected_image is not None
    assert window._selected_image[2]
    window.close()
    qapp.processEvents()


@pytest.mark.parametrize(("page_width", "page_height"), ((612.0, 792.0), (792.0, 612.0)))
@pytest.mark.parametrize("zoom", (0.5, 1.0, 1.5, 2.0))
def test_canvas_mouse_hit_testing_uses_widget_local_dip_coordinates(
    qapp: QApplication, tmp_path: Path, page_width: float, page_height: float, zoom: float
) -> None:
    """Exercise real QLabel mouse events across zoom and portrait/landscape layouts."""
    from PIL import Image

    from technopdf.pdf.creation import add_image_to_page, inspect_page_content

    source = tmp_path / f"canvas-mouse-{page_width:g}x{page_height:g}.pdf"
    writer = PdfWriter()
    writer.add_blank_page(page_width, page_height)
    with source.open("wb") as output:
        writer.write(output)
    raster = tmp_path / "canvas-mouse.png"
    Image.new("RGB", (8, 6), "orange").save(raster)
    path = tmp_path / f"canvas-mouse-{page_width:g}x{page_height:g}-image.pdf"
    image_y = page_height - 130
    add_image_to_page(
        source,
        path,
        1,
        raster.read_bytes(),
        40,
        image_y,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )

    window = MainWindow()
    window.resize(960, 720)
    window.show()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    pane.state.zoom = zoom
    pane.show_page(1)
    key = (1, round(zoom * 100))
    _wait_until(qapp, lambda: key in pane.state.cache)
    qapp.processEvents()
    if zoom >= 1.5:
        pane.scroll_area.horizontalScrollBar().setValue(12)
        pane.scroll_area.verticalScrollBar().setValue(48)
        qapp.processEvents()

    objects = inspect_page_content(pane.state.document.session.current_path, 1).objects  # type: ignore[union-attr]
    image_object = next(item for item in objects if item.kind == "image")
    assert image_object.bounds == pytest.approx((40, image_y, 120, image_y + 60))
    window.select_added_image_action.setChecked(True)
    click = _canvas_point_for_pdf(pane, 80, image_y + 30, page_width, page_height)
    QTest.mouseClick(pane.page_label, Qt.MouseButton.LeftButton, pos=click)
    qapp.processEvents()
    assert window._selected_image is not None, window.statusBar().currentMessage()
    assert window._selected_image[2] == image_object.handle
    assert pane.page_label._selection == pytest.approx(
        (40 / page_width, 1 - (image_y + 60) / page_height, 120 / page_width, 1 - image_y / page_height)
    )

    outside = _canvas_point_for_pdf(pane, page_width - 20, page_height - 20, page_width, page_height)
    QTest.mouseClick(pane.page_label, Qt.MouseButton.LeftButton, pos=outside)
    qapp.processEvents()
    assert window._selected_image is None
    assert pane.page_label._selection is None
    window.close()
    qapp.processEvents()


@pytest.mark.parametrize("device_pixel_ratio", (1.5, 2.0))
def test_canvas_mouse_hit_testing_uses_device_independent_pixmap_size(
    qapp: QApplication, tmp_path: Path, device_pixel_ratio: float
) -> None:
    from PIL import Image
    from PySide6.QtGui import QPixmap

    from technopdf.pdf.creation import add_image_to_page

    source = tmp_path / f"canvas-dpr-{device_pixel_ratio}.pdf"
    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    with source.open("wb") as output:
        writer.write(output)
    raster = tmp_path / "canvas-dpr.png"
    Image.new("RGB", (8, 6), "orange").save(raster)
    path = tmp_path / f"canvas-dpr-{device_pixel_ratio}-image.pdf"
    add_image_to_page(
        source,
        path,
        1,
        raster.read_bytes(),
        40,
        662,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    window = MainWindow()
    window.show()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    pixmap = QPixmap(pane.page_label.pixmap())
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    pane.page_label.setPixmap(pixmap)
    qapp.processEvents()
    window.select_added_image_action.setChecked(True)
    QTest.mouseClick(
        pane.page_label,
        Qt.MouseButton.LeftButton,
        pos=_canvas_point_for_pdf(pane, 80, 692, 612, 792),
    )
    qapp.processEvents()
    assert window._selected_image is not None, window.statusBar().currentMessage()
    window.close()
    qapp.processEvents()


@pytest.mark.parametrize("geometry", ("rotated", "offset-crop"))
def test_canvas_mouse_selection_refuses_unsupported_page_geometry(
    qapp: QApplication, tmp_path: Path, geometry: str
) -> None:
    from PIL import Image
    from pypdf import PdfReader
    from pypdf.generic import RectangleObject

    from technopdf.pdf.creation import add_image_to_page

    source = tmp_path / f"canvas-{geometry}-source.pdf"
    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    with source.open("wb") as output:
        writer.write(output)
    raster = tmp_path / "canvas-unsupported.png"
    Image.new("RGB", (8, 6), "orange").save(raster)
    intermediate = tmp_path / f"canvas-{geometry}-intermediate.pdf"
    add_image_to_page(
        source,
        intermediate,
        1,
        raster.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    reader = PdfReader(intermediate)
    writer = PdfWriter()
    writer.append(reader)
    page = writer.pages[0]
    if geometry == "rotated":
        page.rotate(90)
        expected_reason = "zero rotation"
    else:
        page.cropbox = RectangleObject((10, 10, 602, 782))
        expected_reason = "origin at (0, 0)"
    path = tmp_path / f"canvas-{geometry}.pdf"
    with path.open("wb") as output:
        writer.write(output)

    window = MainWindow()
    window.show()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)
    QTest.mouseClick(pane.page_label, Qt.MouseButton.LeftButton, pos=pane.page_label.rect().center())
    qapp.processEvents()
    assert window._selected_image is None
    assert pane.page_label._selection is None
    assert expected_reason in window.statusBar().currentMessage()
    assert not window.select_added_image_action.isChecked()
    window.close()
    qapp.processEvents()


def test_canvas_resize_text_edit_save_as_close_reopen_real_pdf(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drive selection and resize through widget events, then use the real Save As action."""
    import hashlib

    from PIL import Image
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    from technopdf.pdf.creation import add_image_to_page, inspect_page_content
    from technopdf.pdf.render import PdfiumRenderer

    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, message: errors.append(message))

    source = tmp_path / "p3-mouse-source.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    writer.add_blank_page(612, 792)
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
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 14 Tf 72 700 Td (ABCDE) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    with source.open("wb") as output:
        writer.write(output)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()

    raster = tmp_path / "p3-mouse-image.png"
    Image.new("RGB", (12, 8), "orange").save(raster)
    working_input = tmp_path / "p3-mouse-input.pdf"
    add_image_to_page(
        source,
        working_input,
        2,
        raster.read_bytes(),
        40,
        500,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    output_pdf = tmp_path / "p3-mouse-edited.pdf"
    monkeypatch.setattr(QInputDialog, "getText", lambda *_args, **_kwargs: ("VWXYZ", True))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, **_kwargs: (str(output_pdf), "PDF"))

    window = MainWindow()
    window.show()
    window.open_path(working_input)
    _wait_until(qapp, lambda: window._active_state is not None)
    state = window._active_state
    pane = window._active_pane()
    assert state is not None and pane is not None and state.document.session is not None
    pane.show_page(2)
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    initial_revision = state.document.session.revision
    evidence_dir = Path(__file__).resolve().parents[1] / "docs" / "evidence" / "p3"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    def capture_evidence(name: str) -> None:
        qapp.processEvents()
        assert window.grab().save(str(evidence_dir / name))

    # Click the real image through QLabel mouse events and resize from its lower-right handle.
    window.select_added_image_action.setChecked(True)
    QTest.mouseClick(
        pane.page_label,
        Qt.MouseButton.LeftButton,
        pos=_canvas_point_for_pdf(pane, 80, 530, 612, 792),
    )
    qapp.processEvents()
    assert window._selected_image is not None, window.statusBar().currentMessage()
    assert pane.page_label._selection is not None
    capture_evidence("qt-image-selected.png")
    QTest.mousePress(
        pane.page_label,
        Qt.MouseButton.LeftButton,
        pos=_canvas_point_for_pdf(pane, 115, 505, 612, 792),
    )
    assert window._image_gesture is not None and window._image_gesture[6] == "resize"
    end = _canvas_point_for_pdf(pane, 140, 480, 612, 792)
    local = QPointF(end)
    global_pos = QPointF(pane.page_label.mapToGlobal(end))
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        local,
        global_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(pane.page_label, move)
    QTest.mouseRelease(
        pane.page_label,
        Qt.MouseButton.LeftButton,
        pos=end,
    )
    _wait_until(qapp, lambda: state.document.session is not None and state.document.session.revision > initial_revision)
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    resized = next(
        item for item in inspect_page_content(state.document.session.current_path, 2).objects if item.kind == "image"
    )
    assert resized.bounds == pytest.approx((40, 480, 140, 560))
    capture_evidence("qt-image-resized.png")

    # Exercise the real undo/redo actions and verify the image object each time.
    window.undo_document()
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    undone = next(
        item for item in inspect_page_content(state.document.session.current_path, 2).objects if item.kind == "image"
    )
    assert undone.bounds == pytest.approx((40, 500, 120, 560))
    window.redo_document()
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    redone = next(
        item for item in inspect_page_content(state.document.session.current_path, 2).objects if item.kind == "image"
    )
    assert redone.bounds == pytest.approx((40, 480, 140, 560))

    # Select and replace an actual supported source-authored Courier line by mouse.
    pane.show_page(1)
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    text_object = next(
        item
        for item in inspect_page_content(state.document.session.current_path, 1).objects
        if item.kind == "text_run" and item.text == "ABCDE"
    )
    assert text_object.bounds is not None
    window.select_source_text_action.setChecked(True)
    text_x = (text_object.bounds[0] + text_object.bounds[2]) / 2
    text_y = (text_object.bounds[1] + text_object.bounds[3]) / 2
    QTest.mouseClick(
        pane.page_label,
        Qt.MouseButton.LeftButton,
        pos=_canvas_point_for_pdf(pane, text_x, text_y, 612, 792),
    )
    qapp.processEvents()
    assert window._selected_text is not None, window.statusBar().currentMessage()
    assert pane.page_label._selection is not None
    capture_evidence("qt-text-selected.png")
    window.replace_selected_source_text()
    _wait_until(qapp, lambda: id(state) not in window._busy_documents or errors)
    assert not errors
    assert state.document.session.revision > initial_revision

    # Trigger the application's QAction and save handler; only the native dialog result is controlled.
    window.save_as_action.trigger()
    _wait_until(qapp, lambda: output_pdf.exists() and not state.is_dirty)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash

    window.close_tab(window.tabs.indexOf(pane))
    assert window.tabs.count() == 0
    window.open_path(output_pdf)
    _wait_until(
        qapp,
        lambda: (
            window._active_state is not None and window._active_state.document.info.source_path == output_pdf.resolve()
        ),
    )
    _wait_until(
        qapp, lambda: window._active_pane() is not None and window._active_pane().page_label.pixmap() is not None
    )
    capture_evidence("qt-saved-reopened.png")

    reopened = PdfReader(output_pdf)
    assert len(reopened.pages) == 2
    extracted = reopened.pages[0].extract_text() or ""
    assert "VWXYZ" in extracted and "ABCDE" not in extracted
    persisted_image = next(item for item in inspect_page_content(output_pdf, 2).objects if item.kind == "image")
    assert persisted_image.bounds == pytest.approx((40, 480, 140, 560))
    renderer = PdfiumRenderer(output_pdf)
    try:
        rendered = renderer.render_page(2)
        assert Image.open(__import__("io").BytesIO(rendered)).size == (612, 792)
    finally:
        renderer.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
    window.close()
    qapp.processEvents()


def test_canvas_drag_moves_added_text_with_preview_cancel_history_and_save_reopen(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    from dataclasses import replace

    from PIL import Image
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    from technopdf.pdf.creation import (
        add_image_to_page,
        add_text_to_page,
        inspect_page_content,
        list_added_text_placements,
    )
    from technopdf.pdf.render import PdfiumRenderer

    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, message: errors.append(message))
    source = tmp_path / "text-drag-source.pdf"
    writer = PdfWriter()
    source_page = writer.add_blank_page(612, 792)
    source_page[NameObject("/Resources")] = DictionaryObject(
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
    source_stream = DecodedStreamObject()
    source_stream.set_data(b"BT /F1 14 Tf 50 740 Td (Source authored text remains) Tj ET")
    source_page[NameObject("/Contents")] = writer._add_object(source_stream)
    with source.open("wb") as output_file:
        writer.write(output_file)
    first_added = tmp_path / "text-drag-first.pdf"
    add_text_to_page(
        source,
        first_added,
        1,
        "Move only this block",
        72,
        700,
        14,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    second_added = tmp_path / "text-drag-second.pdf"
    add_text_to_page(
        first_added,
        second_added,
        1,
        "Neighbor stays in place",
        300,
        500,
        14,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    image_path = tmp_path / "text-drag.png"
    Image.new("RGB", (12, 8), "orange").save(image_path)
    working_input = tmp_path / "text-drag-input.pdf"
    add_image_to_page(
        second_added,
        working_input,
        1,
        image_path.read_bytes(),
        40,
        40,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "text-drag-saved.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, **_kwargs: (str(output), "PDF"))

    window = MainWindow()
    window.show()
    window.open_path(working_input)
    _wait_until(qapp, lambda: window._active_state is not None)
    state = window._active_state
    pane = window._active_pane()
    assert state is not None and pane is not None and state.document.session is not None
    window.fit_page(width_only=False)
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    before = list_added_text_placements(state.document.session.current_path, 1)
    assert len(before) == 2
    image_before = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    source_text = next(
        item
        for item in inspect_page_content(state.document.session.current_path, 1).objects
        if item.kind == "text_run" and item.text == "Source authored text remains"
    )
    assert source_text.bounds is not None
    initial_revision = state.document.session.revision

    # Existing source-authored lines remain selectable for replacement but are not moved by this bounded feature.
    window.select_source_text_action.setChecked(True)
    source_center = (
        (source_text.bounds[0] + source_text.bounds[2]) / 2,
        (source_text.bounds[1] + source_text.bounds[3]) / 2,
    )
    source_point = _canvas_point_for_pdf(pane, *source_center, 612, 792)
    QTest.mouseClick(pane.page_label, Qt.MouseButton.LeftButton, pos=source_point)
    assert window._selected_text is not None and window._selected_added_text is None
    QTest.mousePress(pane.page_label, Qt.MouseButton.LeftButton, pos=source_point)
    assert window._text_gesture is None
    QTest.mouseRelease(pane.page_label, Qt.MouseButton.LeftButton, pos=source_point)
    assert state.document.session.revision == initial_revision

    target = before[0]
    start_pdf = ((target.bounds[0] + target.bounds[2]) / 2, (target.bounds[1] + target.bounds[3]) / 2)
    window.select_source_text_action.setChecked(True)
    import technopdf.pdf.creation as creation_module

    actual_inventory = creation_module.inspect_page_content

    def inventory_without_text(path: Path, page_number: int) -> object:
        inventory = actual_inventory(path, page_number)
        return replace(inventory, objects=tuple(item for item in inventory.objects if item.kind != "text_run"))

    with monkeypatch.context() as context:
        context.setattr(
            creation_module,
            "inspect_page_content",
            inventory_without_text,
        )
        QTest.mouseClick(
            pane.page_label,
            Qt.MouseButton.LeftButton,
            pos=_canvas_point_for_pdf(pane, *start_pdf, 612, 792),
        )
    assert window._selected_added_text is not None, window.statusBar().currentMessage()
    assert pane.page_label._selection is not None

    delta = (31.0, -24.0)
    start = _canvas_point_for_pdf(pane, *start_pdf, 612, 792)
    end = _canvas_point_for_pdf(pane, start_pdf[0] + delta[0], start_pdf[1] + delta[1], 612, 792)
    QTest.mousePress(pane.page_label, Qt.MouseButton.LeftButton, pos=start)
    assert window._text_gesture is not None
    local, global_pos = QPointF(end), QPointF(pane.page_label.mapToGlobal(end))
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        local,
        global_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(pane.page_label, move)
    preview = pane.page_label._selection
    assert preview is not None
    assert preview != pytest.approx(window._image_bounds_to_canvas(target.bounds, 612, 792))
    QTest.mouseRelease(pane.page_label, Qt.MouseButton.LeftButton, pos=end)
    _wait_until(
        qapp, lambda: state.document.session is not None and state.document.session.revision == initial_revision + 1
    )
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    assert not errors

    moved = list_added_text_placements(state.document.session.current_path, 1)
    assert moved[0].bounds == pytest.approx(
        tuple(a + b for a, b in zip(target.bounds, (delta[0], delta[1], delta[0], delta[1]), strict=True)), abs=2.0
    )
    assert moved[0].text == target.text
    assert moved[1] == before[1]
    image_after = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    assert image_after.bounds == pytest.approx(image_before.bounds)
    extracted = PdfReader(state.document.session.current_path).pages[0].extract_text() or ""
    assert "Move only this block" in extracted
    assert "Neighbor stays in place" in extracted
    assert "Source authored text remains" in extracted

    # Undo and redo must restore one exact logical movement each.
    window.undo_document()
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    undone = list_added_text_placements(state.document.session.current_path, 1)
    assert undone[0].bounds == pytest.approx(target.bounds)
    window.redo_document()
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    redone = list_added_text_placements(state.document.session.current_path, 1)
    assert redone[0].bounds == pytest.approx(moved[0].bounds)

    # Escape cancels a live preview without adding a revision.
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    moved_target = redone[0]
    moved_center = (
        (moved_target.bounds[0] + moved_target.bounds[2]) / 2,
        (moved_target.bounds[1] + moved_target.bounds[3]) / 2,
    )
    window.select_source_text_action.setChecked(True)
    QTest.mouseClick(
        pane.page_label, Qt.MouseButton.LeftButton, pos=_canvas_point_for_pdf(pane, *moved_center, 612, 792)
    )
    assert window._selected_added_text is not None
    cancel_end = _canvas_point_for_pdf(pane, moved_center[0] + 20, moved_center[1] + 10, 612, 792)
    QTest.mousePress(
        pane.page_label, Qt.MouseButton.LeftButton, pos=_canvas_point_for_pdf(pane, *moved_center, 612, 792)
    )
    cancel_move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(cancel_end),
        QPointF(pane.page_label.mapToGlobal(cancel_end)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(pane.page_label, cancel_move)
    preview_bounds = pane.page_label._selection
    assert preview_bounds is not None
    QTest.keyClick(pane.page_label, Qt.Key.Key_Escape)
    assert window._text_gesture is None
    assert pane.page_label._selection == pytest.approx(window._image_bounds_to_canvas(moved_target.bounds, 612, 792))
    assert state.document.session.revision == initial_revision + 3
    QTest.mouseRelease(pane.page_label, Qt.MouseButton.LeftButton, pos=cancel_end)
    assert state.document.session.revision == initial_revision + 3

    # A second block also moves through actual widget events at a different zoom.
    window.zoom_by(1.3)
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    second_target = list_added_text_placements(state.document.session.current_path, 1)[1]
    second_center = (
        (second_target.bounds[0] + second_target.bounds[2]) / 2,
        (second_target.bounds[1] + second_target.bounds[3]) / 2,
    )
    window.select_source_text_action.setChecked(True)
    QTest.mouseClick(
        pane.page_label, Qt.MouseButton.LeftButton, pos=_canvas_point_for_pdf(pane, *second_center, 612, 792)
    )
    assert window._selected_added_text is not None
    second_start = _canvas_point_for_pdf(pane, *second_center, 612, 792)
    second_end = _canvas_point_for_pdf(pane, second_center[0] - 18, second_center[1] + 12, 612, 792)
    QTest.mousePress(pane.page_label, Qt.MouseButton.LeftButton, pos=second_start)
    second_move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(second_end),
        QPointF(pane.page_label.mapToGlobal(second_end)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(pane.page_label, second_move)
    QTest.mouseRelease(pane.page_label, Qt.MouseButton.LeftButton, pos=second_end)
    _wait_until(
        qapp, lambda: state.document.session is not None and state.document.session.revision == initial_revision + 4
    )
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    after_second_move = list_added_text_placements(state.document.session.current_path, 1)
    assert after_second_move[0].bounds == pytest.approx(moved[0].bounds)
    assert after_second_move[1].bounds != pytest.approx(second_target.bounds)

    window.save_as_action.trigger()
    _wait_until(qapp, lambda: output.exists() and not state.is_dirty)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
    window.close_tab(window.tabs.indexOf(pane))
    window.open_path(output)
    _wait_until(
        qapp,
        lambda: window._active_state is not None and window._active_state.document.info.source_path == output.resolve(),
    )
    _wait_until(
        qapp, lambda: window._active_pane() is not None and window._active_pane().page_label.pixmap() is not None
    )
    persisted = list_added_text_placements(output, 1)
    assert persisted[0].bounds == pytest.approx(moved[0].bounds)
    assert persisted[1].bounds == pytest.approx(after_second_move[1].bounds)
    assert persisted[1].text == before[1].text
    assert "Move only this block" in (PdfReader(output).pages[0].extract_text() or "")
    renderer = PdfiumRenderer(output)
    try:
        assert Image.open(__import__("io").BytesIO(renderer.render_page(1))).size == (612, 792)
    finally:
        renderer.close()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
    window.close()
    qapp.processEvents()


def test_selected_supported_image_delete_runs_through_native_action(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    from technopdf.pdf.creation import add_image_to_page, create_text_pdf, inspect_page_content

    source = tmp_path / "canvas-delete-source.pdf"
    create_text_pdf(source, "Keep visible text", approved_write_roots=(tmp_path,))
    image = tmp_path / "canvas-delete-image.png"
    Image.new("RGB", (8, 6), "orange").save(image)
    path = tmp_path / "canvas-delete-image.pdf"
    add_image_to_page(
        source,
        path,
        1,
        image.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    monkeypatch.setattr(QMessageBox, "question", lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes)
    window = MainWindow()
    window.show()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)
    QTest.mouseClick(
        pane.page_label,
        Qt.MouseButton.LeftButton,
        pos=_canvas_point_for_pdf(pane, 80, 80, 612, 792),
    )
    qapp.processEvents()
    assert window._selected_image is not None
    state = window._active_state
    assert state is not None and state.document.session is not None
    window.delete_selected_image()
    _wait_until(qapp, lambda: state.document.session is not None and state.document.session.revision == 1)
    assert state.document.session.revision == 1
    assert not [
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    ]
    assert "Keep visible text" in (PdfReader(state.document.session.current_path).pages[0].extract_text() or "")
    window.close()
    qapp.processEvents()


def test_selected_image_rotation_dialog_routes_through_session_executor(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    from technopdf.pdf.creation import add_image_to_page, create_text_pdf, inspect_page_content

    source = tmp_path / "canvas-rotate-source.pdf"
    create_text_pdf(source, "Keep visible text", approved_write_roots=(tmp_path,))
    image = tmp_path / "canvas-rotate-image.png"
    Image.new("RGB", (8, 6), "orange").save(image)
    path = tmp_path / "canvas-rotate-image.pdf"
    add_image_to_page(
        source,
        path,
        1,
        image.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    prompts: list[float] = []

    def prompt(_parent: object, _title: str, _label: str, value: float, *_args: object) -> tuple[float, bool]:
        prompts.append(value)
        return value, len(prompts) > 1

    monkeypatch.setattr(QInputDialog, "getDouble", prompt)
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 80 / 792)
    state = window._active_state
    assert state is not None and state.document.session is not None

    window.rotate_selected_image_dialog()
    assert state.document.session.revision == 0  # Cancel leaves the current revision untouched.
    window.rotate_selected_image_dialog()
    _wait_until(qapp, lambda: state.document.session is not None and state.document.session.revision == 1)
    rotated = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    assert rotated.bounds == pytest.approx((50, 40, 110, 120))
    assert prompts == [90, 90]
    assert "Keep visible text" in (PdfReader(state.document.session.current_path).pages[0].extract_text() or "")
    window.close()
    qapp.processEvents()


def test_selected_image_replacement_dialog_routes_through_session_executor(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    from technopdf.pdf.creation import add_image_to_page, create_text_pdf, inspect_page_content

    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, message: errors.append(message))
    source = tmp_path / "canvas-replace-source.pdf"
    create_text_pdf(source, "Keep visible text", approved_write_roots=(tmp_path,))
    original_image = tmp_path / "canvas-replace-original.png"
    replacement_image = tmp_path / "canvas-replace-blue.png"
    Image.new("RGB", (8, 6), "orange").save(original_image)
    Image.new("RGB", (5, 7), "blue").save(replacement_image)
    path = tmp_path / "canvas-replace-image.pdf"
    add_image_to_page(
        source,
        path,
        1,
        original_image.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args, **_kwargs: (str(replacement_image), ""))
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 80 / 792)
    state = window._active_state
    assert state is not None and state.document.session is not None
    old_object = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    window.replace_selected_image_dialog()
    _wait_until(qapp, lambda: state.document.session is not None and state.document.session.revision == 1)
    new_object = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    assert new_object.bounds == pytest.approx(old_object.bounds)
    assert new_object.resource_name != old_object.resource_name
    assert not errors
    assert "Keep visible text" in (PdfReader(state.document.session.current_path).pages[0].extract_text() or "")
    window.close()
    qapp.processEvents()


def test_selected_image_drag_commits_move_and_resize_through_canvas_gestures(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image

    from technopdf.pdf.creation import add_image_to_page, create_text_pdf, inspect_page_content

    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, message: errors.append(message))

    source = tmp_path / "canvas-gesture-source.pdf"
    create_text_pdf(source, "Gesture source", approved_write_roots=(tmp_path,))
    image = tmp_path / "canvas-gesture-image.png"
    Image.new("RGB", (8, 6), "orange").save(image)
    path = tmp_path / "canvas-gesture-image.pdf"
    add_image_to_page(
        source,
        path,
        1,
        image.read_bytes(),
        40,
        50,
        80,
        60,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 80 / 792)
    assert window._selected_image is not None, window.statusBar().currentMessage()
    assert window._selected_image[:2] == (id(pane.state), pane.state.page)
    page_info = pane.state.document.renderer.page_info(pane.state.page)
    assert (page_info.width_points, page_info.height_points) == pytest.approx((612, 792))
    pane._canvas_gesture_started(80 / 612, 1 - 80 / 792)
    assert window._image_gesture is not None, (
        window._selected_image,
        pane.state.page,
        window.statusBar().currentMessage(),
    )
    pane._canvas_gesture_moved(100 / 612, 1 - 90 / 792)
    pane._canvas_gesture_finished(100 / 612, 1 - 90 / 792)
    state = window._active_state
    assert state is not None and state.document.session is not None
    _wait_until(qapp, lambda: errors or (state.document.session is not None and state.document.session.revision == 1))
    assert not errors
    _wait_until(qapp, lambda: id(state) not in window._busy_documents)
    moved = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    assert moved.bounds == pytest.approx((60, 60, 140, 120))

    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_added_image_action.setChecked(True)
    window._handle_canvas_click(pane, 100 / 612, 1 - 90 / 792)
    assert window._selected_image is not None
    pane._canvas_gesture_started(140 / 612, 1 - 60 / 792)
    assert window._image_gesture is not None and window._image_gesture[6] == "resize"
    pane._canvas_gesture_moved(180 / 612, 1 - 40 / 792)
    pane._canvas_gesture_finished(180 / 612, 1 - 40 / 792)
    _wait_until(
        qapp,
        lambda: errors or (state.document.session is not None and state.document.session.revision == 2),
    )
    assert not errors
    resized = next(
        item for item in inspect_page_content(state.document.session.current_path, 1).objects if item.kind == "image"
    )
    assert resized.bounds == pytest.approx((60, 40, 180, 120))
    window.close()
    qapp.processEvents()


def test_supported_source_courier_text_selection_and_replace_ui_flow(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib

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
    path = tmp_path / "ui-source-courier.pdf"
    with path.open("wb") as output:
        writer.write(output)
    before_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_args, **_kwargs: ("VWXYZ", True))
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_source_text_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 700 / 792)
    assert window._selected_text is not None
    state = window._active_state
    assert state is not None and state.document.session is not None
    monkeypatch.setattr(window, "_run_operation", lambda _label, operation, **_kwargs: operation())
    window.replace_selected_source_text()
    assert state.document.session.revision == 1
    assert "VWXYZ" in (PdfReader(state.document.session.current_path).pages[0].extract_text() or "")
    assert "ABCDE" not in (PdfReader(state.document.session.current_path).pages[0].extract_text() or "")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before_hash
    window.close()
    qapp.processEvents()


def test_supported_width_metric_source_text_is_selectable_and_replaceable_in_ui(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    stream.set_data(b"BT /F1 14 Tf 72 700 Td (AB) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    path = tmp_path / "ui-measured-source.pdf"
    with path.open("wb") as output:
        writer.write(output)
    monkeypatch.setattr(QInputDialog, "getText", lambda *_args, **_kwargs: ("BA", True))
    window = MainWindow()
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None and not pane.page_label.pixmap().isNull())
    window.select_source_text_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 700 / 792)
    assert window._selected_text is not None
    state = window._active_state
    assert state is not None and state.document.session is not None
    window.replace_selected_source_text()
    _wait_until(qapp, lambda: state.document.session is not None and state.document.session.revision == 1)
    assert "BA" in (PdfReader(state.document.session.current_path).pages[0].extract_text() or "")
    window.close()
    qapp.processEvents()


def test_encrypted_open_retries_incorrect_password(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "encrypted.pdf"
    _write_pdf(path, "secret")
    responses = iter((("wrong", True), ("secret", True)))
    prompts: list[str] = []

    def prompt(_parent: object, title: str, *_args: object) -> tuple[str, bool]:
        prompts.append(title)
        return next(responses)

    monkeypatch.setattr(QInputDialog, "getText", prompt)
    window = MainWindow()
    window.open_path(path)

    _wait_until(qapp, lambda: window._active_state is not None)

    assert prompts == ["Password required", "Incorrect password"]
    assert window._active_state is not None
    assert window._active_state.document.info.page_count == 3
    window.close()
    qapp.processEvents()


def test_encrypted_open_can_be_cancelled(qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "encrypted.pdf"
    _write_pdf(path, "secret")
    prompts: list[str] = []

    def cancel(_parent: object, title: str, *_args: object) -> tuple[str, bool]:
        prompts.append(title)
        return "", False

    monkeypatch.setattr(QInputDialog, "getText", cancel)
    window = MainWindow()
    window.open_path(path)

    _wait_until(qapp, lambda: not window._opening)

    assert prompts == ["Password required"]
    assert window.tabs.count() == 0
    assert "cancelled" in window.statusBar().currentMessage().lower()
    window.close()
    qapp.processEvents()


def test_real_rotate_action_updates_working_copy_without_source_mutation(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hashlib import sha256

    from pypdf import PdfReader

    from technopdf.pdf.operations import ManagedPdfSession
    from technopdf.pdf.render import PdfiumRenderer
    from technopdf.ui.window import _RendererDocument

    path = tmp_path / "marker.pdf"
    _write_pdf(path)
    original_hash = sha256(path.read_bytes()).digest()
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_args, **_kwargs: (90, True))
    work_root = tmp_path / "working"
    work_root.mkdir()

    def factory(source: Path, password: str | None) -> _RendererDocument:
        del password
        session = ManagedPdfSession(
            source,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(work_root,),
            working_directory=work_root,
        )
        return _RendererDocument(
            renderer=PdfiumRenderer(session.current_path),
            original_path=source,
            session=session,
            approved_read_roots=(tmp_path, work_root),
            approved_write_roots=(work_root,),
        )

    window = MainWindow(factory)
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    state = window._active_state
    assert state is not None and state.document.session is not None
    pane = window._active_pane()
    assert pane is not None
    pane.thumbnails.item(0).setSelected(True)

    window.rotate_selected_pages()
    _wait_until(qapp, lambda: state.is_dirty)

    assert path.read_bytes() and sha256(path.read_bytes()).digest() == original_hash
    assert PdfReader(state.document.operation_path).pages[0].get("/Rotate") == 90
    assert window.tabs.tabText(window.tabs.indexOf(pane)).endswith("*")
    state.is_dirty = False
    window.close()
    qapp.processEvents()


def test_dirty_tab_close_cancel_keeps_document_open(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    document = _add_document(window, tmp_path / "dirty.pdf")
    state = window._active_state
    assert state is not None
    state.is_dirty = True
    monkeypatch.setattr(QMessageBox, "exec", lambda _self: 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda _self: None)

    window.close_tab(0)

    assert window.tabs.count() == 1
    assert not document.closed
    state.is_dirty = False
    window.close()
    qapp.processEvents()


def test_save_as_action_saves_rotated_copy_and_marks_clean(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hashlib import sha256

    from pypdf import PdfReader

    from technopdf.pdf.operations import ManagedPdfSession
    from technopdf.pdf.render import PdfiumRenderer
    from technopdf.ui.window import _RendererDocument

    source = tmp_path / "source.pdf"
    output = tmp_path / "rotated-copy.pdf"
    _write_pdf(source)
    original_hash = sha256(source.read_bytes()).digest()
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_args, **_kwargs: (90, True))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, **_kwargs: (str(output), "PDF"))
    work_root = tmp_path / "working"
    work_root.mkdir()

    def factory(path: Path, password: str | None) -> _RendererDocument:
        del password
        session = ManagedPdfSession(
            path,
            approved_read_roots=(tmp_path,),
            approved_write_roots=(work_root,),
            working_directory=work_root,
        )
        return _RendererDocument(
            renderer=PdfiumRenderer(session.current_path),
            original_path=path,
            session=session,
            approved_read_roots=(tmp_path, work_root),
            approved_write_roots=(work_root,),
        )

    window = MainWindow(factory)
    window.open_path(source)
    _wait_until(qapp, lambda: window._active_state is not None)
    state = window._active_state
    pane = window._active_pane()
    assert state is not None and pane is not None
    pane.thumbnails.item(0).setSelected(True)
    window.rotate_selected_pages()
    _wait_until(qapp, lambda: state.is_dirty)

    window.save_as_action.trigger()
    _wait_until(qapp, lambda: output.exists() and not state.is_dirty)

    assert sha256(source.read_bytes()).digest() == original_hash
    reader = PdfReader(output)
    assert len(reader.pages) == 3
    assert reader.pages[0].get("/Rotate") == 90
    window.close()
    qapp.processEvents()


def test_merge_action_opens_executor_result(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypdf import PdfReader

    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"
    output = tmp_path / "merged-ui.pdf"
    _write_pdf(first)
    _write_pdf(second)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_args, **_kwargs: ([str(first), str(second)], "PDF"))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, **_kwargs: (str(output), "PDF"))

    window = MainWindow()
    window.merge_documents()
    _wait_until(qapp, lambda: output.exists() and not window._operation_jobs)
    _wait_until(qapp, lambda: not window._opening)

    assert len(PdfReader(output).pages) == 6
    assert window.tabs.count() == 1
    assert window._active_state is not None
    assert window._active_state.document.info.page_count == 6
    assert window.statusBar().currentMessage().endswith("merged-ui.pdf")
    window.close()
    qapp.processEvents()


def test_dirty_tab_close_discard_closes_document(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    document = _add_document(window, tmp_path / "discard.pdf")
    state = window._active_state
    assert state is not None
    state.is_dirty = True
    monkeypatch.setattr(QMessageBox, "exec", lambda _self: 0)
    monkeypatch.setattr(
        QMessageBox,
        "clickedButton",
        lambda self: next(button for button in self.buttons() if button.text() == "Discard"),
    )

    window.close_tab(0)

    assert window.tabs.count() == 0
    assert document.closed
    window.close()
    qapp.processEvents()
