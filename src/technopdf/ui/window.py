"""Native multi-document PDF viewer window.

The UI depends on a small injected document factory. It does not hold PDFium
objects in Qt widgets; render work runs on a single background thread and
results are returned as encoded PNG bytes through Qt signals.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from typing import Protocol, cast
from uuid import UUID

from PySide6.QtCore import QObject, QRect, QRunnable, QSize, QStandardPaths, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from technopdf.pdf.creation import MAX_IMAGE_INPUT_BYTES
from technopdf.pdf.export import MAX_EXPORT_DPI, MIN_EXPORT_DPI, ImageFormat
from technopdf.pdf.interfaces import PageRenderer
from technopdf.pdf.models import PdfDocumentInfo
from technopdf.pdf.operations import (
    ManagedPdfSession,
    OperationResult,
    PageRange,
    create_blank_pdf,
)
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.commands import build_session_executor, execute_desktop_command, execute_desktop_file_command
from technopdf.tools.registry import ToolResult
from technopdf.ui.icons import svg_icon
from technopdf.ui.theme_tokens import DARK, LAYOUT, LIGHT


class DocumentView(Protocol):
    """Read-only viewer document with an explicit lifetime."""

    @property
    def info(self) -> PdfDocumentInfo: ...

    @property
    def renderer(self) -> PageRenderer: ...

    def close(self) -> None: ...

    @property
    def operation_path(self) -> Path: ...

    @property
    def session(self) -> ManagedPdfSession | None: ...

    @property
    def approved_read_roots(self) -> tuple[Path, ...]: ...

    def apply(self, operation: Callable[..., OperationResult], *args: object) -> OperationResult: ...

    def save_as(self, destination: Path, *, overwrite: bool = False) -> Path: ...


class _ManagedRenderer(PageRenderer, Protocol):
    @property
    def info(self) -> PdfDocumentInfo: ...

    def close(self) -> None: ...


@dataclass
class _RendererDocument:
    """Adapt a renderer with document metadata to the viewer session boundary."""

    renderer: _ManagedRenderer
    original_path: Path
    session: ManagedPdfSession | None = None
    approved_read_roots: tuple[Path, ...] = ()
    approved_write_roots: tuple[Path, ...] = ()
    signed: bool = False
    unavailable_reason: str | None = None
    password: str | None = field(default=None, repr=False)

    @property
    def info(self) -> PdfDocumentInfo:
        return replace(self.renderer.info, source_path=self.original_path, is_signed=self.signed)

    @property
    def operation_path(self) -> Path:
        return self.session.current_path if self.session is not None else self.original_path

    def apply(self, operation: Callable[..., OperationResult], *args: object) -> OperationResult:
        if self.session is None:
            raise RuntimeError(self.unavailable_reason or "This PDF is view-only and cannot be rewritten safely")
        result = self.session.apply(operation, *args)
        self.renderer.close()
        from technopdf.pdf.render import PdfiumRenderer

        self.renderer = cast(_ManagedRenderer, PdfiumRenderer(self.session.current_path))
        return result

    def save_as(self, destination: Path, *, overwrite: bool = False) -> Path:
        if self.session is None:
            raise RuntimeError(self.unavailable_reason or "This PDF cannot be saved through the safe rewrite backend")
        return self.session.save_as(destination, approved_write_roots=(destination.parent,), overwrite=overwrite)

    def close(self) -> None:
        self.renderer.close()
        if self.session is not None:
            self.session.close()
        self.password = None


class _ThumbnailList(QListWidget):
    def __init__(self, pane: _DocumentPane) -> None:
        super().__init__()
        self._pane = pane
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def dropEvent(self, event: QDropEvent) -> None:
        super().dropEvent(event)
        order = [int(self.item(index).data(Qt.ItemDataRole.UserRole)) for index in range(self.count())]
        if order != list(range(1, len(order) + 1)):
            self._pane.owner.reorder_pages(order)


class _OperationSignals(QObject):
    finished = Signal(int, object, str)


class _OperationJob(QRunnable):
    def __init__(self, identifier: int, operation: Callable[[], object]) -> None:
        super().__init__()
        self.identifier = identifier
        self.operation = operation
        self.signals = _OperationSignals()

    @Slot()
    def run(self) -> None:
        try:
            self.signals.finished.emit(self.identifier, self.operation(), "")
        except Exception as exc:
            self.signals.finished.emit(self.identifier, None, str(exc))


def parse_page_numbers(value: str) -> tuple[int, ...]:
    """Parse a comma-separated one-based page order for the reorder dialog."""
    parts = [part.strip() for part in value.split(",")]
    if not parts or any(not part for part in parts):
        raise ValueError("Enter page numbers separated by commas")
    try:
        pages = tuple(int(part) for part in parts)
    except ValueError as exc:
        raise ValueError("Page order must contain only whole page numbers") from exc
    if any(page < 1 for page in pages):
        raise ValueError("Page numbers are one-based and must be positive")
    return pages


def parse_page_ranges(value: str) -> tuple[PageRange, ...]:
    """Parse comma-separated inclusive ranges such as ``1-3,5``."""
    ranges: list[PageRange] = []
    for part in value.split(","):
        token = part.strip()
        if not token:
            raise ValueError("Page ranges cannot contain empty entries")
        try:
            if "-" in token:
                first_text, last_text = token.split("-", maxsplit=1)
                page_range = PageRange(int(first_text.strip()), int(last_text.strip()))
            else:
                page = int(token)
                page_range = PageRange(page, page)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid page range: {token}") from exc
        ranges.append(page_range)
    return tuple(ranges)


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
    is_dirty: bool = False
    cache: OrderedDict[tuple[int, int], QPixmap] = field(default_factory=OrderedDict)
    generation: int = 0
    thumb_cache: OrderedDict[int, QPixmap] = field(default_factory=OrderedDict)
    layout_mode: int = 0
    cover_page: bool = False


class _PageCanvas(QLabel):
    """Rendered page surface with normalized clicks and a selection outline."""

    clicked = Signal(float, float)
    gesture_started = Signal(float, float)
    gesture_moved = Signal(float, float)
    gesture_finished = Signal(float, float)
    gesture_cancelled = Signal()

    def __init__(self) -> None:
        super().__init__("Rendering…")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(240, 320)
        self.setStyleSheet("background: #333; color: #eee;")
        self._selection: tuple[float, float, float, float] | None = None

    def set_selection(self, rect: tuple[float, float, float, float] | None) -> None:
        self._selection = rect
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pixmap = self.pixmap()
        if event.button() == Qt.MouseButton.LeftButton and pixmap is not None and not pixmap.isNull():
            size = pixmap.deviceIndependentSize()
            x0 = max(0.0, (self.width() - size.width()) / 2)
            y0 = max(0.0, (self.height() - size.height()) / 2)
            x = event.position().x() - x0
            y = event.position().y() - y0
            if 0 <= x < size.width() and 0 <= y < size.height():
                self.setFocus(Qt.FocusReason.MouseFocusReason)
                self.clicked.emit(x / size.width(), y / size.height())
                self.gesture_started.emit(x / size.width(), y / size.height())
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        point = self._normalized_point(event.position().x(), event.position().y())
        if point is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.gesture_moved.emit(*point)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        point = self._normalized_point(event.position().x(), event.position().y())
        if event.button() == Qt.MouseButton.LeftButton:
            if point is not None:
                self.gesture_finished.emit(*point)
            else:
                self.gesture_cancelled.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.gesture_cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def _normalized_point(self, x: float, y: float) -> tuple[float, float] | None:
        pixmap = self.pixmap()
        if pixmap is None or pixmap.isNull():
            return None
        size = pixmap.deviceIndependentSize()
        x0 = max(0.0, (self.width() - size.width()) / 2)
        y0 = max(0.0, (self.height() - size.height()) / 2)
        local_x, local_y = x - x0, y - y0
        if not (0 <= local_x < size.width() and 0 <= local_y < size.height()):
            return None
        return local_x / size.width(), local_y / size.height()

    def paintEvent(self, event: object) -> None:
        super().paintEvent(event)  # type: ignore[arg-type]
        pixmap = self.pixmap()
        if self._selection is None or pixmap is None or pixmap.isNull():
            return
        size = pixmap.deviceIndependentSize()
        x0 = max(0.0, (self.width() - size.width()) / 2)
        y0 = max(0.0, (self.height() - size.height()) / 2)
        left, top, right, bottom = self._selection
        painter = QPainter(self)
        painter.setPen(QPen(Qt.GlobalColor.yellow, 2))
        painter.drawRect(
            round(x0 + left * size.width()),
            round(y0 + top * size.height()),
            round((right - left) * size.width()),
            round((bottom - top) * size.height()),
        )
        painter.fillRect(
            round(x0 + right * size.width() - 4),
            round(y0 + bottom * size.height() - 4),
            8,
            8,
            Qt.GlobalColor.yellow,
        )
        painter.end()


class _DocumentPane(QWidget):
    """Per-tab view; only the current page and nearby thumbnails are requested."""

    def __init__(self, owner: MainWindow, state: _OpenDocument) -> None:
        super().__init__()
        self.owner = owner
        self.state = state
        self.thumbnails = _ThumbnailList(self)
        self.thumbnails.setMaximumWidth(190)
        self.thumbnails.setIconSize(QSize(120, 160))
        self.thumbnails.setVisible(False)
        self.thumbnails.currentRowChanged.connect(self._thumbnail_selected)
        self.page_label = _PageCanvas()
        self.single_canvas = self.page_label
        self.page_label.clicked.connect(self._canvas_clicked)
        self.page_label.gesture_started.connect(self._canvas_gesture_started)
        self.page_label.gesture_moved.connect(self._canvas_gesture_moved)
        self.page_label.gesture_finished.connect(self._canvas_gesture_finished)
        self.page_label.gesture_cancelled.connect(self._canvas_gesture_cancelled)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setWidget(self.page_label)
        self.multi_surface = QWidget()
        self.page_rects: dict[int, QRect] = {}
        self.visible_canvases: dict[int, _PageCanvas] = {}
        self.page_requests: dict[int, int] = {}
        self._layout_key: tuple[int, bool, float, int, int] | None = None
        self._placing_pages = False
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._scroll_changed)
        splitter = QSplitter()
        splitter.addWidget(self.thumbnails)
        splitter.addWidget(self.scroll_area)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)
        for page in range(state.document.info.page_count):
            item = QListWidgetItem(f"Page {page + 1}")
            item.setData(Qt.ItemDataRole.UserRole, page + 1)
            self.thumbnails.addItem(item)
        self._update_indicator()

    def rebuild_thumbnails(self) -> None:
        self.thumbnails.clear()
        for page in range(self.state.document.info.page_count):
            item = QListWidgetItem(f"Page {page + 1}")
            item.setData(Qt.ItemDataRole.UserRole, page + 1)
            self.thumbnails.addItem(item)

    def _thumbnail_selected(self, row: int) -> None:
        if row >= 0:
            self.owner.set_page(row + 1)

    def _canvas_clicked(self, x: float, y: float) -> None:
        self.owner._handle_canvas_click(self, x, y)

    def _canvas_gesture_started(self, x: float, y: float) -> None:
        self.owner._handle_canvas_gesture_started(self, x, y)

    def _canvas_gesture_moved(self, x: float, y: float) -> None:
        self.owner._handle_canvas_gesture_moved(self, x, y)

    def _canvas_gesture_finished(self, x: float, y: float) -> None:
        self.owner._handle_canvas_gesture_finished(self, x, y)

    def _canvas_gesture_cancelled(self) -> None:
        self.owner._handle_canvas_gesture_cancelled(self)

    def _update_indicator(self) -> None:
        self.owner.page_label.setText(f"Page {self.state.page} / {self.state.document.info.page_count}")
        blocked = self.owner.page_spin.blockSignals(True)
        self.owner.page_spin.setMaximum(max(1, self.state.document.info.page_count))
        self.owner.page_spin.setValue(self.state.page)
        self.owner.page_spin.blockSignals(blocked)

    def show_page(self, page: int) -> None:
        if self.state.layout_mode:
            self.state.page = page
            self._update_indicator()
            self._show_multi_page(page)
            return
        if self.state.page != page:
            self.page_label.set_selection(None)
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

    def set_layout_mode(self, mode: int) -> None:
        page = self.state.page
        self._placing_pages = True
        self.owner._clear_selected_added_image()
        self.state.layout_mode = mode
        self.state.generation = -1
        self.page_requests.clear()
        self._layout_key = None
        old = self.scroll_area.takeWidget()
        if old is not None:
            old.hide()
            old.setParent(self)
        if mode:
            self.scroll_area.setWidgetResizable(False)
            self.scroll_area.setWidget(self.multi_surface)
        else:
            self.page_label = self.single_canvas
            self.scroll_area.setWidgetResizable(True)
            self.scroll_area.setWidget(self.page_label)
        self._placing_pages = False
        self.show_page(page)

    def _show_multi_page(self, page: int) -> None:
        self._placing_pages = True
        count = self.state.document.info.page_count
        session = getattr(self.state.document, "session", None)
        revision = session.revision if session is not None else 0
        key = (self.state.layout_mode, self.state.cover_page, self.state.zoom, count, revision)
        if self._layout_key != key or self.state.layout_mode == 2:
            self.page_requests.clear()
            self.page_label = self.single_canvas
            for canvas in self.visible_canvases.values():
                canvas.deleteLater()
            self.visible_canvases.clear()
            self.page_rects.clear()
            two_up = self.state.layout_mode in (2, 3)
            rows: list[list[int]] = []
            numbers = list(range(1, count + 1))
            if two_up:
                if self.state.cover_page and numbers:
                    rows.append([numbers.pop(0)])
                rows.extend(numbers[i : i + 2] for i in range(0, len(numbers), 2))
            else:
                rows = [[number] for number in numbers]
            if self.state.layout_mode == 2:
                rows = [next(row for row in rows if page in row)]
            y, total_width = 16, 0
            for row in rows:
                x, row_height = 16, 0
                for number in row:
                    info = self.state.document.renderer.page_info(number)  # type: ignore[attr-defined]
                    width = max(1, round(info.width_points * self.state.zoom))
                    height = max(1, round(info.height_points * self.state.zoom))
                    self.page_rects[number] = QRect(x, y, width, height)
                    x += width + 12
                    row_height = max(row_height, height)
                total_width = max(total_width, x + 4)
                y += row_height + 16
            self.multi_surface.setFixedSize(total_width, y)
            self._layout_key = key
        rect = self.page_rects.get(page)
        if rect is not None and self.state.layout_mode in (1, 3):
            self.scroll_area.verticalScrollBar().setValue(rect.top() - 16)
        self._placing_pages = False
        self._render_visible_pages()
        QTimer.singleShot(0, self._render_visible_pages)

    def _scroll_changed(self, _value: int) -> None:
        if self.state.layout_mode and not self._placing_pages:
            self._render_visible_pages()
            top = self.scroll_area.verticalScrollBar().value()
            center = top + self.scroll_area.viewport().height() // 2
            current = next((n for n, rect in self.page_rects.items() if rect.top() <= center <= rect.bottom()), None)
            if current is not None and not self.owner._image_gesture and not self.owner._text_gesture:
                self.state.page = current
                self._update_indicator()

    def _render_visible_pages(self) -> None:
        if not self.state.layout_mode or self.owner._active_pane() is not self:
            return
        top = self.scroll_area.verticalScrollBar().value()
        height = self.scroll_area.viewport().height()
        viewport = QRect(0, top, self.multi_surface.width(), height)
        expanded = viewport.adjusted(0, -height // 2, 0, height // 2)
        visible = [number for number, rect in self.page_rects.items() if rect.intersects(expanded)][:8]
        for number, request in list(self.page_requests.items()):
            if number not in visible:
                job = self.owner._jobs.get(request)
                if job is not None and self.owner._pool.tryTake(job):
                    self.owner._jobs.pop(request, None)
                    self.owner._pending.pop(request, None)
                self.page_requests.pop(number, None)
        for number in list(self.visible_canvases):
            if number not in visible:
                removed_canvas = self.visible_canvases.pop(number)
                if self.page_label is removed_canvas:
                    self.page_label = self.single_canvas
                removed_canvas.deleteLater()
        for number in visible:
            canvas = self.visible_canvases.get(number)
            if canvas is None:
                canvas = _PageCanvas()
                canvas.setParent(self.multi_surface)
                canvas.setMinimumSize(1, 1)
                canvas.setGeometry(self.page_rects[number])
                canvas.clicked.connect(lambda x, y, n=number: self._multi_clicked(n, x, y))
                canvas.gesture_started.connect(self._canvas_gesture_started)
                canvas.gesture_moved.connect(self._canvas_gesture_moved)
                canvas.gesture_finished.connect(self._canvas_gesture_finished)
                canvas.gesture_cancelled.connect(self._canvas_gesture_cancelled)
                canvas.show()
                self.visible_canvases[number] = canvas
            cached = self.state.cache.get((number, round(self.state.zoom * 100)))
            if cached is not None:
                canvas.setPixmap(cached)
            elif number not in self.page_requests:
                self.owner._schedule_render(self.state, number, self.state.zoom, False)
                self.page_requests[number] = self.owner._request_id

    def _multi_clicked(self, page: int, x: float, y: float) -> None:
        self.state.page = page
        self.page_label = self.visible_canvases[page]
        self._update_indicator()
        self._canvas_clicked(x, y)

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
            self._open_factory: Callable[[Path, str | None], DocumentView] = self._open_default_document
        else:
            self._open_factory = open_document
        self._documents: dict[int, _OpenDocument] = {}
        self._session_manager = DocumentSessionManager()
        self._session_executor = build_session_executor(self._session_manager)
        self._session_ids: dict[int, UUID] = {}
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
        self._operation_pool = QThreadPool(self)
        self._operation_pool.setMaxThreadCount(2)
        self._operation_ids = count(1)
        self._operation_jobs: dict[int, _OperationJob] = {}
        self._operation_callbacks: dict[
            int, tuple[_OpenDocument | None, str, Callable[[object], None] | None, bool]
        ] = {}
        self._busy_documents: set[int] = set()
        self._selected_image: tuple[int, int, str, tuple[float, float, float, float]] | None = None
        self._selected_text: tuple[int, int, str, tuple[float, float, float, float], str] | None = None
        self._selected_added_text: tuple[int, int, str, tuple[float, float, float, float], str] | None = None
        self._image_gesture: tuple[int, int, str, tuple[float, float, float, float], float, float, str] | None = None
        self._text_gesture: tuple[int, int, str, tuple[float, float, float, float], float, float] | None = None
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(True)
        self.tabs.tabBar().hide()
        self.tabs.currentChanged.connect(self._activate_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.setCentralWidget(self.tabs)
        self._make_workspace_toolbar()
        self._make_toolbar()
        self._make_menus()
        self._make_inspector()
        self._make_tool_rail()
        self._make_search_panel()
        self._make_view_status_controls()
        self.statusBar().showMessage("Ready — documents stay on this device")
        self.dark_action.setChecked(True)

    def _make_workspace_toolbar(self) -> None:
        document_header = QToolBar("Documents", self)
        document_header.setMovable(False)
        document_header.setObjectName("DocumentHeader")
        self.addToolBar(document_header)
        self.home_button = QToolButton(self)
        self.home_button.setText("Home")
        self.home_button.setToolTip("Open the start workspace")
        self.home_button.clicked.connect(self.show_home)
        document_header.addWidget(self.home_button)
        self.document_tabs = QTabBar(self)
        self.document_tabs.setObjectName("DocumentTabs")
        self.document_tabs.setDocumentMode(True)
        self.document_tabs.setMovable(True)
        self.document_tabs.setTabsClosable(True)
        self.document_tabs.setUsesScrollButtons(True)
        self.document_tabs.setExpanding(False)
        self.document_tabs.setMinimumWidth(320)
        self.document_tabs.currentChanged.connect(self.tabs.setCurrentIndex)
        self.document_tabs.tabCloseRequested.connect(self.close_tab)
        self.document_tabs.tabMoved.connect(self._document_tab_moved)
        document_header.addWidget(self.document_tabs)
        self.open_button = QToolButton(self)
        self.open_button.setText("Open")
        self.open_button.setToolTip("Open a PDF")
        self.open_button.clicked.connect(self.open_dialog)
        document_header.addWidget(self.open_button)
        self.document_header = document_header
        self.addToolBarBreak()

        toolbar = QToolBar("Workspace", self)
        toolbar.setMovable(False)
        toolbar.setObjectName("WorkspaceToolbar")
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(toolbar)
        self.menu_button = QToolButton(self)
        self.menu_button.setText("Menu")
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        toolbar.addWidget(self.menu_button)
        toolbar.addSeparator()
        modes = QTabBar()
        modes.setObjectName("WorkspaceModes")
        modes.setShape(QTabBar.Shape.RoundedSouth)
        modes.addTab("All Tools")
        modes.addTab("Read")
        modes.addTab("Edit")
        modes.addTab("Convert")
        modes.addTab("E-Sign")
        modes.setCurrentIndex(1)
        self.workspace_modes = modes
        modes.setTabToolTip(3, "Conversion workflows are not part of the current MVP")
        modes.setTabToolTip(4, "Signing workflows are not part of the current MVP")
        modes.currentChanged.connect(self._workspace_mode_changed)
        toolbar.addWidget(modes)
        toolbar.addSeparator()
        self.workspace_search = QLineEdit()
        self.workspace_search.setPlaceholderText("Find tools and commands")
        self.workspace_search.setMaximumWidth(260)
        self.workspace_search.returnPressed.connect(self._show_search)
        toolbar.addWidget(self.workspace_search)
        self.workspace_toolbar = toolbar

    def _sync_document_tabs(self) -> None:
        tabs = self.document_tabs
        tabs.blockSignals(True)
        while tabs.count() > self.tabs.count():
            tabs.removeTab(tabs.count() - 1)
        while tabs.count() < self.tabs.count():
            tabs.addTab("")
        for index in range(self.tabs.count()):
            title = self.tabs.tabText(index)
            tabs.setTabText(index, title)
            tabs.setTabToolTip(index, title)
        if self.tabs.count():
            tabs.setCurrentIndex(self.tabs.currentIndex())
        tabs.blockSignals(False)

    def _document_tab_moved(self, source: int, target: int) -> None:
        if source == target or not (0 <= source < self.tabs.count() and 0 <= target < self.tabs.count()):
            return
        widget = self.tabs.widget(source)
        if widget is None:
            return
        was_blocked = self.tabs.blockSignals(True)
        title = self.tabs.tabText(source)
        self.tabs.removeTab(source)
        self.tabs.insertTab(target, widget, title)
        self.tabs.setCurrentIndex(target)
        self.tabs.blockSignals(was_blocked)
        self._sync_document_tabs()
        self._activate_tab(target)

    def show_home(self) -> None:
        """Show a small start surface with working create and open actions."""
        dialog = QDialog(self)
        dialog.setWindowTitle("TechnoPDF Studio — Home")
        dialog.setMinimumWidth(360)
        layout = QVBoxLayout(dialog)
        heading = QLabel("TechnoPDF Studio")
        heading.setObjectName("HomeHeading")
        layout.addWidget(heading)
        layout.addWidget(QLabel("Create a PDF or open a document to continue."))
        selected: dict[str, Callable[[], None]] = {}

        def choose(action: Callable[[], None]) -> None:
            selected["action"] = action
            dialog.accept()

        for label, callback in (
            ("Open PDF…", self.open_dialog),
            ("New blank PDF…", self.create_blank_document),
            ("Create PDF from text…", self.create_text_document),
            ("Create PDF from images…", self.create_image_document),
        ):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, action=callback: choose(action))
            layout.addWidget(button)
        dialog.exec()
        action = selected.get("action")
        if action is not None:
            action()

    def _make_inspector(self) -> None:
        self.inspector = QDockWidget("Properties", self)
        self.inspector.setObjectName("PropertiesInspector")
        self.inspector.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self.inspector.setMinimumWidth(220)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 12, 12, 12)
        self.inspector_title = QLabel("Document properties")
        self.inspector_title.setObjectName("InspectorTitle")
        self.inspector_details = QLabel("Select a supported text or image object to inspect it.")
        self.inspector_details.setWordWrap(True)
        layout.addWidget(self.inspector_title)
        layout.addWidget(self.inspector_details)
        self.text_size_button = QPushButton("Text size…", self)
        self.text_size_button.clicked.connect(self.change_selected_text_size)
        self.delete_text_button = QPushButton("Delete added text…", self)
        self.delete_text_button.clicked.connect(self.delete_selected_text)
        for button in (self.text_size_button, self.delete_text_button):
            button.setEnabled(False)
            layout.addWidget(button)
        layout.addStretch(1)
        self.inspector.setWidget(content)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.inspector)
        self.inspector.hide()
        rail = QDockWidget("Inspector tools", self)
        rail.setObjectName("InspectorRail")
        rail.setTitleBarWidget(QWidget(rail))
        rail.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        rail.setFixedWidth(48)
        rail_content = QWidget()
        rail_layout = QVBoxLayout(rail_content)
        rail_layout.setContentsMargins(4, 8, 4, 8)
        properties = QToolButton(self)
        properties.setText("ⓘ")
        self.properties_button = properties
        properties.setToolTip("Show object and document properties")
        properties.setFixedSize(36, 36)
        properties.clicked.connect(self._toggle_inspector)
        rail_layout.addWidget(properties)
        pages = QToolButton(self)
        pages.setText("▤")
        self.pages_button = pages
        pages.setToolTip("Show or hide page thumbnails")
        pages.setFixedSize(36, 36)
        pages.clicked.connect(self._toggle_page_thumbnails)
        rail_layout.addWidget(pages)
        rail_layout.addStretch(1)
        rail.setWidget(rail_content)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, rail)
        self.inspector_rail = rail

    def _toggle_page_thumbnails(self) -> None:
        pane = self._active_pane()
        if pane is None:
            self.statusBar().showMessage("Open a PDF to browse its pages", 3000)
            return
        pane.thumbnails.setVisible(pane.thumbnails.isHidden())

    def _toggle_inspector(self) -> None:
        self.inspector.setVisible(self.inspector.isHidden())

    def _refresh_inspector(self) -> None:
        pane = self._active_pane()
        added = self._selected_added_text
        can_edit_added = pane is not None and added is not None and added[:2] == (id(pane.state), pane.state.page)
        self.text_size_button.setEnabled(can_edit_added)
        self.delete_text_button.setEnabled(can_edit_added)
        if pane is None:
            self.inspector_title.setText("Document properties")
            self.inspector_details.setText("Open a PDF to inspect its pages or supported objects.")
            return
        state = pane.state
        selected = self._selected_added_text or self._selected_image or self._selected_text
        if selected is not None and selected[:2] == (id(state), state.page):
            bounds = selected[3]
            kind = (
                "Added text"
                if selected is self._selected_added_text
                else "Image"
                if selected is self._selected_image
                else "Source text"
            )
            self.inspector_title.setText(kind)
            self.inspector_details.setText(
                f"Page {state.page}\n\nBounds\nX: {bounds[0]:.1f} pt\nY: {bounds[1]:.1f} pt\n"
                f"Width: {bounds[2] - bounds[0]:.1f} pt\nHeight: {bounds[3] - bounds[1]:.1f} pt"
            )
            return
        info = state.document.info
        document_name = info.source_path.name if info.source_path is not None else "Untitled PDF"
        self.inspector_title.setText("Document properties")
        self.inspector_details.setText(
            f"{document_name}\n\nPage {state.page} of {info.page_count}\nZoom {round(state.zoom * 100)}%"
        )

    def _workspace_mode_changed(self, index: int) -> None:
        if index == 0 and hasattr(self, "all_tools_menu"):
            point = self.workspace_toolbar.mapToGlobal(self.workspace_toolbar.rect().bottomLeft())
            self.all_tools_menu.popup(point)
        elif index == 2:
            self.statusBar().showMessage("Edit tools are available in the left palette and Organize menu", 3500)
        if index in (3, 4):
            self.statusBar().showMessage("This workspace is outside the current MVP scope")

    def _make_tool_rail(self) -> None:
        dock = QDockWidget("Tools", self)
        dock.setObjectName("ToolRail")
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(4)
        self.tool_select_text = QPushButton("Select Text")
        self.tool_select_text.setCheckable(True)
        self.tool_select_text.setToolTip("Select and drag TechnoPDF-added text; source text is replacement-only")
        self.tool_select_text.clicked.connect(lambda checked: self.select_source_text_action.setChecked(checked))
        self.tool_select_image = QPushButton("Select Image")
        self.tool_select_image.setCheckable(True)
        self.tool_select_image.setToolTip("Select, drag, or resize a supported image")
        self.tool_select_image.clicked.connect(lambda checked: self.select_added_image_action.setChecked(checked))
        add_text = QPushButton("Add Text")
        self.add_text_button = add_text
        add_text.clicked.connect(self.add_text_to_page_dialog)
        add_image = QPushButton("Add Image")
        self.add_image_button = add_image
        add_image.clicked.connect(self.add_image_to_page_dialog)
        self.tool_select_text.setText("T")
        self.tool_select_image.setText("▧")
        add_text.setText("＋T")
        add_image.setText("＋▧")
        add_text.setToolTip("Add text to the current page")
        add_image.setToolTip("Add an image to the current page")
        for control in (self.tool_select_text, self.tool_select_image, add_text, add_image):
            control.setFixedSize(36, 36)
            layout.addWidget(control)
        layout.addStretch(1)
        dock.setWidget(panel)
        dock.setTitleBarWidget(QWidget(dock))
        dock.setFixedWidth(48)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        self.select_source_text_action.toggled.connect(self.tool_select_text.setChecked)
        self.select_added_image_action.toggled.connect(self.tool_select_image.setChecked)
        self.select_source_text_action.toggled.connect(self._refresh_inspector)
        self.select_added_image_action.toggled.connect(self._refresh_inspector)

    def _make_view_status_controls(self) -> None:
        """Put compact navigation and zoom controls at the lower-right edge."""
        bar = self.statusBar()
        self.layout_mode = QComboBox(self)
        self.layout_mode.setObjectName("PageLayoutMode")
        self.layout_mode.addItem("Single page")
        self.layout_mode.addItems(("Continuous", "Two-page", "Two-page continuous"))
        self.layout_mode.setEnabled(True)
        self.layout_mode.setToolTip("Page layout")
        self.layout_mode.currentIndexChanged.connect(self._change_page_layout)
        self.cover_checkbox = QCheckBox("Cover page", self)
        self.cover_checkbox.toggled.connect(self._change_cover_page)
        self.page_spin.setMaximumWidth(62)
        self.page_spin.setToolTip("Current page")
        self.page_label.setMinimumWidth(58)
        self.zoom_label = QLabel("100%", self)
        self.zoom_label.setMinimumWidth(42)
        self.zoom_minus = QToolButton(self)
        self.zoom_minus.setText("−")
        self.zoom_minus.setToolTip("Zoom out")
        self.zoom_minus.clicked.connect(lambda: self.zoom_by(1 / 1.2))
        self.zoom_plus = QToolButton(self)
        self.zoom_plus.setText("+")
        self.zoom_plus.setToolTip("Zoom in")
        self.zoom_plus.clicked.connect(lambda: self.zoom_by(1.2))
        self.fit_button = QToolButton(self)
        self.fit_button.setText("Fit")
        self.fit_button.setToolTip("Fit page in the document area")
        self.fit_button.clicked.connect(lambda: self.fit_page(width_only=False))
        for widget in (
            self.layout_mode,
            self.cover_checkbox,
            self.previous_page_button,
            self.page_spin,
            self.page_label,
            self.next_page_button,
            self.zoom_minus,
            self.zoom_label,
            self.zoom_plus,
            self.fit_button,
        ):
            bar.addPermanentWidget(widget)

    def _change_page_layout(self, mode: int) -> None:
        pane = self._active_pane()
        if pane is not None:
            pane.set_layout_mode(mode)

    def _change_cover_page(self, enabled: bool) -> None:
        pane = self._active_pane()
        if pane is not None:
            pane.state.cover_page = enabled
            pane._layout_key = None
            pane.show_page(pane.state.page)

    def _open_default_document(self, path: Path, password: str | None) -> DocumentView:
        from technopdf.pdf.operations import inspect_pdf
        from technopdf.pdf.render import PdfiumRenderer

        renderer = cast(_ManagedRenderer, PdfiumRenderer(path, password=password))
        source = path.resolve()
        temporary_root = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation))
        work_root = temporary_root / "TechnoPDF Studio" / "working"
        work_root.mkdir(parents=True, exist_ok=True)
        read_roots: tuple[Path, ...] = (source.parent,)
        session: ManagedPdfSession | None = None
        signed = False
        unavailable: str | None = None
        if renderer.info.is_encrypted:
            unavailable = "Encrypted PDFs can be viewed, but safe rewrite operations are not supported."
        else:
            try:
                inspection = inspect_pdf(source, approved_read_roots=read_roots)
                signed = inspection.has_signatures is True
                if signed:
                    unavailable = "Signed PDFs are view-only because rewriting would invalidate their signatures."
                elif inspection.has_signatures is None:
                    unavailable = "Signature status could not be verified; rewrite operations are disabled."
                else:
                    session = ManagedPdfSession(
                        source,
                        approved_read_roots=read_roots,
                        approved_write_roots=(work_root,),
                        working_directory=work_root,
                    )
            except Exception:
                unavailable = "Safe rewrite operations are unavailable for this PDF."
        if session is not None:
            read_roots = (*read_roots, work_root)
        return _RendererDocument(
            renderer=renderer,
            original_path=source,
            session=session,
            approved_read_roots=read_roots,
            approved_write_roots=(work_root,),
            signed=signed,
            unavailable_reason=unavailable,
            password=password,
        )

    def _make_toolbar(self) -> None:
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setMaximum(1)
        self.page_spin.valueChanged.connect(self.set_page)
        self.page_label = QLabel("Page 0 / 0")
        self.previous_page_button = QToolButton(self)
        self.previous_page_button.setText("‹")
        self.previous_page_button.setToolTip("Previous page")
        self.previous_page_button.clicked.connect(lambda: self.step_page(-1))
        self.next_page_button = QToolButton(self)
        self.next_page_button.setText("›")
        self.next_page_button.setToolTip("Next page")
        self.next_page_button.clicked.connect(lambda: self.step_page(1))

    def _make_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        new_action = QAction("&New Blank PDF…", self)
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self.create_blank_document)
        file_menu.addAction(new_action)
        file_menu.addAction("Create PDF from Text…", self.create_text_document)
        file_menu.addAction("Create PDF from Images…", self.create_image_document)
        open_action = QAction("&Open…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_dialog)
        file_menu.addAction(open_action)
        close_action = QAction("Close Tab", self)
        close_action.setShortcut("Ctrl+W")
        close_action.triggered.connect(lambda: self.close_tab(self.tabs.currentIndex()))
        file_menu.addAction(close_action)
        self.save_as_action = QAction("Save As…", self)
        self.save_as_action.setShortcut("Ctrl+Shift+S")
        # QAction.triggered emits a checked bool; do not pass it as the optional state parameter.
        self.save_as_action.triggered.connect(lambda: self.save_as())
        file_menu.addAction(self.save_as_action)
        edit_menu = self.menuBar().addMenu("&Edit")
        undo_action = QAction("Undo", self)
        undo_action.setShortcut("Ctrl+Z")
        undo_action.triggered.connect(self.undo_document)
        edit_menu.addAction(undo_action)
        redo_action = QAction("Redo", self)
        redo_action.setShortcut("Ctrl+Y")
        redo_action.triggered.connect(self.redo_document)
        edit_menu.addAction(redo_action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        view_menu = self.menuBar().addMenu("&View")
        self.dark_action = QAction("Dark Theme", self, checkable=True)
        self.dark_action.toggled.connect(self._apply_theme)
        view_menu.addAction(self.dark_action)
        view_menu.addAction("Fit Page", lambda: self.fit_page(width_only=False))
        view_menu.addAction("Fit Width", lambda: self.fit_page(width_only=True))
        full_screen = QAction("Full Screen", self, checkable=True)
        full_screen.setShortcut("F11")
        full_screen.toggled.connect(lambda enabled: self.showFullScreen() if enabled else self.showNormal())
        view_menu.addAction(full_screen)
        self.addAction(full_screen)
        self.search_action = QAction("Search Text", self)
        self.search_action.setShortcut("Ctrl+F")
        self.search_action.triggered.connect(self._show_search)
        view_menu.addAction(self.search_action)

        self.organize_menu = self.menuBar().addMenu("&Organize")
        self.organize_menu.addAction("Merge PDFs…", self.merge_documents)
        self.organize_menu.addAction("Split PDF…", self.split_document)
        self.organize_menu.addAction("Extract Selected Pages…", self.extract_selected_pages)
        self.organize_menu.addAction("Rotate Selected Pages…", self.rotate_selected_pages)
        self.organize_menu.addAction("Delete Selected Pages…", self.delete_selected_pages)
        self.organize_menu.addAction("Reorder Pages…", self.reorder_pages_dialog)
        self.organize_menu.addAction("Insert Blank Page…", self.insert_blank_page_dialog)
        self.organize_menu.addAction("Duplicate Selected Pages…", self.duplicate_pages_dialog)
        self.organize_menu.addAction("Add Text to Current Page…", self.add_text_to_page_dialog)
        self.organize_menu.addAction("Edit Added Text…", self.edit_added_text_dialog)
        self.organize_menu.addAction("Change Selected Added Text Size…", self.change_selected_text_size)
        self.organize_menu.addAction("Delete Selected Added Text…", self.delete_selected_text)
        self.organize_menu.addAction("Inspect Page Content…", self.inspect_page_content_dialog)
        self.organize_menu.addAction("Add Image to Current Page…", self.add_image_to_page_dialog)
        self.select_added_image_action = QAction("Select Supported Image by Click", self, checkable=True)
        self.organize_menu.addAction(self.select_added_image_action)
        self.select_source_text_action = QAction("Select Text to Move/Replace by Click", self, checkable=True)
        self.select_source_text_action.toggled.connect(
            lambda enabled: self.select_added_image_action.setChecked(False) if enabled else None
        )
        self.select_added_image_action.toggled.connect(
            lambda enabled: self.select_source_text_action.setChecked(False) if enabled else None
        )
        self.organize_menu.addAction(self.select_source_text_action)
        self.organize_menu.addAction("Replace Selected Source Text…", self.replace_selected_source_text)
        self.organize_menu.addAction("Move/Resize Selected Image…", self.transform_added_image_dialog)
        self.organize_menu.addAction("Rotate Selected Image…", self.rotate_selected_image_dialog)
        self.organize_menu.addAction("Replace Selected Image…", self.replace_selected_image_dialog)
        self.organize_menu.addAction("Delete Selected Image…", self.delete_selected_image)
        self.organize_menu.addSeparator()
        self.organize_menu.addAction("Export Text…", self.export_document_text)
        self.organize_menu.addAction("Export Current Page Image…", self.export_current_image)
        self.organize_menu.addAction("Export Selected Page Images…", self.export_selected_images)
        self.all_tools_menu = QMenu("All Tools", self)
        for label, callback in (
            ("Open PDF…", self.open_dialog),
            ("New Blank PDF…", self.create_blank_document),
            ("Create PDF from Text…", self.create_text_document),
            ("Create PDF from Images…", self.create_image_document),
            ("Add Text to Current Page…", self.add_text_to_page_dialog),
            ("Add Image to Current Page…", self.add_image_to_page_dialog),
            ("Organize Pages…", self.reorder_pages_dialog),
            ("Save As…", lambda: self.save_as()),
        ):
            self.all_tools_menu.addAction(label, callback)
        compact_menu = QMenu("Menu", self)
        compact_menu.addMenu(file_menu)
        compact_menu.addMenu(edit_menu)
        compact_menu.addMenu(view_menu)
        compact_menu.addMenu(self.organize_menu)
        self.menu_button.setMenu(compact_menu)
        self.menuBar().setVisible(False)

    def _handle_canvas_click(self, pane: _DocumentPane, x_fraction: float, y_fraction: float) -> None:
        text_selection = self.select_source_text_action.isChecked()
        if not self.select_added_image_action.isChecked() and not text_selection:
            selected = self._selected_image or self._selected_added_text or self._selected_text
            if selected is None:
                return
            state = pane.state
            if selected[:2] != (id(state), state.page):
                self._clear_selected_added_image()
                return
            page_info_method = getattr(state.document.renderer, "page_info", None)
            if page_info_method is None:
                self._clear_selected_added_image()
                return
            page_info = page_info_method(state.page)
            x = x_fraction * page_info.width_points
            y = (1 - y_fraction) * page_info.height_points
            bounds = selected[3]
            if bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]:
                # Keep an existing selection when the press begins on it so the
                # following gesture_started event can initiate a drag.
                return
            self._clear_selected_added_image()
            return
        state = pane.state
        session = self._require_session(state)
        if session is None:
            self.select_added_image_action.setChecked(False)
            return
        from technopdf.pdf.creation import inspect_page_content, list_added_text_placements

        try:
            page_info_method = getattr(state.document.renderer, "page_info", None)
            if page_info_method is None:
                raise ValueError("page geometry is unavailable for this document")
            page_info = page_info_method(state.page)
            if page_info.rotation_degrees % 360:
                raise ValueError("click selection currently supports pages with zero rotation")
            inventory = inspect_page_content(session.current_path, state.page)
            left, bottom, right, top = inventory.crop_box
            if abs(left) > 1e-6 or abs(bottom) > 1e-6:
                raise ValueError("click selection currently requires a page origin at (0, 0)")
            if abs(right - page_info.width_points) > 1e-4 or abs(top - page_info.height_points) > 1e-4:
                raise ValueError("click selection currently requires crop and displayed page bounds to match")
            x = x_fraction * page_info.width_points
            y = (1 - y_fraction) * page_info.height_points
            matches = [
                item
                for item in inventory.objects
                if item.kind == "image"
                and item.bounds is not None
                and item.bounds[0] <= x <= item.bounds[2]
                and item.bounds[1] <= y <= item.bounds[3]
            ]
        except Exception as exc:
            self.select_added_image_action.setChecked(False)
            self.select_source_text_action.setChecked(False)
            target = "Text" if text_selection else "Image"
            self.statusBar().showMessage(f"{target} selection unavailable: {exc}")
            return
        self.select_added_image_action.setChecked(False)
        self.select_source_text_action.setChecked(False)
        if text_selection:
            added_placements = list_added_text_placements(session.current_path, state.page)
            added_matches = [
                item
                for item in added_placements
                if item.bounds[0] <= x <= item.bounds[2] and item.bounds[1] <= y <= item.bounds[3]
            ]
            self._selected_image = None
            self._selected_text = None
            self._selected_added_text = None
            if added_matches:
                added = added_matches[-1]
                self._selected_added_text = (id(state), state.page, added.text_id, added.bounds, added.text)
                pane.page_label.set_selection(
                    self._image_bounds_to_canvas(added.bounds, page_info.width_points, page_info.height_points)
                )
                self.statusBar().showMessage("Added text selected. Drag to move; choose Edit Added Text to replace.")
                self._refresh_inspector()
                return

            text_matches = [
                item
                for item in inventory.objects
                if item.kind == "text_run"
                and item.bounds is not None
                and item.text is not None
                and item.bounds[0] <= x <= item.bounds[2]
                and item.bounds[1] <= y <= item.bounds[3]
            ]
            if not text_matches:
                pane.page_label.set_selection(None)
                self.statusBar().showMessage("No text run at that point")
                self._selected_image = None
                self._selected_text = None
                self._selected_added_text = None
                self._refresh_inspector()
                return
            selected_text = text_matches[-1]
            assert selected_text.bounds is not None and selected_text.text is not None
            self._selected_text = (
                id(state),
                state.page,
                selected_text.handle,
                selected_text.bounds,
                selected_text.text,
            )
            bounds = selected_text.bounds
            pane.page_label.set_selection(
                self._image_bounds_to_canvas(bounds, page_info.width_points, page_info.height_points)
            )
            self.statusBar().showMessage(
                "Source text selected. Choose Replace Selected Source Text; dragging is unsupported for this text."
            )
            self._refresh_inspector()
            return
        if not matches:
            pane.page_label.set_selection(None)
            self._selected_image = None
            self._selected_text = None
            self._selected_added_text = None
            self.statusBar().showMessage("No supported image at that point")
            self._refresh_inspector()
            return
        placement = matches[-1]
        assert placement.bounds is not None
        self._selected_image = (id(state), state.page, placement.handle, placement.bounds)
        self._selected_text = None
        self._selected_added_text = None
        page_width, page_height = page_info.width_points, page_info.height_points
        rect = (
            placement.bounds[0] / page_width,
            1 - placement.bounds[3] / page_height,
            placement.bounds[2] / page_width,
            1 - placement.bounds[1] / page_height,
        )
        pane.page_label.set_selection(rect)
        self.statusBar().showMessage("Image selected. Drag it to move; drag its lower-right handle to resize.")
        self._refresh_inspector()

    def _handle_canvas_gesture_started(self, pane: _DocumentPane, x_fraction: float, y_fraction: float) -> None:
        selected_text = self._selected_added_text
        state = pane.state
        if selected_text is not None and selected_text[:2] == (id(state), state.page):
            page_info_method = getattr(state.document.renderer, "page_info", None)
            if page_info_method is None:
                self._text_gesture = None
                return
            page_info = page_info_method(state.page)
            x, y = x_fraction * page_info.width_points, (1 - y_fraction) * page_info.height_points
            bounds = selected_text[3]
            if bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]:
                self._text_gesture = (*selected_text[:3], bounds, x_fraction, y_fraction)
            else:
                self._text_gesture = None
            self._image_gesture = None
            return
        self._text_gesture = None
        selected = self._selected_image
        if selected is None or selected[:2] != (id(state), state.page):
            self._image_gesture = None
            return
        page_info_method = getattr(state.document.renderer, "page_info", None)
        if page_info_method is None:
            self._image_gesture = None
            return
        page_info = page_info_method(state.page)
        x, y = x_fraction * page_info.width_points, (1 - y_fraction) * page_info.height_points
        bounds = selected[3]
        if not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]):
            self._image_gesture = None
            return
        # Drag the displayed lower-right handle to resize; drag the image body to move.
        handle_x, handle_y = bounds[2] / page_info.width_points, 1 - bounds[1] / page_info.height_points
        pixmap = pane.page_label.pixmap()
        if pixmap is None or pixmap.isNull():
            self._image_gesture = None
            return
        display_size = pixmap.deviceIndependentSize()
        tolerance_x = 12 / display_size.width()
        tolerance_y = 12 / display_size.height()
        mode = (
            "resize"
            if abs(handle_x - x_fraction) <= tolerance_x and abs(handle_y - y_fraction) <= tolerance_y
            else "move"
        )
        self._image_gesture = (*selected[:3], bounds, x_fraction, y_fraction, mode)

    def _handle_canvas_gesture_moved(self, pane: _DocumentPane, x_fraction: float, y_fraction: float) -> None:
        text_gesture = self._text_gesture
        if text_gesture is not None and text_gesture[:2] == (id(pane.state), pane.state.page):
            page_info_method = getattr(pane.state.document.renderer, "page_info", None)
            if page_info_method is None:
                return
            page_info = page_info_method(pane.state.page)
            bounds = self._translated_text_bounds(
                text_gesture[3],
                (x_fraction - text_gesture[4]) * page_info.width_points,
                (text_gesture[5] - y_fraction) * page_info.height_points,
            )
            if self._text_bounds_fit_page(bounds, page_info.width_points, page_info.height_points):
                pane.page_label.set_selection(
                    self._image_bounds_to_canvas(bounds, page_info.width_points, page_info.height_points)
                )
            return
        gesture = self._image_gesture
        if gesture is None or gesture[0:2] != (id(pane.state), pane.state.page):
            return
        page_info_method = getattr(pane.state.document.renderer, "page_info", None)
        if page_info_method is None:
            return
        page_info = page_info_method(pane.state.page)
        image_bounds = self._image_gesture_bounds(
            gesture, x_fraction, y_fraction, page_info.width_points, page_info.height_points
        )
        if image_bounds is not None:
            pane.page_label.set_selection(
                self._image_bounds_to_canvas(image_bounds, page_info.width_points, page_info.height_points)
            )

    def _handle_canvas_gesture_finished(self, pane: _DocumentPane, x_fraction: float, y_fraction: float) -> None:
        text_gesture = self._text_gesture
        self._text_gesture = None
        if text_gesture is not None:
            if text_gesture[:2] != (id(pane.state), pane.state.page):
                return
            page_info_method = getattr(pane.state.document.renderer, "page_info", None)
            if page_info_method is None:
                self._handle_canvas_gesture_cancelled(pane)
                return
            page_info = page_info_method(pane.state.page)
            dx = (x_fraction - text_gesture[4]) * page_info.width_points
            dy = (text_gesture[5] - y_fraction) * page_info.height_points
            moved = self._translated_text_bounds(text_gesture[3], dx, dy)
            if abs(dx) < 0.01 and abs(dy) < 0.01:
                return
            if not self._text_bounds_fit_page(moved, page_info.width_points, page_info.height_points):
                pane.page_label.set_selection(
                    self._image_bounds_to_canvas(text_gesture[3], page_info.width_points, page_info.height_points)
                )
                self.statusBar().showMessage("Move text refused: the text must remain inside the page")
                return
            state = pane.state
            session = self._require_session(state)
            document_id = self._session_ids.get(id(state))
            if session is None or document_id is None:
                return
            current_document_id = document_id
            page = state.page
            revision = session.revision
            self._run_operation(
                "Move Added Text",
                lambda: execute_desktop_command(
                    self._session_executor,
                    name="text_transform_added",
                    document_id=current_document_id,
                    revision=revision,
                    arguments={
                        "page_number": page,
                        "text_id": text_gesture[2],
                        "dx": dx,
                        "dy": dy,
                    },
                ),
                state=state,
                on_success=lambda _result: self._clear_selected_added_image(),
                mutates=True,
            )
            return
        gesture = self._image_gesture
        self._image_gesture = None
        if gesture is None or gesture[0:2] != (id(pane.state), pane.state.page):
            return
        page_info_method = getattr(pane.state.document.renderer, "page_info", None)
        if page_info_method is None:
            self._clear_selected_added_image()
            return
        page_info = page_info_method(pane.state.page)
        bounds = self._image_gesture_bounds(
            gesture, x_fraction, y_fraction, page_info.width_points, page_info.height_points
        )
        if bounds is None:
            self._clear_selected_added_image()
            self.statusBar().showMessage(
                "Image gesture refused: resulting geometry must have positive width and height"
            )
            return
        original = gesture[3]
        if all(abs(left - right) < 0.01 for left, right in zip(bounds, original, strict=True)):
            return
        state = pane.state
        session = self._require_session(state)
        document_id = self._session_ids.get(id(state))
        if session is None or document_id is None:
            return
        x0, y0, x1, y1 = bounds
        page = state.page
        revision = session.revision
        self._run_operation(
            "Move/Resize Selected Image",
            lambda: execute_desktop_command(
                self._session_executor,
                name="image_transform_selected",
                document_id=document_id,
                revision=revision,
                arguments={
                    "page_number": page,
                    "object_handle": gesture[2],
                    "x": x0,
                    "y": y0,
                    "width": x1 - x0,
                    "height": y1 - y0,
                },
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

    def _handle_canvas_gesture_cancelled(self, pane: _DocumentPane) -> None:
        text_gesture = self._text_gesture
        self._text_gesture = None
        image_gesture = self._image_gesture
        self._image_gesture = None
        if text_gesture is not None and text_gesture[:2] == (id(pane.state), pane.state.page):
            page_info_method = getattr(pane.state.document.renderer, "page_info", None)
            if page_info_method is None:
                return
            page_info = page_info_method(pane.state.page)
            pane.page_label.set_selection(
                self._image_bounds_to_canvas(
                    text_gesture[3],
                    page_info.width_points,
                    page_info.height_points,
                )
            )
        elif image_gesture is not None and image_gesture[:2] == (id(pane.state), pane.state.page):
            page_info_method = getattr(pane.state.document.renderer, "page_info", None)
            if page_info_method is None:
                return
            page_info = page_info_method(pane.state.page)
            pane.page_label.set_selection(
                self._image_bounds_to_canvas(
                    image_gesture[3],
                    page_info.width_points,
                    page_info.height_points,
                )
            )

    @staticmethod
    def _translated_text_bounds(
        original: tuple[float, float, float, float], dx: float, dy: float
    ) -> tuple[float, float, float, float]:
        return original[0] + dx, original[1] + dy, original[2] + dx, original[3] + dy

    @staticmethod
    def _text_bounds_fit_page(bounds: tuple[float, float, float, float], page_width: float, page_height: float) -> bool:
        return bounds[0] >= 0 and bounds[1] >= 0 and bounds[2] <= page_width and bounds[3] <= page_height

    @staticmethod
    def _image_gesture_bounds(
        gesture: tuple[int, int, str, tuple[float, float, float, float], float, float, str],
        x_fraction: float,
        y_fraction: float,
        page_width: float,
        page_height: float,
    ) -> tuple[float, float, float, float] | None:
        _, _, _, original, start_x, start_y, mode = gesture
        if mode == "resize":
            bounds = (original[0], (1 - y_fraction) * page_height, x_fraction * page_width, original[3])
        else:
            dx = (x_fraction - start_x) * page_width
            dy = (start_y - y_fraction) * page_height
            bounds = (original[0] + dx, original[1] + dy, original[2] + dx, original[3] + dy)
        if bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
            return None
        return bounds

    @staticmethod
    def _image_bounds_to_canvas(
        bounds: tuple[float, float, float, float], page_width: float, page_height: float
    ) -> tuple[float, float, float, float]:
        return bounds[0] / page_width, 1 - bounds[3] / page_height, bounds[2] / page_width, 1 - bounds[1] / page_height

    def _clear_selected_added_image(self) -> None:
        self._selected_image = None
        self._selected_text = None
        self._selected_added_text = None
        self._text_gesture = None
        self._image_gesture = None
        for pane in self._panes.values():
            pane.page_label.set_selection(None)
        self._refresh_inspector()

    def replace_selected_source_text(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        selected = self._selected_text
        if selected is None or selected[:2] != (id(state), state.page):
            QMessageBox.information(self, "Select a text run", "Use Organize > Select Text Run by Click first.")
            return
        session = self._require_session(state)
        document_id = self._session_ids.get(id(state))
        if session is None or document_id is None:
            return
        text, accepted = QInputDialog.getText(
            self,
            "Replace Source Text",
            "Replacement (WinAnsi, same character count and measured advance):",
            QLineEdit.EchoMode.Normal,
            selected[4],
        )
        if not accepted:
            return
        page = state.page
        revision = session.revision
        self._run_operation(
            "Replace Source Text",
            lambda: execute_desktop_command(
                self._session_executor,
                name="text_replace_source_line",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "object_handle": selected[2], "text": text},
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

    def _make_search_panel(self) -> None:
        self.search_dock = QDockWidget("Text Search", self)
        content = QWidget()
        layout = QVBoxLayout(content)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search document text")
        self.search_button = QPushButton("Search")
        self.case_sensitive = QCheckBox("Case sensitive")
        self.search_results = QListWidget()
        self.search_button.clicked.connect(self.search_document)
        self.search_input.returnPressed.connect(self.search_document)
        self.search_results.itemActivated.connect(self._open_search_result)
        layout.addWidget(self.search_input)
        layout.addWidget(self.case_sensitive)
        layout.addWidget(self.search_button)
        layout.addWidget(self.search_results)
        self.search_dock.setWidget(content)
        self.search_dock.hide()

    def _show_search(self) -> None:
        self.search_dock.show()
        self.search_input.setFocus()

    def _selected_pages(self, state: _OpenDocument | None = None) -> tuple[int, ...]:
        pane = self._active_pane() if state is None or state is self._active_state else None
        if pane is None:
            pane = next((candidate for candidate in self._panes.values() if candidate.state is state), None)
        if pane is None:
            return ()
        return tuple(sorted(int(item.data(Qt.ItemDataRole.UserRole)) for item in pane.thumbnails.selectedItems()))

    def _require_active_document(self) -> tuple[_DocumentPane, _OpenDocument] | None:
        pane = self._active_pane()
        if pane is None or self._active_state is None:
            QMessageBox.information(self, "No document open", "Open a PDF before using document operations.")
            return None
        return pane, self._active_state

    def _require_session(self, state: _OpenDocument) -> ManagedPdfSession | None:
        session = state.document.session
        if session is None:
            reason = getattr(state.document, "unavailable_reason", None)
            QMessageBox.warning(self, "PDF is view-only", reason or "Safe rewrite operations are unavailable.")
        return session

    def _run_operation(
        self,
        label: str,
        operation: Callable[[], object],
        *,
        state: _OpenDocument | None = None,
        on_success: Callable[[object], None] | None = None,
        mutates: bool = False,
    ) -> None:
        if state is not None and id(state) in self._busy_documents:
            self.statusBar().showMessage("An operation is already running for this document")
            return
        identifier = next(self._operation_ids)
        job = _OperationJob(identifier, operation)
        job.signals.finished.connect(self._operation_finished)
        self._operation_jobs[identifier] = job
        self._operation_callbacks[identifier] = (state, label, on_success, mutates)
        if state is not None:
            self._busy_documents.add(id(state))
        self.statusBar().showMessage(f"{label} in progress…")
        self._operation_pool.start(job)

    @Slot(int, object, str)
    def _operation_finished(self, identifier: int, result: object, error: str) -> None:
        self._operation_jobs.pop(identifier, None)
        operation = self._operation_callbacks.pop(identifier, None)
        if operation is None:
            return
        state, label, on_success, mutates = operation
        if state is not None:
            self._busy_documents.discard(id(state))
        if error:
            if state is not None and mutates:
                self._refresh_document_view(state)
            QMessageBox.critical(self, f"{label} failed", error)
            self.statusBar().showMessage(f"{label} failed")
            return
        if state is not None and mutates:
            self._refresh_document_view(state, modified=True)
        if on_success is not None:
            on_success(result)
        self.statusBar().showMessage(f"{label} complete")

    def _refresh_document_view(self, state: _OpenDocument, *, modified: bool = False) -> None:
        pane = next((candidate for candidate in self._panes.values() if candidate.state is state), None)
        if pane is None:
            return
        if modified:
            state.is_dirty = bool(state.document.session and state.document.session.is_modified)
            if isinstance(state.document, _RendererDocument) and state.document.session is not None:
                state.document.renderer.close()
                from technopdf.pdf.render import PdfiumRenderer

                state.document.renderer = cast(_ManagedRenderer, PdfiumRenderer(state.document.session.current_path))
        state.page = min(state.page, max(1, state.document.info.page_count))
        state.generation = -1
        state.cache.clear()
        state.thumb_cache.clear()
        index = self.tabs.indexOf(pane)
        base_title = state.document.info.source_path.name if state.document.info.source_path else "Document"
        self.tabs.setTabText(index, f"{base_title}{'*' if state.is_dirty else ''}")
        self._sync_document_tabs()
        pane.rebuild_thumbnails()
        pane.show_page(state.page)

    def _overwrite_allowed(self, path: Path) -> bool:
        if not path.exists():
            return False
        return (
            QMessageBox.question(
                self,
                "Replace existing file?",
                f"Replace {path.name}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def _file_command(
        self,
        name: str,
        arguments: dict[str, object],
        *,
        read_roots: tuple[Path, ...],
        write_roots: tuple[Path, ...] = (),
    ) -> object:
        """Dispatch a desktop file operation through the shared executor."""
        return execute_desktop_file_command(
            self._session_executor,
            name=name,
            arguments=arguments,
            approved_read_roots=read_roots,
            approved_write_roots=write_roots,
        )

    def save_as(self, state: _OpenDocument | None = None, on_saved: Callable[[], None] | None = None) -> None:
        if state is None:
            active = self._require_active_document()
            if active is None:
                return
            _pane, state = active
        pane = next((candidate for candidate in self._panes.values() if candidate.state is state), None)
        if pane is None:
            return
        if self._require_session(state) is None:
            return
        current = state.document.info.source_path
        suggestion = str(current.with_name(f"{current.stem}_copy.pdf")) if current else "document_copy.pdf"
        path_text, _ = QFileDialog.getSaveFileName(self, "Save PDF As", suggestion, "PDF documents (*.pdf)")
        if not path_text:
            return
        destination = Path(path_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return

        def saved(_result: object) -> None:
            state.is_dirty = False
            index = self.tabs.indexOf(cast(QWidget, pane))
            if index < 0:
                return
            title = current.name if current else destination.name
            self.tabs.setTabText(index, title)
            self._sync_document_tabs()
            self.statusBar().showMessage(f"Saved a copy to {destination}")
            if on_saved is not None:
                on_saved()

        self._run_operation(
            "Save As",
            lambda: state.document.save_as(destination, overwrite=overwrite),
            state=state,
            on_success=saved,
        )

    def merge_documents(self) -> None:
        sources_text, _ = QFileDialog.getOpenFileNames(self, "Choose PDFs to Merge", "", "PDF documents (*.pdf)")
        if len(sources_text) < 2:
            return
        sources = tuple(Path(value).expanduser().resolve() for value in sources_text)
        destination_text, _ = QFileDialog.getSaveFileName(
            self, "Save Merged PDF", "merged.pdf", "PDF documents (*.pdf)"
        )
        if not destination_text:
            return
        destination = Path(destination_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return
        read_roots = tuple(dict.fromkeys(path.parent for path in sources))
        write_roots = (destination.parent,)

        def open_result(result: object) -> None:
            destination = Path(cast(str, cast(ToolResult, result).content["destination"]))
            self.open_path(destination)

        self._run_operation(
            "Merge PDFs",
            lambda: self._file_command(
                "doc_combine",
                {"sources": sources, "destination": destination, "overwrite": overwrite},
                read_roots=read_roots,
                write_roots=write_roots,
            ),
            on_success=open_result,
        )

    def split_document(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        pane, state = active
        if self._require_session(state) is None:
            return
        range_text, accepted = QInputDialog.getText(
            self,
            "Split PDF",
            "Inclusive page ranges (for example 1-3,5). Leave blank to split each page:",
        )
        if not accepted:
            return
        ranges: tuple[PageRange, ...] | None
        try:
            ranges = parse_page_ranges(range_text) if range_text.strip() else None
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid page ranges", str(exc))
            return
        directory_text = QFileDialog.getExistingDirectory(self, "Choose Split Output Folder")
        if not directory_text:
            return
        directory = Path(directory_text).expanduser().resolve()
        document = state.document

        def report(results: object) -> None:
            outputs = cast(ToolResult, results).content["outputs"]
            self.statusBar().showMessage(f"Created {len(outputs)} split PDF files in {directory}")

        self._run_operation(
            "Split PDF",
            lambda: self._file_command(
                "doc_split",
                {
                    "source": document.operation_path,
                    "output_directory": directory,
                    "ranges": None
                    if ranges is None
                    else tuple({"first_page": item.first_page, "last_page": item.last_page} for item in ranges),
                },
                read_roots=document.approved_read_roots,
                write_roots=(directory,),
            ),
            state=state,
            on_success=report,
        )

    def extract_selected_pages(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        pane, state = active
        pages = self._selected_pages(state)
        if not pages:
            QMessageBox.information(self, "Select pages", "Select one or more page thumbnails to extract.")
            return
        path_text, _ = QFileDialog.getSaveFileName(
            self, "Save Extracted Pages", "extracted.pdf", "PDF documents (*.pdf)"
        )
        if not path_text:
            return
        destination = Path(path_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return
        document = state.document

        def open_result(result: object) -> None:
            destination = Path(cast(str, cast(ToolResult, result).content["destination"]))
            self.open_path(destination)

        self._run_operation(
            "Extract Pages",
            lambda: self._file_command(
                "page_extract",
                {
                    "source": document.operation_path,
                    "destination": destination,
                    "page_numbers": pages,
                    "overwrite": overwrite,
                },
                read_roots=document.approved_read_roots,
                write_roots=(destination.parent,),
            ),
            state=state,
            on_success=open_result,
        )

    def rotate_selected_pages(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        if self._require_session(state) is None:
            return
        pages = self._selected_pages(state)
        if not pages:
            QMessageBox.information(self, "Select pages", "Select one or more page thumbnails to rotate.")
            return
        degrees, accepted = QInputDialog.getInt(
            self, "Rotate Pages", "Clockwise rotation in degrees:", 90, -270, 270, 90
        )
        if not accepted:
            return
        if degrees == 0:
            return
        document_id = self._session_ids.get(id(state))
        if document_id is None or state.document.session is None:
            return
        session = state.document.session
        self._run_operation(
            "Rotate Pages",
            lambda: execute_desktop_command(
                self._session_executor,
                name="page_rotate",
                document_id=document_id,
                revision=session.revision,
                arguments={"page_numbers": list(pages), "degrees": degrees},
            ),
            state=state,
            mutates=True,
        )

    def delete_selected_pages(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        if self._require_session(state) is None:
            return
        pages = self._selected_pages(state)
        if not pages:
            QMessageBox.information(self, "Select pages", "Select one or more page thumbnails to delete.")
            return
        answer = QMessageBox.question(
            self,
            "Delete pages?",
            f"Delete {len(pages)} selected page(s) from the working copy?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        document_id = self._session_ids.get(id(state))
        if document_id is None or state.document.session is None:
            return
        session = state.document.session
        self._run_operation(
            "Delete Pages",
            lambda: execute_desktop_command(
                self._session_executor,
                name="page_delete",
                document_id=document_id,
                revision=session.revision,
                arguments={"page_numbers": list(pages)},
            ),
            state=state,
            mutates=True,
        )

    def reorder_pages(self, page_order: list[int] | tuple[int, ...]) -> None:
        pane = self._active_pane()
        if pane is None:
            return
        state = pane.state
        if self._require_session(state) is None:
            pane.rebuild_thumbnails()
            return
        if len(page_order) != state.document.info.page_count or set(page_order) != set(
            range(1, state.document.info.page_count + 1)
        ):
            pane.rebuild_thumbnails()
            QMessageBox.warning(self, "Invalid page order", "Reordering must include each page exactly once.")
            return
        order = tuple(page_order)
        document_id = self._session_ids.get(id(state))
        if document_id is None or state.document.session is None:
            return
        session = state.document.session
        self._run_operation(
            "Reorder Pages",
            lambda: execute_desktop_command(
                self._session_executor,
                name="page_move",
                document_id=document_id,
                revision=session.revision,
                arguments={"page_order": list(order)},
            ),
            state=state,
            mutates=True,
        )

    def reorder_pages_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        if self._require_session(state) is None:
            return
        default_order = ",".join(str(page) for page in range(1, state.document.info.page_count + 1))
        value, accepted = QInputDialog.getText(
            self, "Reorder Pages", "Enter every page number once in the new order:", text=default_order
        )
        if not accepted:
            return
        try:
            order = parse_page_numbers(value)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid page order", str(exc))
            return
        self.reorder_pages(order)

    def insert_blank_page_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        pane, state = active
        if self._require_session(state) is None:
            return
        position, accepted = QInputDialog.getInt(
            self,
            "Insert Blank Page",
            f"Insert before page (1–{state.document.info.page_count + 1}):",
            min(state.page, state.document.info.page_count + 1),
            1,
            state.document.info.page_count + 1,
        )
        if not accepted:
            return
        document_id = self._session_ids.get(id(state))
        session = state.document.session
        if document_id is None or session is None:
            return
        self._run_operation(
            "Insert Blank Page",
            lambda: execute_desktop_command(
                self._session_executor,
                name="page_insert_blank",
                document_id=document_id,
                revision=session.revision,
                arguments={"at": position},
            ),
            state=state,
            mutates=True,
        )

    def duplicate_pages_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        if self._require_session(state) is None:
            return
        value, accepted = QInputDialog.getText(
            self,
            "Duplicate Pages",
            "Pages to duplicate (comma-separated):",
            text=",".join(str(page) for page in self._selected_pages(state)),
        )
        if not accepted:
            return
        try:
            pages = parse_page_numbers(value)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid page selection", str(exc))
            return
        position, accepted = QInputDialog.getInt(
            self,
            "Duplicate Pages",
            f"Insert copies before page (1–{state.document.info.page_count + 1}):",
            state.page,
            1,
            state.document.info.page_count + 1,
        )
        if not accepted:
            return
        document_id = self._session_ids.get(id(state))
        session = state.document.session
        if document_id is None or session is None:
            return
        self._run_operation(
            "Duplicate Pages",
            lambda: execute_desktop_command(
                self._session_executor,
                name="page_duplicate",
                document_id=document_id,
                revision=session.revision,
                arguments={"page_numbers": list(pages), "at": position},
            ),
            state=state,
            mutates=True,
        )

    def undo_document(self) -> None:
        self._move_history(redo=False)

    def redo_document(self) -> None:
        self._move_history(redo=True)

    def _move_history(self, *, redo: bool) -> None:
        pane = self._active_pane()
        if pane is None or pane.state.document.session is None:
            return
        session = pane.state.document.session
        document_id = self._session_ids.get(id(pane.state))
        if document_id is None:
            return
        try:
            execute_desktop_command(
                self._session_executor,
                name="doc_redo" if redo else "doc_undo",
                document_id=document_id,
                revision=session.revision,
                arguments={},
            )
        except Exception as exc:
            self.statusBar().showMessage(str(exc))
            return
        self._refresh_document_view(pane.state, modified=True)

    def search_document(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        query = self.search_input.text()
        if not query.strip():
            return
        document = state.document
        case_sensitive = self.case_sensitive.isChecked()
        self.search_results.clear()

        def show_results(value: object) -> None:
            hits = cast(ToolResult, value).content["hits"]
            for hit in cast(list[dict[str, object]], hits):
                page_number = cast(int, hit["page_number"])
                item = QListWidgetItem(f"Page {page_number}: {hit['snippet']}")
                item.setData(Qt.ItemDataRole.UserRole, page_number)
                self.search_results.addItem(item)
            if self.search_results.count() == 0:
                self.statusBar().showMessage("No matching text found")

        self._run_operation(
            "Search Text",
            lambda: self._file_command(
                "text_find",
                {
                    "source": document.operation_path,
                    "query": query,
                    "case_sensitive": case_sensitive,
                    "password": getattr(document, "password", None),
                },
                read_roots=document.approved_read_roots,
            ),
            state=state,
            on_success=show_results,
        )

    def _open_search_result(self, item: QListWidgetItem) -> None:
        self.set_page(int(item.data(Qt.ItemDataRole.UserRole)))

    def export_document_text(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        destination_text, _ = QFileDialog.getSaveFileName(
            self, "Export Document Text", "document.txt", "Text files (*.txt)"
        )
        if not destination_text:
            return
        destination = Path(destination_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return
        document = state.document
        self._run_operation(
            "Export Text",
            lambda: self._file_command(
                "text_export",
                {
                    "source": document.operation_path,
                    "destination": destination,
                    "overwrite": overwrite,
                    "password": getattr(document, "password", None),
                },
                read_roots=document.approved_read_roots,
                write_roots=(destination.parent,),
            ),
            state=state,
            on_success=lambda result: self.statusBar().showMessage(f"Exported text to {destination}"),
        )

    def _export_images(self, pages: tuple[int, ...]) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        directory_text = QFileDialog.getExistingDirectory(self, "Choose Image Output Folder")
        if not directory_text:
            return
        directory = Path(directory_text).expanduser().resolve()
        formats = ("PNG", "JPEG")
        selected, accepted = QInputDialog.getItem(self, "Image Format", "Export as:", list(formats), 0, False)
        if not accepted:
            return
        image_format = ImageFormat.PNG if selected == "PNG" else ImageFormat.JPEG
        dpi, accepted = QInputDialog.getInt(
            self, "Image Resolution", "Resolution (DPI):", 150, MIN_EXPORT_DPI, MAX_EXPORT_DPI
        )
        if not accepted:
            return
        document = state.document
        password = getattr(document, "password", None)
        if document.info.is_encrypted and password is None:
            QMessageBox.warning(self, "Encrypted PDF", "This image export requires an authenticated PDF session.")
            return
        self._run_operation(
            "Export Images",
            lambda: self._file_command(
                "page_export_image",
                {
                    "source": document.operation_path,
                    "output_directory": directory,
                    "page_numbers": pages,
                    "image_format": image_format,
                    "dpi": dpi,
                    "password": password,
                },
                read_roots=document.approved_read_roots,
                write_roots=(directory,),
            ),
            state=state,
            on_success=lambda results: self.statusBar().showMessage(
                f"Exported {len(cast(ToolResult, results).content['outputs'])} image(s) to {directory}"
            ),
        )

    def export_current_image(self) -> None:
        if self._active_state is not None:
            self._export_images((self._active_state.page,))

    def export_selected_images(self) -> None:
        pages = self._selected_pages()
        if not pages:
            QMessageBox.information(self, "Select pages", "Select one or more page thumbnails to export as images.")
            return
        self._export_images(pages)

    def open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open PDF", "", "PDF documents (*.pdf)")
        if path:
            self.open_path(Path(path))

    def create_blank_document(self) -> None:
        size_name, accepted = QInputDialog.getItem(
            self, "New Blank PDF", "Page size:", ["Letter", "A4", "Legal", "Custom"], 0, False
        )
        if not accepted:
            return
        presets = {"Letter": (612.0, 792.0), "A4": (595.276, 841.89), "Legal": (612.0, 1008.0)}
        if size_name == "Custom":
            width, accepted = QInputDialog.getDouble(self, "Custom Page Size", "Width in points:", 612, 3, 14400, 2)
            if not accepted:
                return
            height, accepted = QInputDialog.getDouble(self, "Custom Page Size", "Height in points:", 792, 3, 14400, 2)
            if not accepted:
                return
        else:
            width, height = presets[size_name]
        orientation, accepted = QInputDialog.getItem(
            self, "Page Orientation", "Orientation:", ["Portrait", "Landscape"], 0, False
        )
        if not accepted:
            return
        if orientation == "Landscape":
            width, height = height, width
        pages, accepted = QInputDialog.getInt(self, "New Blank PDF", "Number of pages:", 1, 1, 10000)
        if not accepted:
            return
        path_text, _ = QFileDialog.getSaveFileName(self, "Create PDF", "Untitled.pdf", "PDF documents (*.pdf)")
        if not path_text:
            return
        destination = Path(path_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return

        def created(result: object) -> None:
            output = cast(OperationResult, result).destination
            self.open_path(output)

        self._run_operation(
            "Create Blank PDF",
            lambda: create_blank_pdf(
                destination, width, height, pages, approved_write_roots=(destination.parent,), overwrite=overwrite
            ),
            on_success=created,
        )

    def create_text_document(self) -> None:
        text, accepted = QInputDialog.getMultiLineText(self, "Create PDF from Text", "Text (Windows-1252):")
        if not accepted:
            return
        path_text, _ = QFileDialog.getSaveFileName(self, "Create PDF from Text", "Text.pdf", "PDF documents (*.pdf)")
        if not path_text:
            return
        destination = Path(path_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return
        parent = destination.parent

        def created(result: object) -> None:
            output = Path(cast(ToolResult, result).content["destination"])
            self.open_path(output)

        self._run_operation(
            "Create PDF from Text",
            lambda: execute_desktop_file_command(
                self._session_executor,
                name="doc_create_text",
                arguments={"destination": destination, "text": text, "overwrite": overwrite},
                approved_read_roots=(parent,),
                approved_write_roots=(parent,),
            ),
            on_success=created,
        )

    def create_image_document(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Create PDF from Images", "", "PNG/JPEG images (*.png *.jpg *.jpeg)"
        )
        if not paths:
            return
        path_text, _ = QFileDialog.getSaveFileName(
            self, "Create PDF from Images", "Images.pdf", "PDF documents (*.pdf)"
        )
        if not path_text:
            return
        destination = Path(path_text).expanduser().resolve()
        overwrite = self._overwrite_allowed(destination)
        if destination.exists() and not overwrite:
            return
        image_paths = tuple(Path(value).expanduser().resolve() for value in paths)
        read_roots = tuple({path.parent for path in image_paths})
        parent = destination.parent

        def created(result: object) -> None:
            output = Path(cast(ToolResult, result).content["destination"])
            self.open_path(output)

        self._run_operation(
            "Create PDF from Images",
            lambda: execute_desktop_file_command(
                self._session_executor,
                name="doc_create_images",
                arguments={"image_paths": image_paths, "destination": destination},
                approved_read_roots=read_roots,
                approved_write_roots=(parent,),
            ),
            on_success=created,
        )

    def add_text_to_page_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        if self._require_session(state) is None:
            return
        document_id = self._session_ids.get(id(state))
        session = state.document.session
        if document_id is None or session is None:
            return
        text, accepted = QInputDialog.getMultiLineText(self, "Add Text to Page", "Text (Windows-1252):")
        if not accepted or not text:
            return
        x, accepted = QInputDialog.getDouble(self, "Text Position", "X from left (points):", 72, 0, 14400, 1)
        if not accepted:
            return
        y, accepted = QInputDialog.getDouble(self, "Text Position", "Y from bottom (points):", 720, 0, 14400, 1)
        if not accepted:
            return
        size, accepted = QInputDialog.getDouble(self, "Text Style", "Helvetica font size (points):", 12, 1, 200, 1)
        if not accepted:
            return
        page = state.page
        revision = session.revision
        self._run_operation(
            "Add Text",
            lambda: execute_desktop_command(
                self._session_executor,
                name="text_add",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "text": text, "x": x, "y": y, "font_size": size},
            ),
            state=state,
            mutates=True,
        )

    def edit_added_text_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        session = self._require_session(state)
        document_id = self._session_ids.get(id(state))
        if session is None or document_id is None:
            return
        from technopdf.pdf.creation import list_added_text

        try:
            blocks = list_added_text(session.current_path, state.page)
        except Exception as exc:
            QMessageBox.warning(self, "Text selection unavailable", str(exc))
            return
        if not blocks:
            QMessageBox.information(
                self,
                "No editable added text",
                "This page has no text block created by TechnoPDF that can be edited safely.",
            )
            return
        labels = [f"{identifier[:8]} — {text[:80]}" for identifier, text in blocks]
        selected, accepted = QInputDialog.getItem(self, "Select Added Text", "Text block:", labels, 0, False)
        if not accepted:
            return
        text_id = blocks[labels.index(selected)][0]
        initial = next(text for identifier, text in blocks if identifier == text_id)
        text, accepted = QInputDialog.getMultiLineText(self, "Edit Added Text", "Text (Windows-1252):", initial)
        if not accepted or not text:
            return
        page = state.page
        revision = session.revision
        self._run_operation(
            "Edit Added Text",
            lambda: execute_desktop_command(
                self._session_executor,
                name="text_edit_added",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "text_id": text_id, "text": text},
            ),
            state=state,
            mutates=True,
        )

    def change_selected_text_size(self) -> None:
        size, accepted = QInputDialog.getDouble(self, "Text size", "Font size (points):", 12, 1, 200, 1)
        if accepted:
            self._selected_text_command("text_style_added", {"font_size": size})

    def delete_selected_text(self) -> None:
        if self._selected_added_text is None:
            self.statusBar().showMessage("Select app-added text first", 3500)
            return
        if (
            QMessageBox.question(self, "Delete added text", "Delete the selected text block?")
            == QMessageBox.StandardButton.Yes
        ):
            self._selected_text_command("text_delete_added", {})

    def _selected_text_command(self, name: str, arguments: dict[str, object]) -> None:
        pane = self._active_pane()
        selected = self._selected_added_text
        if pane is None or selected is None or selected[:2] != (id(pane.state), pane.state.page):
            self.statusBar().showMessage("Select app-added text first", 3500)
            return
        state = pane.state
        session = self._require_session(state)
        document_id = self._session_ids.get(id(state))
        if session is None or document_id is None:
            return
        page, revision, text_id = selected[1], session.revision, selected[2]
        self._run_operation(
            "Update selected text",
            lambda: execute_desktop_command(
                self._session_executor,
                name=name,
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "text_id": text_id, **arguments},
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

    def inspect_page_content_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        session = self._require_session(state)
        if session is None:
            return
        from technopdf.pdf.creation import inspect_page_content

        try:
            inventory = inspect_page_content(session.current_path, state.page)
        except Exception as exc:
            QMessageBox.warning(self, "Page content unavailable", str(exc))
            return
        rows = [
            f"{item.kind}: {item.text or item.resource_name or '(unnamed)'}"
            + (f" — {item.bounds!r} pt" if item.bounds is not None else " — geometry unavailable")
            + f"\n  Handle: {item.handle}; {item.limitation}"
            for item in inventory.objects
        ]
        summary = (
            f"Page {inventory.page_number}; revision {inventory.revision_fingerprint[:16]}…; "
            f"rotation {inventory.rotation_degrees}°; {len(inventory.objects)} observed object(s).\n\n"
            "Coordinates are unrotated PDF user space. Text bounds are approximate. This inventory is read-only.\n\n"
            + ("\n\n".join(rows) if rows else "No supported text runs or image draws were found.")
        )
        QMessageBox.information(self, "Page Content Inventory", summary)

    def add_image_to_page_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        if self._require_session(state) is None:
            return
        document_id = self._session_ids.get(id(state))
        session = state.document.session
        if document_id is None or session is None:
            return
        path_text, _ = QFileDialog.getOpenFileName(
            self, "Add Image to Current Page", "", "PNG/JPEG images (*.png *.jpg *.jpeg)"
        )
        if not path_text:
            return
        image_path = Path(path_text)
        if not image_path.is_file() or image_path.stat().st_size > MAX_IMAGE_INPUT_BYTES:
            QMessageBox.warning(self, "Image not supported", "Select a PNG/JPEG file smaller than 64 MiB.")
            return
        x, accepted = QInputDialog.getDouble(self, "Image Position", "X from left (points):", 72, 0, 14400, 1)
        if not accepted:
            return
        y, accepted = QInputDialog.getDouble(self, "Image Position", "Y from bottom (points):", 72, 0, 14400, 1)
        if not accepted:
            return
        width, accepted = QInputDialog.getDouble(
            self, "Image Size", "Width (points; height keeps image ratio):", 144, 1, 14400, 1
        )
        if not accepted:
            return

        page = state.page
        revision = session.revision

        def add_image() -> ToolResult:
            image_data = image_path.read_bytes()
            return execute_desktop_command(
                self._session_executor,
                name="image_add",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "image_data": image_data, "x": x, "y": y, "width": width},
            )

        self._run_operation("Add Image", add_image, state=state, mutates=True)

    def transform_added_image_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        session = self._require_session(state)
        if session is None:
            return
        document_id = self._session_ids.get(id(state))
        if document_id is None:
            return
        from technopdf.pdf.creation import inspect_page_content

        try:
            inventory = inspect_page_content(session.current_path, state.page)
            placements = [item for item in inventory.objects if item.kind == "image" and item.bounds is not None]
        except Exception as exc:
            QMessageBox.warning(self, "Image selection unavailable", str(exc))
            return
        if not placements:
            QMessageBox.information(self, "No selectable image", "This page has no image draw with supported geometry.")
            return
        selected = self._selected_image
        if selected is not None and selected[:2] == (id(state), state.page):
            item_handle = selected[2]
        else:
            labels = [f"{item.resource_name or 'Image'} — {item.bounds!r}" for item in placements]
            label, accepted = QInputDialog.getItem(self, "Select Image", "Image draw:", labels, 0, False)
            if not accepted:
                return
            item_handle = placements[labels.index(label)].handle
        placement = next(item for item in placements if item.handle == item_handle)
        assert placement.bounds is not None
        position: list[float] = []
        for label, initial in (
            ("X from left (points):", placement.bounds[0]),
            ("Y from bottom (points):", placement.bounds[1]),
            ("Width (points):", placement.bounds[2] - placement.bounds[0]),
            ("Height (points):", placement.bounds[3] - placement.bounds[1]),
        ):
            value, accepted = QInputDialog.getDouble(self, "Move/Resize Selected Image", label, initial, 0, 14400, 1)
            if not accepted:
                return
            position.append(value)
        x, y, width, height = position
        page = state.page
        revision = session.revision
        self._run_operation(
            "Move/Resize Selected Image",
            lambda: execute_desktop_command(
                self._session_executor,
                name="image_transform_selected",
                document_id=document_id,
                revision=revision,
                arguments={
                    "page_number": page,
                    "object_handle": item_handle,
                    "x": x,
                    "y": y,
                    "width": width,
                    "height": height,
                },
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

    def delete_selected_image(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        selected = self._selected_image
        if selected is None or selected[:2] != (id(state), state.page):
            QMessageBox.information(self, "Select an image", "Use Organize > Select Supported Image by Click first.")
            return
        session = self._require_session(state)
        if session is None:
            return
        document_id = self._session_ids.get(id(state))
        if document_id is None:
            return
        if (
            QMessageBox.question(
                self,
                "Delete Selected Image",
                "Delete this supported image draw from the current page?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        page = state.page
        revision = session.revision
        self._run_operation(
            "Delete Selected Image",
            lambda: execute_desktop_command(
                self._session_executor,
                name="image_delete_selected",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "object_handle": selected[2]},
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

    def rotate_selected_image_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        selected = self._selected_image
        if selected is None or selected[:2] != (id(state), state.page):
            QMessageBox.information(self, "Select an image", "Use Organize > Select Supported Image by Click first.")
            return
        session = self._require_session(state)
        document_id = self._session_ids.get(id(state))
        if session is None or document_id is None:
            return
        degrees, accepted = QInputDialog.getDouble(
            self,
            "Rotate Selected Image",
            "Clockwise degrees (from -360 to 360):",
            90,
            -360,
            360,
            1,
        )
        if not accepted:
            return
        page = state.page
        revision = session.revision
        self._run_operation(
            "Rotate Selected Image",
            lambda: execute_desktop_command(
                self._session_executor,
                name="image_rotate_selected",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "object_handle": selected[2], "degrees": degrees},
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

    def replace_selected_image_dialog(self) -> None:
        active = self._require_active_document()
        if active is None:
            return
        _pane, state = active
        selected = self._selected_image
        if selected is None or selected[:2] != (id(state), state.page):
            QMessageBox.information(self, "Select an image", "Use Organize > Select Supported Image by Click first.")
            return
        session = self._require_session(state)
        document_id = self._session_ids.get(id(state))
        if session is None or document_id is None:
            return
        path_text, _ = QFileDialog.getOpenFileName(
            self, "Replace Selected Image", "", "PNG/JPEG images (*.png *.jpg *.jpeg)"
        )
        if not path_text:
            return
        image_path = Path(path_text)
        try:
            if not image_path.is_file() or image_path.stat().st_size > MAX_IMAGE_INPUT_BYTES:
                QMessageBox.warning(self, "Image not supported", "Select a PNG/JPEG file smaller than 64 MiB.")
                return
            image_data = image_path.read_bytes()
        except OSError as exc:
            QMessageBox.warning(self, "Image unavailable", f"The selected image could not be read: {exc}")
            return
        page = state.page
        revision = session.revision
        self._run_operation(
            "Replace Selected Image",
            lambda: execute_desktop_command(
                self._session_executor,
                name="image_replace_selected",
                document_id=document_id,
                revision=revision,
                arguments={"page_number": page, "object_handle": selected[2], "image_data": image_data},
            ),
            state=state,
            on_success=lambda _result: self._clear_selected_added_image(),
            mutates=True,
        )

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
        self._sync_document_tabs()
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
                self._sync_document_tabs()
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
            self._sync_document_tabs()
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
        session = getattr(state.document, "session", None)
        if session is not None:
            self._session_ids[id(state)] = self._session_manager.attach(session)
        pane = _DocumentPane(self, state)
        self._documents[id(pane)] = state
        self._panes[id(pane)] = pane
        self.tabs.addTab(pane, path.name)
        self._sync_document_tabs()
        self.tabs.setCurrentWidget(pane)
        pane.show_page(1)
        self.statusBar().showMessage(f"Opened {path}")

    def _active_pane(self) -> _DocumentPane | None:
        widget = self.tabs.currentWidget()
        return self._panes.get(id(widget)) if widget else None

    def _activate_tab(self, _index: int) -> None:
        tab_index = self.tabs.currentIndex()
        self.document_tabs.blockSignals(True)
        if tab_index >= 0 and tab_index < self.document_tabs.count():
            self.document_tabs.setCurrentIndex(tab_index)
        self.document_tabs.blockSignals(False)
        pane = self._active_pane()
        self._active_state = pane.state if pane else None
        if pane:
            self.layout_mode.blockSignals(True)
            self.layout_mode.setCurrentIndex(pane.state.layout_mode)
            self.layout_mode.blockSignals(False)
            self.cover_checkbox.blockSignals(True)
            self.cover_checkbox.setChecked(pane.state.cover_page)
            self.cover_checkbox.blockSignals(False)
            pane._update_indicator()
            self.zoom_label.setText(f"{round(pane.state.zoom * 100)}%")
            pane.show_page(pane.state.page)
            self._refresh_inspector()
        else:
            self.page_label.setText("Page 0 / 0")
            self.page_spin.setValue(1)
            self.page_spin.setMaximum(1)
            self.zoom_label.setText("100%")
            self._refresh_inspector()

    def _page(self) -> int:
        return self._active_state.page if self._active_state else 1

    def set_page(self, page: int) -> None:
        pane = self._active_pane()
        if pane and 1 <= page <= pane.state.document.info.page_count:
            pane.show_page(page)
            self._refresh_inspector()

    def step_page(self, direction: int) -> None:
        pane = self._active_pane()
        if pane is None:
            return
        if pane.state.layout_mode == 2 and pane.page_rects:
            first, last = min(pane.page_rects), max(pane.page_rects)
            target = last + 1 if direction > 0 else first - 1
        else:
            target = pane.state.page + direction
        self.set_page(target)

    def zoom_by(self, factor: float) -> None:
        pane = self._active_pane()
        if pane:
            pane.state.zoom = min(8.0, max(0.1, pane.state.zoom * factor))
            self.zoom_label.setText(f"{round(pane.state.zoom * 100)}%")
            pane.show_page(pane.state.page)
            self._refresh_inspector()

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
            if pane.state.layout_mode in (2, 3):
                sx = (viewport.width() - 44) / (width * 2)
            pane.state.zoom = min(sx, sy) if not width_only else sx
            pane.state.zoom = min(8.0, max(0.1, pane.state.zoom))
            self.zoom_label.setText(f"{round(pane.state.zoom * 100)}%")
            pane.show_page(pane.state.page)
            self._refresh_inspector()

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
        if not thumbnail and state.layout_mode:
            pane = self._active_pane()
            if pane is None or pane.state is not state or pane.page_requests.get(page) != request:
                return
            pane.page_requests.pop(page, None)
            canvas = pane.visible_canvases.get(page)
            if canvas is None:
                return
            if error:
                canvas.setText("Could not render page")
                return
            image = QImage()
            if not image.loadFromData(data):
                return
            pixmap = QPixmap.fromImage(image)
            key = (page, round(state.zoom * 100))
            state.cache[key] = pixmap
            state.cache.move_to_end(key)
            while len(state.cache) > 8:
                state.cache.popitem(last=False)
            canvas.setPixmap(pixmap)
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
        state = self._documents.get(id(pane))
        if state is not None and id(state) in self._busy_documents:
            self.statusBar().showMessage("Wait for the document operation to finish before closing it")
            return
        if state is not None and state.is_dirty:
            choice = QMessageBox(self)
            choice.setWindowTitle("Unsaved PDF changes")
            choice.setText("This tab has changes in its working copy.")
            choice.setInformativeText("Save a copy before closing?")
            save_button = choice.addButton("Save As…", QMessageBox.ButtonRole.AcceptRole)
            discard_button = choice.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
            choice.addButton(QMessageBox.StandardButton.Cancel)
            choice.exec()
            if choice.clickedButton() is save_button:
                self.save_as(state, lambda: self.close_tab(self.tabs.indexOf(cast(QWidget, pane))))
                return
            if choice.clickedButton() is not discard_button:
                return
        state = self._documents.pop(id(pane), None)
        self._panes.pop(id(pane), None)
        if state:
            state.generation = -1  # invalidate queued results
            for request, (candidate, _page, _thumb) in list(self._pending.items()):
                if candidate is state:
                    self._pending.pop(request, None)
                    self._jobs.pop(request, None)
            document_id = self._session_ids.pop(id(state), None)
            if isinstance(state.document, _RendererDocument):
                # Close PDFium's handle before session cleanup removes its working revision.
                # Windows keeps open files locked, so the reverse order can fail tab close.
                state.document.renderer.close()
            if document_id is not None:
                self._session_manager.close(document_id)
                if isinstance(state.document, _RendererDocument):
                    state.document.session = None
            state.document.close()
        self.tabs.removeTab(index)
        self._sync_document_tabs()
        if pane is not None:
            pane.deleteLater()

    def _apply_theme(self, dark: bool) -> None:
        palette = DARK if dark else LIGHT
        radius = LAYOUT["control_radius_px"]
        self.setStyleSheet(
            f"QMainWindow,QWidget {{ background: {palette['window']}; color: {palette['text']}; }}"
            f"QMenuBar,QMenu,QToolBar,QDockWidget::title {{ background: {palette['toolbar']}; "
            f"color: {palette['text']}; }}"
            "QToolBar { spacing: 4px; border: 0; padding: 3px 6px; }"
            f"QStatusBar {{ border-top: 1px solid {palette['border']}; }} QStatusBar::item {{ border: 0; }}"
            "QTabWidget::pane { border: 0; } "
            f"QTabBar::tab {{ background: {palette['toolbar']}; padding: 5px 10px; min-width: 72px; }}"
            f"QTabBar::tab:selected {{ background: {palette['panel']}; border-bottom: 2px solid {palette['accent']}; }}"
            f"QPushButton {{ background: {palette['panel']}; border: 1px solid {palette['border']}; "
            f"border-radius: {radius}px; padding: 5px; }}"
            f"QToolButton {{ background: transparent; border: 0; border-radius: {radius}px; padding: 3px; }}"
            f"QToolButton:hover,QPushButton:hover {{ background: {palette['hover']}; }}"
            f"QPushButton:checked {{ background: {palette['selected']}; }}"
            f"QListWidget,QScrollArea {{ background: {palette['panel']}; border: 0; }}"
        )
        canvas_style = f"background: {palette['canvas']}; color: {palette['text']};"
        color = palette["text"]
        for control, icon_name, accessible_name in (
            (self.tool_select_text, "select_text", "Select text"),
            (self.tool_select_image, "select_image", "Select image"),
            (self.add_text_button, "add_text", "Add text"),
            (self.add_image_button, "add_image", "Add image"),
            (self.properties_button, "properties", "Properties"),
            (self.pages_button, "pages", "Pages"),
            (self.fit_button, "fit_page", "Fit page"),
        ):
            control.setText("")
            control.setAccessibleName(accessible_name)
            control.setIcon(svg_icon(icon_name, color))
        for pane in self._panes.values():
            pane.page_label.setStyleSheet(canvas_style)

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
        dirty = [state for state in self._documents.values() if state.is_dirty]
        if dirty:
            if any(id(state) in self._busy_documents for state in dirty):
                self.statusBar().showMessage("Wait for document operations to finish before closing")
                event.ignore()
                return
            choice = QMessageBox(self)
            choice.setWindowTitle("Unsaved PDF changes")
            choice.setText("One or more tabs have changes in their working copies.")
            choice.setInformativeText("Save a copy before closing the application?")
            save_button = choice.addButton("Save As…", QMessageBox.ButtonRole.AcceptRole)
            discard_button = choice.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
            choice.addButton(QMessageBox.StandardButton.Cancel)
            choice.exec()
            if choice.clickedButton() is save_button:

                def close_after_save() -> None:
                    self.close()

                self.save_as(dirty[0], close_after_save)
                event.ignore()
                return
            if choice.clickedButton() is not discard_button:
                event.ignore()
                return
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
