"""Karanlık (Obsidyen) ve Aydınlık mod dinamik QSS + QPalette tema motoru."""
from PySide6.QtGui import QColor, QPalette

DARK_COLORS = {
    "bg": "#0F1115",
    "chrome": "#131720",
    "panel": "#161A22",
    "panel_hover": "#1D2330",
    "input": "#11151D",
    "pressed": "#252D3D",
    "border": "rgba(255, 255, 255, 0.09)",
    "border_strong": "rgba(255, 255, 255, 0.16)",
    "text": "#E2E8F0",
    "heading": "#F8FAFC",
    "hint": "#94A3B8",
    "muted_text": "#475569",
    "accent": "#2563EB",
    "accent_hover": "#3B82F6",
    "accent_pressed": "#1D4ED8",
    "accent_soft": "rgba(37, 99, 235, 0.16)",
    "accent_soft_border": "rgba(59, 130, 246, 0.34)",
    "badge_text": "#93C5FD",
    "drop_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #161A22, stop:1 #111622)",
    "drop_border": "rgba(59, 130, 246, 0.38)",
    "drop_active_bg": "rgba(37, 99, 235, 0.14)",
    "drop_active_border": "#22D3EE",
    "pill_bg": "rgba(15, 17, 21, 0.95)",
    "canvas_bg": "#090A0F",
    "danger_bg": "rgba(239, 68, 68, 0.12)",
    "danger_hover": "rgba(239, 68, 68, 0.22)",
    "danger_border": "rgba(239, 68, 68, 0.28)",
    "danger_text": "#FCA5A5",
    "hover_tint": "rgba(255, 255, 255, 0.05)",
    "kbd_bg": "rgba(255, 255, 255, 0.06)",
    "scroll_handle": "rgba(148, 163, 184, 0.28)",
    "scroll_handle_hover": "rgba(148, 163, 184, 0.45)",
    "tooltip_bg": "#1E2434",
    "progress_bg": "rgba(255, 255, 255, 0.06)",
    "icon": "#CBD5E1",
    "icon_muted": "#94A3B8",
    "icon_tool": "#E2E8F0",
}

LIGHT_COLORS = {
    "bg": "#F6F8FA",
    "chrome": "#FFFFFF",
    "panel": "#FFFFFF",
    "panel_hover": "#EEF2F6",
    "input": "#FFFFFF",
    "pressed": "#E2E8F0",
    "border": "#D0D7DE",
    "border_strong": "#B6C2CE",
    "text": "#1F2328",
    "heading": "#1F2328",
    "hint": "#57606A",
    "muted_text": "#8C959F",
    "accent": "#2563EB",
    "accent_hover": "#1D4ED8",
    "accent_pressed": "#1E40AF",
    "accent_soft": "rgba(37, 99, 235, 0.11)",
    "accent_soft_border": "rgba(37, 99, 235, 0.30)",
    "badge_text": "#1D4ED8",
    "drop_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFFFFF, stop:1 #EFF4FA)",
    "drop_border": "rgba(37, 99, 235, 0.36)",
    "drop_active_bg": "rgba(37, 99, 235, 0.10)",
    "drop_active_border": "#2563EB",
    "pill_bg": "rgba(255, 255, 255, 0.96)",
    "canvas_bg": "#E6EBF1",
    "danger_bg": "rgba(220, 38, 38, 0.08)",
    "danger_hover": "rgba(220, 38, 38, 0.16)",
    "danger_border": "rgba(220, 38, 38, 0.28)",
    "danger_text": "#B91C1C",
    "hover_tint": "rgba(15, 23, 42, 0.05)",
    "kbd_bg": "#F0F3F6",
    "scroll_handle": "rgba(87, 96, 106, 0.30)",
    "scroll_handle_hover": "rgba(87, 96, 106, 0.50)",
    "tooltip_bg": "#FFFFFF",
    "progress_bg": "rgba(15, 23, 42, 0.08)",
    "icon": "#1F2328",
    "icon_muted": "#57606A",
    "icon_tool": "#1F2328",
}

THEMES = {"dark": DARK_COLORS, "light": LIGHT_COLORS}
_current_theme = "dark"


def get_theme() -> str:
    return _current_theme


def get_palette_tokens(theme_name: str | None = None) -> dict:
    name = theme_name or _current_theme
    return THEMES.get(name, DARK_COLORS)


