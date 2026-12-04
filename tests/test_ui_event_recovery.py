"""Queued desktop edits keep the document page and revision chosen by the user."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog

from technopdf.errors import ToolExecutionError
from technopdf.ui.window import MainWindow


@pytest.fixture
def event_window(tmp_path: Path) -> tuple[MainWindow, Path]:
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "source.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)
    writer.write(source)
    window = MainWindow()
    window.open_path(source)
    deadline = time.monotonic() + 5
    while window._active_state is None:
        app.processEvents()
        assert time.monotonic() < deadline
        time.sleep(0.01)
    yield window, source
    window.close()
    app.processEvents()


@pytest.mark.parametrize("kind", ["text", "image"])
def test_queued_insertion_stays_on_original_page_after_navigation(
    event_window: tuple[MainWindow, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    window, source = event_window
    original = source.read_bytes()
    pending: list[Callable[[], object]] = []
    monkeypatch.setattr(window, "_run_operation", lambda _label, operation, **_kwargs: pending.append(operation))
    values = iter([72.0, 72.0, 12.0 if kind == "text" else 80.0])
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *_args: (next(values), True))
    if kind == "text":
        monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *_args: ("Queued text", True))
        window.add_text_to_page_dialog()
    else:
        image = tmp_path / "insert.png"
        Image.new("RGB", (16, 12), "orange").save(image)
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args: (str(image), ""))
        window.add_image_to_page_dialog()
    assert len(pending) == 1
    window.set_page(2)
    pending[0]()
    state = window._active_state
    assert state is not None and state.document.session is not None
    reader = PdfReader(state.document.session.current_path)
    if kind == "text":
        assert "Queued text" in reader.pages[0].extract_text()
        assert "Queued text" not in reader.pages[1].extract_text()
    else:
        assert len(reader.pages[0].images) == 1
        assert len(reader.pages[1].images) == 0
    assert source.read_bytes() == original


def test_queued_edit_keeps_expected_revision_and_refuses_replay(
    event_window: tuple[MainWindow, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    window, source = event_window
    original = source.read_bytes()
    pending: list[Callable[[], object]] = []
    monkeypatch.setattr(window, "_run_operation", lambda _label, operation, **_kwargs: pending.append(operation))
    values = iter([72.0, 72.0, 12.0])
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *_args: (next(values), True))
    monkeypatch.setattr(QInputDialog, "getMultiLineText", lambda *_args: ("One commit", True))
    window.add_text_to_page_dialog()
    assert len(pending) == 1
    pending[0]()
    state = window._active_state
    assert state is not None and state.document.session is not None
    revision = state.document.session.revision
    with pytest.raises(ToolExecutionError):
        pending[0]()
    assert state.document.session.revision == revision
    assert source.read_bytes() == original
