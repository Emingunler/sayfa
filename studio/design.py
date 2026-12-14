"""Obsidyen/Aydınlık tema uyumlu SVG ikon motoru ve paylaşılan arayüz bileşenleri."""
from functools import lru_cache
from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QLabel, QPushButton, QToolButton, QVBoxLayout

from .i18n import tr
from .theme import build_stylesheet, get_palette_tokens

APP_NAME = "Sayfa"
SYMBOLS = ["home", "convert", "edit", "merge", "settings"]
COLORS = {"convert": "#22D3EE", "edit": "#818CF8", "merge": "#34D399"}


def nav_labels():
    return [
        tr("nav_home"),
        tr("nav_convert"),
        tr("nav_edit"),
        tr("nav_merge"),
        tr("nav_settings"),
    ]


LABELS = nav_labels()
DESCRIPTIONS = [
    tr("desc_convert"),
    tr("desc_edit"),
    tr("desc_merge"),
]

_SVG_PATHS = {
    "logo": '<rect x="2.5" y="2.5" width="19" height="19" rx="5" fill="#14151A" stroke="rgba(255,255,255,0.16)" stroke-width="1.2"/><rect x="6" y="4.8" width="9.5" height="12.2" rx="1.6" fill="#2A3142" stroke="none"/><rect x="8.2" y="6.8" width="9.5" height="12.2" rx="1.6" fill="#F8FAFC" stroke="none"/><path d="m14 14.5 6 2.2-2.2 1-1 2.2Z" fill="#3B82F6" stroke="#14151A" stroke-width="0.9"/>',
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h4.8v-5.5h3.4V20h4.8V9.5"/>',
    "convert": '<path d="M4 8h15l-3.5-3.5"/><path d="M20 16H5l3.5 3.5"/>',
    "edit": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "merge": '<path d="m12 3 9 4.5-9 4.5-9-4.5Z"/><path d="m3 12 9 4.5 9-4.5"/><path d="m3 16.5 9 4.5 9-4.5"/>',
    "rail": '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    "minimize": '<path d="M6 12h12"/>',
    "maximize": '<rect x="5.5" y="5.5" width="13" height="13" rx="2"/>',
    "restore": '<rect x="5" y="8" width="10.5" height="10.5" rx="1.5"/><path d="M8.5 8V6a1.5 1.5 0 0 1 1.5-1.5h8A1.5 1.5 0 0 1 19.5 6v8a1.5 1.5 0 0 1-1.5 1.5h-2"/>',
    "close": '<path d="m6.5 6.5 11 11"/><path d="m17.5 6.5-11 11"/>',
    "upload": '<path d="M12 16V4"/><path d="m7.5 8.5 4.5-4.5 4.5 4.5"/><path d="M4 16v2.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V16"/>',
    "file": '<path d="M14 2.5H7a2 2 0 0 0-2 2v15a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7.5Z"/><path d="M14 2.5v5h5"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    "trash": '<path d="M4 6h16"/><path d="M9.5 6V4h5v2"/><path d="M6.5 6l1 13.5a1.5 1.5 0 0 0 1.5 1.5h6a1.5 1.5 0 0 0 1.5-1.5L17.5 6"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7"/>',
    "cursor": '<path d="m5 4 6 16 2.5-5.5L19 12Z"/>',
    "text_edit": '<path d="M4 7V5h12v2"/><path d="M10 5v14"/><path d="M7 19h6"/><path d="m15 16 4.5-4.5 1.5 1.5L16.5 17.5H15Z"/>',
    "text_add": '<path d="M4 7V5h11v2"/><path d="M9.5 5v14"/><path d="M6.5 19h6"/><path d="M18 11v6"/><path d="M15 14h6"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="8.5" cy="9" r="1.4"/><path d="m4 17 5-4.5 3.5 3 3.5-4L21 16"/>',
    "line": '<circle cx="5.5" cy="18.5" r="1.7"/><circle cx="18.5" cy="5.5" r="1.7"/><path d="M6.8 17.2 17.2 6.8"/>',
    "rect": '<rect x="4" y="5" width="16" height="14" rx="1.8"/>',
    "arrow_draw": '<path d="M5 19 19 5"/><path d="M11 5h8v8"/>',
    "clean_region": '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8"/><path d="M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8"/><path d="M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16"/><path d="M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><path d="M8.5 15.5 15.5 8.5"/><path d="M8.5 8.5 15.5 15.5"/>',
    "eraser": '<path d="m7 20 11-11a2.1 2.1 0 0 0 0-3l-3-3a2.1 2.1 0 0 0-3 0L3 12a2.1 2.1 0 0 0 0 3l4 5Z"/><path d="m11 6 7 7"/><path d="M7 20h13"/>',
    "highlight": '<path d="m9 11-6 6v3h9l3-3"/><path d="m22 12-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "redo": '<path d="m15 14 5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    "zoom_in": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/><path d="M11 8v6"/><path d="M8 11h6"/>',
    "zoom_out": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/><path d="M8 11h6"/>',
    "fit": '<path d="M4 9V4h5"/><path d="M20 9V4h-5"/><path d="M4 15v5h5"/><path d="M20 15v5h-5"/>',
    "rotate": '<path d="M20 5v5h-5"/><path d="M19.5 10A7.5 7.5 0 1 0 18 16.8"/>',
    "arrow_up": '<path d="M12 19V5"/><path d="m6 11 6-6 6 6"/>',
    "arrow_down": '<path d="M12 5v14"/><path d="m6 13 6 6 6-6"/>',
    "arrow": '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
    "save": '<path d="M17 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/><path d="M7 3v5h8V3"/><path d="M7 21v-7h10v7"/>',
    "watermark": '<path d="M12 3 4 9l8 6 8-6-8-6Z"/><path d="m4 15 8 6 8-6"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v4.8l3.2 1.9"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5"/><circle cx="12" cy="8" r=".8" fill="{c}" stroke="none"/>',
    "warning": '<path d="M12 3.5 21 19.5H3Z"/><path d="M12 10v4.5"/><circle cx="12" cy="17" r=".8" fill="{c}" stroke="none"/>',
    "error": '<circle cx="12" cy="12" r="8.5"/><path d="m9 9 6 6"/><path d="m15 9-6 6"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/>',
    "moon": '<path d="M20.5 14.5A8.5 8.5 0 1 1 9.5 3.5a7 7 0 0 0 11 11Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/>',
    "download": '<path d="M12 4v11"/><path d="m7.5 10.5 4.5 4.5 4.5-4.5"/><path d="M4 17.5V19a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-1.5"/>',
    "refresh": '<path d="M21 12a9 9 0 0 0-15.5-6.3L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 15.5 6.3L21 16"/><path d="M16 16h5v5"/>',
}

