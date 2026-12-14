"""Obsidyen tema, SVG ikon motoru ve paylaşılan arayüz bileşenleri."""
from functools import lru_cache
from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QPushButton, QToolButton, QVBoxLayout

APP_NAME = "Sayfa"
LABELS = ["Ana Sayfa", "Evrensel Dönüştürücü", "PDF Düzenle", "PDF Birleştir & Sırala"]
SYMBOLS = ["home", "convert", "edit", "merge"]
COLORS = {"convert": "#22D3EE", "edit": "#818CF8", "merge": "#34D399"}
DESCRIPTIONS = [
    "Belgeleri, görselleri, tabloları ve medyayı tek tıkla dönüştürün.",
    "Metinleri düzenleyin, fotoğraf ve çizim ekleyin veya kaldırın.",
    "PDF ve görselleri sürükleyip sıralayarak tek belgede birleştirin.",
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
}

STYLE = """
* {
    font-family: 'Segoe UI';
    font-size: 10pt;
    color: #E2E8F0;
}
QWidget#windowFrame {
    background: #0B0D12;
    border: 1px solid rgba(255, 255, 255, 0.08);
}
QMainWindow, QWidget#surface, QStackedWidget {
    background: #0B0D12;
}
QFrame#titleBar {
    background: #0F121A;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}
QFrame#rail {
    background: #0F121A;
    border: none;
    border-right: 1px solid rgba(255, 255, 255, 0.08);
}
QFrame#panel, QFrame#bentoCard {
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
}
QFrame#dropCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #151924, stop:1 #111625);
    border: 1px dashed rgba(129, 140, 248, 0.35);
    border-radius: 16px;
}
QFrame#dropCard[dragActive="true"] {
    background: rgba(99, 102, 241, 0.14);
    border: 1.5px solid #22D3EE;
}
QFrame#floatingPill {
    background: rgba(15, 18, 26, 0.94);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 22px;
}
QFrame#drawPropBar {
    background: rgba(15, 18, 26, 0.96);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 14px;
}
QPushButton#swatchBtn {
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 9pt;
    color: #E2E8F0;
}
QPushButton#swatchBtn:hover {
    background: #1C2130;
    border-color: rgba(255, 255, 255, 0.25);
}
QFrame#pillDivider {
    background: rgba(255, 255, 255, 0.10);
    max-width: 1px;
    min-width: 1px;
    margin: 6px 2px;
}
QFrame#toastCard {
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 12px;
}
QFrame#toastCard[level="success"] {
    border-left: 3px solid #22D3EE;
}
QFrame#toastCard[level="warning"] {
    border-left: 3px solid #F59E0B;
}
QFrame#toastCard[level="error"] {
    border-left: 3px solid #EF4444;
}
QFrame#toastCard[level="info"] {
    border-left: 3px solid #6366F1;
}
QDialog#paletteDialog {
    background: #111520;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 14px;
}
QLabel {
    background: transparent;
}
QLabel#title {
    font-size: 20pt;
    font-weight: 600;
    color: #F8FAFC;
}
QLabel#heroTitle {
    font-size: 24pt;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#brand {
    font-size: 12pt;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#heading {
    font-size: 11.5pt;
    font-weight: 600;
    color: #F1F5F9;
}
QLabel#hint {
    color: #94A3B8;
    font-size: 9.5pt;
}
QLabel#badge {
    background: rgba(99, 102, 241, 0.15);
    color: #A5B4FC;
    border: 1px solid rgba(99, 102, 241, 0.28);
    border-radius: 8px;
    padding: 3px 9px;
    font-size: 9pt;
    font-weight: 600;
}
QLabel#kbd {
    background: rgba(255, 255, 255, 0.06);
    color: #94A3B8;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 8.5pt;
}
QPushButton, QToolButton {
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 9px;
    padding: 7px 13px;
    color: #E2E8F0;
}
QPushButton:hover, QToolButton:hover {
    background: #1C2130;
    border-color: rgba(255, 255, 255, 0.18);
}
QPushButton:pressed, QToolButton:pressed {
    background: #232A3C;
}
QPushButton:focus, QToolButton:focus, QComboBox:focus, QTextEdit:focus, QLineEdit:focus, QDoubleSpinBox:focus {
    border: 1px solid #818CF8;
}
QPushButton#primary {
    background: #6366F1;
    color: #FFFFFF;
    font-weight: 600;
    border: 1px solid #6366F1;
}
QPushButton#primary:hover {
    background: #818CF8;
    border-color: #818CF8;
}
QPushButton#primary:pressed {
    background: #4F46E5;
}
QPushButton#danger {
    background: rgba(239, 68, 68, 0.12);
    color: #FCA5A5;
    border: 1px solid rgba(239, 68, 68, 0.28);
}
QPushButton#danger:hover {
    background: rgba(239, 68, 68, 0.22);
    border-color: rgba(239, 68, 68, 0.48);
}
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled {
    color: #475569;
    background: rgba(255, 255, 255, 0.03);
    border-color: rgba(255, 255, 255, 0.05);
}
QPushButton#searchTrigger {
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 9px;
    padding: 4px 10px;
    color: #94A3B8;
    text-align: left;
}
QPushButton#searchTrigger:hover {
    background: #191E2C;
    border-color: rgba(99, 102, 241, 0.55);
}
QPushButton#winBtn, QPushButton#winCloseBtn {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 4px;
}
QPushButton#winBtn:hover {
    background: rgba(255, 255, 255, 0.08);
}
QPushButton#winCloseBtn:hover {
    background: #DC2626;
}
QPushButton#nav {
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 9px;
    padding: 9px 10px;
    color: #94A3B8;
    font-weight: 500;
}
QPushButton#nav:hover {
    background: rgba(255, 255, 255, 0.04);
    color: #E2E8F0;
}
QPushButton#nav:checked {
    background: rgba(99, 102, 241, 0.14);
    border: 1px solid rgba(99, 102, 241, 0.20);
    border-left: 3px solid #6366F1;
    color: #F8FAFC;
    font-weight: 600;
}
QPushButton#bentoCard {
    text-align: left;
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 0px;
}
QPushButton#bentoCard:hover, QPushButton#bentoCard:focus {
    background: #1A2030;
    border-color: rgba(129, 140, 248, 0.45);
}
QToolButton#pillTool {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 15px;
    padding: 5px 9px;
    color: #CBD5E1;
}
QToolButton#pillTool:hover {
    background: rgba(255, 255, 255, 0.08);
}
QToolButton#pillTool:checked {
    background: #6366F1;
    border-color: #818CF8;
    color: #FFFFFF;
}
QListWidget, QGraphicsView, QTextEdit, QComboBox, QDoubleSpinBox, QLineEdit {
    background: #111520;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 9px;
    padding: 6px;
    selection-background-color: rgba(99, 102, 241, 0.35);
}
QListWidget::item {
    padding: 6px;
    border-radius: 7px;
}
QListWidget::item:hover {
    background: rgba(255, 255, 255, 0.04);
}
QListWidget::item:selected {
    background: rgba(99, 102, 241, 0.18);
    border: 1px solid rgba(99, 102, 241, 0.35);
}
QComboBox QAbstractItemView {
    background: #151924;
    color: #E2E8F0;
    border: 1px solid rgba(255, 255, 255, 0.12);
    selection-background-color: rgba(99, 102, 241, 0.30);
}
QComboBox {
    padding: 6px 10px;
    min-width: 80px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    width: 8px;
    background: transparent;
}
QScrollBar::handle:vertical {
    background: rgba(148, 163, 184, 0.28);
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(148, 163, 184, 0.45);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    height: 8px;
    background: transparent;
}
QScrollBar::handle:horizontal {
    background: rgba(148, 163, 184, 0.28);
    min-width: 28px;
    border-radius: 4px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QToolTip {
    color: #F8FAFC;
    background: #1E2434;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 6px;
    padding: 5px 8px;
}
QProgressBar {
    border: 0;
    background: rgba(255, 255, 255, 0.06);
    max-height: 5px;
    border-radius: 2px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366F1, stop:1 #22D3EE);
    border-radius: 2px;
}
QMenu {
    background: #151924;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 14px;
    border-radius: 6px;
}
QMenu::item:selected {
    background: rgba(99, 102, 241, 0.25);
}
QSplitter::handle {
    background: rgba(255, 255, 255, 0.06);
    width: 1px;
}
"""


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


def button(text, callback, role="", icon_name=None, icon_color="#CBD5E1"):
    widget = QPushButton(text.replace("&", "&&"))
    widget.setObjectName(role)
    widget.setCursor(Qt.PointingHandCursor)
    if icon_name:
        widget.setIcon(svg_icon(icon_name, "#FFFFFF" if role == "primary" else icon_color, 16))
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
    widget.setIcon(svg_icon(icon_name, "#E2E8F0", 17))
    widget.setIconSize(QSize(17, 17))
    widget.setFixedSize(32, 32)
    widget.clicked.connect(callback)
    return widget


def page_layout(page, title, subtitle):
    page.setObjectName("surface")
    layout = QVBoxLayout(page)
    layout.setContentsMargins(26, 20, 26, 20)
    layout.setSpacing(12)
    layout.addWidget(label(title, "title"))
    layout.addWidget(label(subtitle, "hint", True))
    layout.addSpacing(4)
    return layout
