"""Offscreen Qt smoke tests for viewer state and stale render handling."""

from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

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


def _write_pdf(path: Path, password: str | None = None) -> None:
    writer = PdfWriter()
    for width, height in ((300, 500), (600, 400), (400, 700)):
        writer.add_blank_page(width=width, height=height)
    if password:
        writer.encrypt(password)
    with path.open("wb") as stream:
        writer.write(stream)


def test_tabs_navigation_zoom_and_close(qapp: QApplication, tmp_path: Path) -> None:
    window = MainWindow(lambda path, _password: _FakeDocument(path))
    first = _add_document(window, tmp_path / "one.pdf")
    second = _add_document(window, tmp_path / "two.pdf")
    qapp.processEvents()

    assert window.tabs.count() == 2
    assert window._active_pane() is not None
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
    window.open_path(path)
    _wait_until(qapp, lambda: window._active_state is not None)
    pane = window._active_pane()
    assert pane is not None
    _wait_until(qapp, lambda: pane.page_label.pixmap() is not None)
    window.select_added_image_action.setChecked(True)
    window._handle_canvas_click(pane, 80 / 612, 1 - 80 / 792)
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