STYLE = build_stylesheet("dark")


def default_downloads_dir() -> Path:
    return Path.home() / "Downloads"


def unique_numbered_path(directory: Path, filename: str) -> Path:
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    candidate = target_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 1
    while True:
        numbered = target_dir / f"{stem} ({counter}){suffix}"
        if not numbered.exists():
            return numbered
        counter += 1


def asset_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / "assets" / name


@lru_cache(maxsize=32)
def logo_pixmap(size=32):
    path = asset_path("logo.png")
    if path.is_file():
        pm = QPixmap(str(path))
        if not pm.isNull():
            scaled = pm.scaled(size * 2, size * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(2)
            return scaled
    return svg_icon("logo", "#3B82F6", size).pixmap(size, size)


@lru_cache(maxsize=256)
def svg_icon(name, color="#CBD5E1", size=18):
    body = _SVG_PATHS.get(name, _SVG_PATHS["file"]).format(c=color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.85" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    renderer.render(painter)
    painter.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def glyph(name, color="#CBD5E1", size=18):
    return svg_icon(name, color, size)


def label(text, role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, role="", icon_name=None, icon_color=None):
    widget = QPushButton(text.replace("&", "&&"))
    widget.setObjectName(role)
    widget.setCursor(Qt.PointingHandCursor)
    if icon_name:
        tokens = get_palette_tokens()
        color = "#FFFFFF" if role == "primary" else (icon_color or tokens["icon"])
        widget.setProperty("_icon_name", icon_name)
        widget.setProperty("_icon_size", 16)
        widget.setProperty("_icon_fixed", icon_color is not None or role == "primary")
        widget.setProperty("_icon_color", color)
        widget.setIcon(svg_icon(icon_name, color, 16))
        widget.setIconSize(QSize(16, 16))
    widget.clicked.connect(callback)
    return widget


def tool_button(icon_name, tooltip, callback, checkable=False, role="pillTool"):
    widget = QToolButton()
    widget.setObjectName(role)
    widget.setToolTip(tooltip)
    widget.setAccessibleName(tooltip)
    widget.setCheckable(checkable)
    widget.setCursor(Qt.PointingHandCursor)
    tokens = get_palette_tokens()
    widget.setProperty("_icon_name", icon_name)
    widget.setProperty("_icon_size", 17)
    widget.setProperty("_icon_fixed", False)
    widget.setIcon(svg_icon(icon_name, tokens["icon_tool"], 17))
    widget.setIconSize(QSize(17, 17))
    widget.setFixedSize(32, 32)
    widget.clicked.connect(callback)
    return widget


def refresh_widget_icons(root, theme_name=None):
    tokens = get_palette_tokens(theme_name)
    for btn in root.findChildren(QAbstractButton):
        icon_name = btn.property("_icon_name")
        if not icon_name:
            continue
        if btn.property("_icon_fixed"):
            continue
        size = int(btn.property("_icon_size") or 16)
        color = tokens["icon_tool"] if isinstance(btn, QToolButton) else tokens["icon"]
        btn.setIcon(svg_icon(icon_name, color, size))


def page_layout(page, title, subtitle):
    page.setObjectName("surface")
    layout = QVBoxLayout(page)
    layout.setContentsMargins(26, 20, 26, 20)
    layout.setSpacing(12)
    title_lbl = label(title, "title")
    subtitle_lbl = label(subtitle, "hint", True)
    page._page_title_label = title_lbl
    page._page_subtitle_label = subtitle_lbl
    layout.addWidget(title_lbl)
    layout.addWidget(subtitle_lbl)
    layout.addSpacing(4)
    return layout
