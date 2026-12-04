"""Licensed Lucide SVG icons rendered for native Qt controls.

Asset bytes and their licence are retained in ``assets/icons``. The source
revision and SHA-256 digests are recorded in that directory's provenance file.
Only the in-memory SVG copy has its ``currentColor`` replaced for a theme.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Final

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ASSET_ROOT: Final = Path(__file__).with_name("assets") / "icons"

ACTION_ICONS: Final = MappingProxyType(
    {
        "select_text": "text-select",
        "select_image": "square-dashed-mouse-pointer",
        "add_text": "type",
        "add_image": "image-plus",
        "properties": "settings-2",
        "pages": "files",
        "fit_page": "maximize",
        "fullscreen": "maximize",
        "exit_fullscreen": "minimize",
        "two_page": "columns-2",
        "continuous": "rows-3",
        "single_page": "book-open",
        "open": "file-input",
        "create": "file-plus-2",
        "delete": "trash-2",
        "replace": "replace",
        "inspector": "panel-right",
        "thumbnails": "panel-left",
    }
)

ICON_NAMES: Final = frozenset(ACTION_ICONS.values())


@lru_cache(maxsize=128)
def svg_icon(name: str, color: str = "#d8dbe2", size: int = 20) -> QIcon:
    """Return an icon with 1x, 2x and 3x pixmaps for Qt DPI selection.

    ``name`` is an approved asset stem or an ``ACTION_ICONS`` key. Call on the
    Qt GUI thread after constructing QApplication. Unknown assets and invalid
    colours/sizes fail explicitly rather than rendering a missing icon.
    """
    asset = ACTION_ICONS.get(name, name)
    if asset not in ICON_NAMES:
        raise ValueError(f"unknown native icon: {name}")
    if not 12 <= size <= 64:
        raise ValueError("icon size must be between 12 and 64 logical pixels")
    parsed_color = QColor(color)
    if not parsed_color.isValid():
        raise ValueError("icon color must be a valid Qt color")
    data = (_ASSET_ROOT / f"{asset}.svg").read_bytes()
    themed = data.replace(b"currentColor", parsed_color.name().encode("ascii"))
    renderer = QSvgRenderer(QByteArray(themed))
    if not renderer.isValid():
        raise ValueError(f"invalid native icon asset: {asset}")
    icon = QIcon()
    for ratio in (1, 2, 3):
        pixmap = QPixmap(size * ratio, size * ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        pixmap.setDevicePixelRatio(ratio)
        icon.addPixmap(pixmap)
    return icon