def build_stylesheet(theme_name: str = "dark") -> str:
    c = get_palette_tokens(theme_name)
    return f"""
* {{
    font-family: 'Segoe UI';
    font-size: 10pt;
    color: {c['text']};
}}
QWidget#windowFrame {{
    background: {c['bg']};
    border: 1px solid {c['border']};
}}
QMainWindow, QWidget#surface, QStackedWidget {{
    background: {c['bg']};
}}
QFrame#titleBar {{
    background: {c['chrome']};
    border: none;
    border-bottom: 1px solid {c['border']};
}}
QFrame#updateBanner {{
    background: {c['accent_soft']};
    border: none;
    border-bottom: 1px solid {c['accent_soft_border']};
}}
QFrame#rail {{
    background: {c['chrome']};
    border: none;
    border-right: 1px solid {c['border']};
}}
QFrame#panel, QFrame#bentoCard {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 14px;
}}
QFrame#dropCard {{
    background: {c['drop_grad']};
    border: 1px dashed {c['drop_border']};
    border-radius: 16px;
}}
QFrame#dropCard[dragActive="true"] {{
    background: {c['drop_active_bg']};
    border: 1.5px solid {c['drop_active_border']};
}}
QFrame#floatingPill {{
    background: {c['pill_bg']};
    border: 1px solid {c['border_strong']};
    border-radius: 22px;
}}
QFrame#drawPropBar {{
    background: {c['pill_bg']};
    border: 1px solid {c['border_strong']};
    border-radius: 14px;
}}
QPushButton#swatchBtn {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 9pt;
    color: {c['text']};
}}
QPushButton#swatchBtn:hover {{
    background: {c['panel_hover']};
}}
QPushButton#swatchBtn:checked {{
    background: {c['accent']};
    border-color: {c['accent']};
    color: #FFFFFF;
}}
QFrame#pillDivider {{
    background: {c['border']};
    max-width: 1px;
    min-width: 1px;
    margin: 6px 2px;
}}
QFrame#toastCard {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 12px;
}}
QFrame#toastCard[level="success"] {{
    border-left: 3px solid #06B6D4;
}}
QFrame#toastCard[level="warning"] {{
    border-left: 3px solid #F59E0B;
}}
QFrame#toastCard[level="error"] {{
    border-left: 3px solid #EF4444;
}}
QFrame#toastCard[level="info"] {{
    border-left: 3px solid {c['accent']};
}}
QDialog#paletteDialog {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 14px;
}}
QLabel {{
    background: transparent;
}}
QLabel#title {{
    font-size: 20pt;
    font-weight: 600;
    color: {c['heading']};
}}
QLabel#heroTitle {{
    font-size: 24pt;
    font-weight: 700;
    color: {c['heading']};
}}
QLabel#brand {{
    font-size: 12pt;
    font-weight: 700;
    color: {c['heading']};
}}
QLabel#heading {{
    font-size: 11.5pt;
    font-weight: 600;
    color: {c['heading']};
}}
QLabel#hint {{
    color: {c['hint']};
    font-size: 9.5pt;
}}
QLabel#badge {{
    background: {c['accent_soft']};
    color: {c['badge_text']};
    border: 1px solid {c['accent_soft_border']};
    border-radius: 8px;
    padding: 3px 9px;
    font-size: 9pt;
    font-weight: 600;
}}
QLabel#kbd {{
    background: {c['kbd_bg']};
    color: {c['hint']};
    border: 1px solid {c['border']};
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 8.5pt;
}}
QPushButton, QToolButton {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 7px 13px;
    color: {c['text']};
}}
QPushButton:hover, QToolButton:hover {{
    background: {c['panel_hover']};
    border-color: {c['border_strong']};
}}
QPushButton:pressed, QToolButton:pressed {{
    background: {c['pressed']};
}}
QPushButton:focus, QToolButton:focus, QComboBox:focus, QTextEdit:focus, QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus {{
    border: 1px solid {c['accent']};
}}
QPushButton#primary {{
    background: {c['accent']};
    color: #FFFFFF;
    font-weight: 600;
    border: 1px solid {c['accent']};
}}
QPushButton#primary:hover {{
    background: {c['accent_hover']};
    border-color: {c['accent_hover']};
}}
QPushButton#primary:pressed {{
    background: {c['accent_pressed']};
}}
QPushButton#optionBtn {{
    background: {c['input']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 10px 16px;
    color: {c['text']};
    font-weight: 500;
}}
QPushButton#optionBtn:hover {{
    background: {c['panel_hover']};
    border-color: {c['border_strong']};
}}
QPushButton#optionBtn:checked {{
    background: {c['accent']};
    border-color: {c['accent']};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton#danger {{
    background: {c['danger_bg']};
    color: {c['danger_text']};
    border: 1px solid {c['danger_border']};
}}
QPushButton#danger:hover {{
    background: {c['danger_hover']};
}}
QPushButton:disabled, QToolButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled {{
    color: {c['muted_text']};
    background: {c['hover_tint']};
    border-color: {c['border']};
}}
QPushButton#searchTrigger {{
    background: {c['input']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 4px 10px;
    color: {c['hint']};
    text-align: left;
}}
QPushButton#searchTrigger:hover {{
    background: {c['panel_hover']};
    border-color: {c['accent']};
}}
QPushButton#winBtn, QPushButton#winCloseBtn {{
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 4px;
}}
QPushButton#winBtn:hover {{
    background: {c['hover_tint']};
}}
QPushButton#winCloseBtn:hover {{
    background: #DC2626;
}}
QPushButton#nav {{
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 9px;
    padding: 9px 10px;
    color: {c['hint']};
    font-weight: 500;
}}
QPushButton#nav:hover {{
    background: {c['hover_tint']};
    color: {c['text']};
}}
QPushButton#nav:checked {{
    background: {c['accent_soft']};
    border: 1px solid {c['accent_soft_border']};
    border-left: 3px solid {c['accent']};
    color: {c['heading']};
    font-weight: 600;
}}
QPushButton#bentoCard {{
    text-align: left;
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 14px;
    padding: 0px;
}}
QPushButton#bentoCard:hover, QPushButton#bentoCard:focus {{
    background: {c['panel_hover']};
    border-color: {c['accent']};
}}
QToolButton#pillTool {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 15px;
    padding: 5px 9px;
    color: {c['text']};
}}
QToolButton#pillTool:hover {{
    background: {c['hover_tint']};
}}
QToolButton#pillTool:checked {{
    background: {c['accent']};
    border-color: {c['accent']};
    color: #FFFFFF;
}}
QListWidget, QGraphicsView, QTextEdit, QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit {{
    background: {c['input']};
    border: 1px solid {c['border']};
    border-radius: 9px;
    padding: 6px;
    color: {c['text']};
    selection-background-color: {c['accent_soft']};
}}
QGraphicsView#pdfCanvas {{
    background: {c['canvas_bg']};
    border: 1px solid {c['border']};
    border-radius: 14px;
}}
QListWidget::item {{
    padding: 6px;
    border-radius: 7px;
}}
QListWidget::item:hover {{
    background: {c['hover_tint']};
}}
QListWidget::item:selected {{
    background: {c['accent_soft']};
    border: 1px solid {c['accent_soft_border']};
}}
QComboBox QAbstractItemView {{
    background: {c['panel']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    selection-background-color: {c['accent_soft']};
}}
QComboBox {{
    padding: 6px 10px;
    min-width: 80px;
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    width: 8px;
    background: transparent;
}}
QScrollBar::handle:vertical {{
    background: {c['scroll_handle']};
    min-height: 28px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['scroll_handle_hover']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    height: 8px;
    background: transparent;
}}
QScrollBar::handle:horizontal {{
    background: {c['scroll_handle']};
    min-width: 28px;
    border-radius: 4px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QToolTip {{
    color: {c['heading']};
    background: {c['tooltip_bg']};
    border: 1px solid {c['border_strong']};
    border-radius: 6px;
    padding: 5px 8px;
}}
QProgressBar {{
    border: 0;
    background: {c['progress_bg']};
    max-height: 5px;
    border-radius: 2px;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accent']}, stop:1 #22D3EE);
    border-radius: 2px;
}}
QMenu {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 10px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 14px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {c['accent_soft']};
}}
QSplitter::handle {{
    background: {c['border']};
    width: 1px;
}}
"""


def build_qpalette(theme_name: str = "dark") -> QPalette:
    c = get_palette_tokens(theme_name)
    palette = QPalette()
    for role, color in (
        (QPalette.Window, c["bg"]),
        (QPalette.WindowText, c["text"]),
        (QPalette.Base, c["input"]),
        (QPalette.AlternateBase, c["panel"]),
        (QPalette.Text, c["text"]),
        (QPalette.Button, c["panel"]),
        (QPalette.ButtonText, c["text"]),
        (QPalette.Highlight, c["accent"]),
        (QPalette.HighlightedText, "#FFFFFF"),
    ):
        palette.setColor(role, QColor(color))
    return palette


def apply_theme(app, theme_name: str = "dark") -> str:
    global _current_theme
    name = theme_name if theme_name in THEMES else "dark"
    _current_theme = name
    if app is not None:
        app.setPalette(build_qpalette(name))
        app.setStyleSheet(build_stylesheet(name))
    return name
