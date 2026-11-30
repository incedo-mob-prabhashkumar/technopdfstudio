"""Offscreen Qt smoke tests for viewer state and stale render handling."""

from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from pypdf import PdfWriter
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
