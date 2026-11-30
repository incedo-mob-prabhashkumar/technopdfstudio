"""Native multi-document PDF viewer window.

The UI depends on a small injected document factory. It does not hold PDFium
objects in Qt widgets; render work runs on a single background thread and
results are returned as encoded PNG bytes through Qt signals.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, cast

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QAction, QCloseEvent, QDragEnterEvent, QDropEvent, QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from technopdf.pdf.interfaces import PageRenderer
from technopdf.pdf.models import PdfDocumentInfo


class DocumentView(Protocol):
    """Read-only viewer document with an explicit lifetime."""

    @property
    def info(self) -> PdfDocumentInfo: ...

    @property
    def renderer(self) -> PageRenderer: ...

    def close(self) -> None: ...


class _ManagedRenderer(PageRenderer, Protocol):
    @property
    def info(self) -> PdfDocumentInfo: ...

    def close(self) -> None: ...


@dataclass
class _RendererDocument:
    """Adapt a renderer with document metadata to the viewer session boundary."""

    renderer: _ManagedRenderer

    @property
    def info(self) -> PdfDocumentInfo:
        return self.renderer.info

    def close(self) -> None:
        self.renderer.close()


class _Signals(QObject):
    rendered = Signal(int, int, int, bytes, str)
    opened = Signal(str, int, object, str)


class _OpenJob(QRunnable):
    def __init__(
        self, factory: Callable[[Path, str | None], DocumentView], path: Path, password: str | None, generation: int
    ) -> None:
        super().__init__()
        self.factory = factory
        self.path = path
        self.password = password
        self.generation = generation
        self.signals = _Signals()

    @Slot()
    def run(self) -> None:
        encrypted = False
        try:
            from pypdf import PdfReader

            encrypted = PdfReader(self.path, strict=False).is_encrypted
        except Exception:
            pass
        try:
            document = self.factory(self.path, self.password)
            self.signals.opened.emit(str(self.path), self.generation, document, "")
        except Exception:
            if encrypted:
                error = "password-required" if self.password is None else "incorrect-password"
            else:
                error = "invalid-pdf"
            self.signals.opened.emit(str(self.path), self.generation, None, error)


class _RenderJob(QRunnable):
    def __init__(self, renderer: PageRenderer, page: int, scale: float, request: int, thumbnail: bool) -> None:
        super().__init__()
        self.renderer = renderer
        self.page = page
        self.scale = scale
        self.request = request
        self.thumbnail = thumbnail
        self.signals = _Signals()

    @Slot()
    def run(self) -> None:
        try:
            data = self.renderer.render_page(self.page, self.scale)
            self.signals.rendered.emit(self.request, self.page, int(self.thumbnail), data, "")
        except Exception as exc:  # backend failures must not escape a worker thread
            self.signals.rendered.emit(self.request, self.page, int(self.thumbnail), b"", str(exc))


@dataclass
class _OpenDocument:
    document: DocumentView
    page: int = 1
    zoom: float = 1.0
    cache: OrderedDict[tuple[int, int], QPixmap] = field(default_factory=OrderedDict)
    generation: int = 0
    thumb_cache: OrderedDict[int, QPixmap] = field(default_factory=OrderedDict)


class _DocumentPane(QWidget):
    """Per-tab view; only the current page and nearby thumbnails are requested."""

    def __init__(self, owner: MainWindow, state: _OpenDocument) -> None:
        super().__init__()
        self.owner = owner
        self.state = state
        self.thumbnails = QListWidget()
        self.thumbnails.setMaximumWidth(190)
        self.thumbnails.setIconSize(QSize(120, 160))
        self.thumbnails.currentRowChanged.connect(self._thumbnail_selected)
        self.page_label = QLabel("Rendering…")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_label.setMinimumSize(240, 320)
        self.page_label.setStyleSheet("background: #333; color: #eee;")
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidget(self.page_label)
        splitter = QSplitter()
        splitter.addWidget(self.thumbnails)
        splitter.addWidget(self.scroll_area)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)
        for page in range(state.document.info.page_count):
            item = QListWidgetItem(f"Page {page + 1}")
            self.thumbnails.addItem(item)
        self._update_indicator()

    def _thumbnail_selected(self, row: int) -> None:
        if row >= 0:
            self.owner.set_page(row + 1)

    def _update_indicator(self) -> None:
        self.owner.page_label.setText(f"Page {self.state.page} / {self.state.document.info.page_count}")
        self.owner.page_spin.setValue(self.state.page)
        self.owner.page_spin.setMaximum(max(1, self.state.document.info.page_count))

    def show_page(self, page: int) -> None:
        self.state.page = page
        self._update_indicator()
        self.thumbnails.blockSignals(True)
        self.thumbnails.setCurrentRow(page - 1)
        self.thumbnails.blockSignals(False)
        key = (page, round(self.state.zoom * 100))
        pixmap = self.state.cache.get(key)
        if pixmap is not None:
            self.page_label.setPixmap(pixmap)
        else:
            self.page_label.setText("Rendering…")
            self.owner._schedule_render(self.state, page, self.state.zoom, False)
        self._request_thumbnails(page)

    def _request_thumbnails(self, page: int) -> None:
        count = self.state.document.info.page_count
        for number in range(max(1, page - 2), min(count, page + 2) + 1):
            if number not in self.state.thumb_cache:
                self.owner._schedule_render(self.state, number, 0.22, True)


class MainWindow(QMainWindow):
    """Native PDF viewer. ``open_document`` is an injected backend factory."""

    def __init__(self, open_document: Callable[[Path, str | None], DocumentView] | None = None) -> None:
        super().__init__()
        self.setWindowTitle("TechnoPDF Studio")
        self.resize(1280, 820)
        self.setAcceptDrops(True)
        if open_document is None:
            from technopdf.pdf.render import PdfiumRenderer

            self._open_factory: Callable[[Path, str | None], DocumentView] = lambda path, password: _RendererDocument(
                cast(_ManagedRenderer, PdfiumRenderer(path, password=password))
            )
        else:
            self._open_factory = open_document
        self._documents: dict[int, _OpenDocument] = {}
        self._panes: dict[int, _DocumentPane] = {}
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # PDFium native operations are serialized
        self._request_id = 0
        self._active_request = 0
        self._active_state: _OpenDocument | None = None
        self._pending: dict[int, tuple[_OpenDocument, int, bool]] = {}
        self._opening: set[Path] = set()
        self._opening_tabs: dict[Path, QWidget] = {}
        self._opening_generations: dict[Path, int] = {}
        self._open_jobs: dict[Path, _OpenJob] = {}
        self._jobs: dict[int, _RenderJob] = {}
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.currentChanged.connect(self._activate_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.setCentralWidget(self.tabs)
        self._make_toolbar()
        self._make_menus()
        self.statusBar().showMessage("Ready — documents stay on this device")
        self._apply_theme(False)

    def _make_toolbar(self) -> None:
        toolbar = QToolBar("Viewer")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        open_action = QAction("Open", self)
        open_action.triggered.connect(self.open_dialog)
        toolbar.addAction(open_action)
        toolbar.addSeparator()
        prev = QAction("Previous", self)
        prev.triggered.connect(lambda: self.set_page(self._page() - 1))
        toolbar.addAction(prev)
        next_action = QAction("Next", self)
        next_action.triggered.connect(lambda: self.set_page(self._page() + 1))
        toolbar.addAction(next_action)
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setMaximum(1)
        self.page_spin.valueChanged.connect(self.set_page)
        toolbar.addWidget(self.page_spin)
        self.page_label = QLabel("Page 0 / 0")
        toolbar.addWidget(self.page_label)
        toolbar.addSeparator()
        minus = QAction("−", self)
        minus.triggered.connect(lambda: self.zoom_by(1 / 1.2))
        toolbar.addAction(minus)
        plus = QAction("+", self)
        plus.triggered.connect(lambda: self.zoom_by(1.2))
        toolbar.addAction(plus)
        fit_page = QAction("Fit Page", self)
        fit_page.triggered.connect(lambda: self.fit_page(width_only=False))
        toolbar.addAction(fit_page)
        fit_width = QAction("Fit Width", self)
        fit_width.triggered.connect(lambda: self.fit_page(width_only=True))
        toolbar.addAction(fit_width)

    def _make_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        open_action = QAction("&Open…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_dialog)
        file_menu.addAction(open_action)
        close_action = QAction("Close Tab", self)
        close_action.setShortcut("Ctrl+W")
        close_action.triggered.connect(lambda: self.close_tab(self.tabs.currentIndex()))
        file_menu.addAction(close_action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        view_menu = self.menuBar().addMenu("&View")
        self.dark_action = QAction("Dark Theme", self, checkable=True)
        self.dark_action.toggled.connect(self._apply_theme)
        view_menu.addAction(self.dark_action)

    def open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open PDF", "", "PDF documents (*.pdf)")
        if path:
            self.open_path(Path(path))

    def open_path(self, path: Path) -> None:
        resolved = path.resolve()
        for index in range(self.tabs.count()):
            state = self._documents.get(id(self.tabs.widget(index)))
            if state and state.document.info.source_path and state.document.info.source_path.resolve() == resolved:
                self.tabs.setCurrentIndex(index)
                return
        if resolved in self._opening:
            return
        self._opening.add(resolved)
        generation = self._opening_generations.get(resolved, 0) + 1
        self._opening_generations[resolved] = generation
        placeholder = QWidget()
        self._opening_tabs[resolved] = placeholder
        self.tabs.addTab(placeholder, f"Opening {resolved.name}…")
        self.tabs.setCurrentWidget(placeholder)
        self._schedule_open(resolved, password=None, generation=generation)

    def _schedule_open(self, path: Path, password: str | None, generation: int) -> None:
        job = _OpenJob(self._open_factory, path, password, generation)
        job.signals.opened.connect(self._open_finished)
        self._open_jobs[path] = job
        self._pool.start(job)

    @Slot(str, int, object, str)
    def _open_finished(self, path_text: str, generation: int, document: object, error: str) -> None:
        path = Path(path_text)
        if self._opening_generations.get(path) != generation:
            if document is not None and hasattr(document, "close"):
                document.close()
            return
        self._open_jobs.pop(path, None)
        if error in {"password-required", "incorrect-password"}:
            title = "Password required" if error == "password-required" else "Incorrect password"
            prompt = (
                "Enter the password for this PDF:"
                if error == "password-required"
                else "That password was not accepted. Try again:"
            )
            password, accepted = QInputDialog.getText(self, title, prompt, QLineEdit.EchoMode.Password)
            if accepted:
                self._schedule_open(path, password=password, generation=generation)
                return
            placeholder = self._opening_tabs.get(path)
            placeholder_index = self.tabs.indexOf(placeholder) if placeholder is not None else -1
            if placeholder_index >= 0:
                self.tabs.removeTab(placeholder_index)
                if placeholder is not None:
                    placeholder.deleteLater()
            self._opening.discard(path)
            self._opening_tabs.pop(path, None)
            self._opening_generations[path] = generation + 1
            self.statusBar().showMessage("Opening cancelled")
            return
        self._opening.discard(path)
        placeholder = self._opening_tabs.pop(path, None)
        self._opening_generations.pop(path, None)
        placeholder_index = self.tabs.indexOf(placeholder) if placeholder is not None else -1
        if placeholder_index >= 0:
            self.tabs.removeTab(placeholder_index)
            if placeholder is not None:
                placeholder.deleteLater()
        if error or document is None:
            message = (
                "PDF could not be opened. It may be invalid or unsupported."
                if error == "invalid-pdf"
                else "PDF could not be opened."
            )
            QMessageBox.critical(self, "Could not open PDF", message)
            return
        if not all(hasattr(document, name) for name in ("info", "renderer", "close")):
            QMessageBox.critical(self, "Could not open PDF", "PDF backend returned an invalid document session")
            return
        state = _OpenDocument(document=cast(DocumentView, document))
        pane = _DocumentPane(self, state)
        self._documents[id(pane)] = state
        self._panes[id(pane)] = pane
        self.tabs.addTab(pane, path.name)
        self.tabs.setCurrentWidget(pane)
        pane.show_page(1)
        self.statusBar().showMessage(f"Opened {path}")

    def _active_pane(self) -> _DocumentPane | None:
        widget = self.tabs.currentWidget()
        return self._panes.get(id(widget)) if widget else None

    def _activate_tab(self, _index: int) -> None:
        pane = self._active_pane()
        self._active_state = pane.state if pane else None
        if pane:
            pane._update_indicator()
            pane.show_page(pane.state.page)
        else:
            self.page_label.setText("Page 0 / 0")
            self.page_spin.setValue(1)
            self.page_spin.setMaximum(1)

    def _page(self) -> int:
        return self._active_state.page if self._active_state else 1

    def set_page(self, page: int) -> None:
        pane = self._active_pane()
        if pane and 1 <= page <= pane.state.document.info.page_count:
            pane.show_page(page)

    def zoom_by(self, factor: float) -> None:
        pane = self._active_pane()
        if pane:
            pane.state.zoom = min(8.0, max(0.1, pane.state.zoom * factor))
            pane.show_page(pane.state.page)

    def fit_page(self, width_only: bool) -> None:
        pane = self._active_pane()
        if pane:
            viewport = pane.scroll_area.viewport().size()
            page_info = getattr(pane.state.document.renderer, "page_info", None)
            if page_info:
                dimensions = page_info(pane.state.page)
                width, height = dimensions.width_points, dimensions.height_points
            else:
                width, height = 612.0, 792.0
            sx, sy = (viewport.width() - 28) / width, (viewport.height() - 28) / height
            pane.state.zoom = min(sx, sy) if not width_only else sx
            pane.state.zoom = min(8.0, max(0.1, pane.state.zoom))
            pane.show_page(pane.state.page)

    def _schedule_render(self, state: _OpenDocument, page: int, scale: float, thumbnail: bool) -> None:
        self._request_id += 1
        request = self._request_id
        self._pending[request] = (state, page, thumbnail)
        if not thumbnail and state is self._active_state:
            self._active_request = request
            state.generation = request
        job = _RenderJob(state.document.renderer, page, scale, request, thumbnail)
        job.signals.rendered.connect(self._render_finished)
        self._jobs[request] = job
        self._pool.start(job)

    @Slot(int, int, int, bytes, str)
    def _render_finished(self, request: int, page: int, thumbnail: int, data: bytes, error: str) -> None:
        pending = self._pending.pop(request, None)
        self._jobs.pop(request, None)
        if pending is None:
            return
        state, requested_page, is_thumbnail = pending
        if requested_page != page or bool(thumbnail) != is_thumbnail:
            return
        if thumbnail:
            pane = self._panes.get(next((key for key, value in self._documents.items() if value is state), -1))
            if pane and data and not error:
                image = QImage()
                if image.loadFromData(data):
                    pixmap = QPixmap.fromImage(image).scaled(
                        120, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                    )
                    state.thumb_cache[page] = pixmap
                    state.thumb_cache.move_to_end(page)
                    while len(state.thumb_cache) > 20:
                        state.thumb_cache.popitem(last=False)
                    pane.thumbnails.item(page - 1).setIcon(pixmap)
            return
        if (
            state.generation != request
            or request != self._active_request
            or state is not self._active_state
            or state.page != page
        ):
            return
        if error:
            pane = self._active_pane()
            if pane:
                pane.page_label.setText(f"Could not render page: {error}")
            self.statusBar().showMessage("Page rendering failed")
            return
        image = QImage()
        if not image.loadFromData(data):
            self.statusBar().showMessage("Renderer returned an invalid image")
            return
        pixmap = QPixmap.fromImage(image)
        key = (page, round(state.zoom * 100))
        state.cache[key] = pixmap
        state.cache.move_to_end(key)
        while len(state.cache) > 8:
            state.cache.popitem(last=False)
        pane = self._active_pane()
        if pane:
            pane.page_label.setPixmap(pixmap)

    def close_tab(self, index: int) -> None:
        if index < 0 or index >= self.tabs.count():
            return
        pane = self.tabs.widget(index)
        for path, placeholder in tuple(self._opening_tabs.items()):
            if placeholder is pane:
                self._opening.discard(path)
                self._opening_tabs.pop(path, None)
                self._opening_generations[path] = self._opening_generations.get(path, 0) + 1
                self._open_jobs.pop(path, None)
        state = self._documents.pop(id(pane), None)
        self._panes.pop(id(pane), None)
        if state:
            state.generation = -1  # invalidate queued results
            for request, (candidate, _page, _thumb) in list(self._pending.items()):
                if candidate is state:
                    self._pending.pop(request, None)
                    self._jobs.pop(request, None)
            state.document.close()
        self.tabs.removeTab(index)
        if pane is not None:
            pane.deleteLater()

    def _apply_theme(self, dark: bool) -> None:
        if dark:
            self.setStyleSheet(
                "QMainWindow,QWidget { background: #25282d; color: #e8eaed; } QToolBar { spacing: 6px; }"
            )
        else:
            self.setStyleSheet("")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() and all(
            url.isLocalFile() and url.toLocalFile().lower().endswith(".pdf") for url in event.mimeData().urls()
        ):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile() and url.toLocalFile().lower().endswith(".pdf"):
                self.open_path(Path(url.toLocalFile()))
        event.acceptProposedAction()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._pool.clear()
        self._opening_generations.clear()
        self._opening_tabs.clear()
        self._opening.clear()
        self._open_jobs.clear()
        for state in list(self._documents.values()):
            state.generation = -1
            state.document.close()
        self._documents.clear()
        self._panes.clear()
        self._pool.waitForDone(5000)
        event.accept()
