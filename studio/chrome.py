"""Özel pencere başlık çubuğu, komut paleti, toast bildirimleri ve son işlemler."""
from datetime import datetime
import json
import os
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QParallelAnimationGroup,
                            QPoint, QPropertyAnimation, QSize, Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QFrame, QGraphicsDropShadowEffect,
                               QGraphicsOpacityEffect, QHBoxLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

from .design import APP_NAME, label, logo_pixmap, svg_icon
from .i18n import tr
from .theme import get_palette_tokens, get_theme


class RecentStore:
    def __init__(self, path=None):
        if path is None:
            base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Sayfa"
            path = base / "recent.json"
        self.path = Path(path)

    def load(self):
        try:
            if self.path.is_file():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data[:8]
        except Exception:
            pass
        return []

    def add(self, path, action, kind="file"):
        target = Path(path)
        entry = {
            "name": target.name or str(target),
            "path": str(target),
            "action": action,
            "kind": kind,
            "timestamp": datetime.now().strftime("%H:%M"),
        }
        items = [item for item in self.load() if item.get("path") != entry["path"]]
        items.insert(0, entry)
        items = items[:8]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        return items


class TitleBar(QFrame):
    open_palette = Signal()
    open_about = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.window_ref = window
        self._drag_offset = None
        self.setObjectName("titleBar")
        self.setFixedHeight(44)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 8, 0)
        row.setSpacing(10)

        logo = label("")
        logo.setPixmap(logo_pixmap(22))
        row.addWidget(logo)
        row.addWidget(label(APP_NAME, "brand"))
        row.addStretch(1)

        self.search_button = QPushButton()
        self.search_button.setObjectName("searchTrigger")
        self.search_button.setCursor(Qt.PointingHandCursor)
        self.search_button.setFixedSize(330, 30)
        self.search_button.setAccessibleName("Hızlı komut paletini aç")
        self.search_button.clicked.connect(self.open_palette.emit)

        search_layout = QHBoxLayout(self.search_button)
        search_layout.setContentsMargins(10, 0, 8, 0)
        search_layout.setSpacing(8)
        self.search_icon = label("")
        search_layout.addWidget(self.search_icon)
        self.search_label = label(tr("search_placeholder"), "hint")
        search_layout.addWidget(self.search_label, 1)
        search_layout.addWidget(label("Ctrl+K", "kbd"))
        row.addWidget(self.search_button)

        row.addStretch(1)

        self.min_btn = QPushButton()
        self.min_btn.setObjectName("winBtn")
        self.min_btn.setFixedSize(34, 30)
        self.min_btn.setCursor(Qt.PointingHandCursor)
        self.min_btn.clicked.connect(window.showMinimized)

        self.max_btn = QPushButton()
        self.max_btn.setObjectName("winBtn")
        self.max_btn.setFixedSize(34, 30)
        self.max_btn.setCursor(Qt.PointingHandCursor)
        self.max_btn.clicked.connect(self.toggle_maximize)

        self.close_btn = QPushButton()
        self.close_btn.setObjectName("winCloseBtn")
        self.close_btn.setFixedSize(34, 30)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(window.close)

        self.about_btn = QPushButton()
        self.about_btn.setObjectName("winBtn")
        self.about_btn.setFixedSize(32, 30)
        self.about_btn.setCursor(Qt.PointingHandCursor)
        self.about_btn.clicked.connect(self.open_about.emit)

        row.addWidget(self.about_btn)
        row.addWidget(self.min_btn)
        row.addWidget(self.max_btn)
        row.addWidget(self.close_btn)
        self.retranslate_ui()
        self.apply_theme()

    def retranslate_ui(self):
        self.search_button.setAccessibleName(tr("search_accessible"))
        self.search_label.setText(tr("search_placeholder"))
        self.about_btn.setToolTip(tr("about"))
        self.about_btn.setAccessibleName(tr("about"))
        self.min_btn.setToolTip(tr("minimize"))
        self.min_btn.setAccessibleName(tr("minimize"))
        self.max_btn.setAccessibleName(tr("maximize_accessible"))
        self.close_btn.setToolTip(tr("close"))
        self.close_btn.setAccessibleName(tr("close"))
        self.sync_maximized()

    def apply_theme(self, theme_name=None):
        tokens = get_palette_tokens(theme_name)
        self.search_icon.setPixmap(svg_icon("search", tokens["icon_muted"], 14).pixmap(14, 14))
        self.about_btn.setIcon(svg_icon("info", tokens["icon_muted"], 15))
        self.min_btn.setIcon(svg_icon("minimize", tokens["icon"], 15))
        self.close_btn.setIcon(svg_icon("close", tokens["icon"], 15))
        self.sync_maximized()

    def toggle_maximize(self):
        if self.window_ref.isMaximized():
            self.window_ref.showNormal()
        else:
            self.window_ref.showMaximized()
        self.sync_maximized()

    def sync_maximized(self):
        maximized = self.window_ref.isMaximized()
        tokens = get_palette_tokens()
        self.max_btn.setIcon(svg_icon("restore" if maximized else "maximize", tokens["icon"], 14))
        self.max_btn.setToolTip(tr("restore") if maximized else tr("maximize"))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self.window_ref.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - self.window_ref.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            if self.window_ref.isMaximized():
                self.window_ref.showNormal()
                self.sync_maximized()
            self.window_ref.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class ToastCard(QFrame):
    closed = Signal(object)

    def __init__(self, message, level="info", parent=None):
        super().__init__(parent)
        self.setObjectName("toastCard")
        self.setProperty("level", level)
        self.setMinimumWidth(280)
        self.setMaximumWidth(400)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 140))
        self.setGraphicsEffect(shadow)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 11, 10, 11)
        row.setSpacing(10)

        colors = {"info": "#818CF8", "success": "#22D3EE", "warning": "#F59E0B", "error": "#EF4444"}
        icons = {"info": "info", "success": "check", "warning": "warning", "error": "error"}
        badge = label("")
        badge.setPixmap(svg_icon(icons.get(level, "info"), colors.get(level, "#818CF8"), 17).pixmap(17, 17))
        row.addWidget(badge, 0, Qt.AlignTop)

        text = label(message, "", True)
        row.addWidget(text, 1)

        tokens = get_palette_tokens()
        dismiss = QPushButton()
        dismiss.setObjectName("winBtn")
        dismiss.setFixedSize(24, 24)
        dismiss.setCursor(Qt.PointingHandCursor)
        dismiss.setIcon(svg_icon("close", tokens["icon_muted"], 13))
        dismiss.clicked.connect(lambda: self.closed.emit(self))
        row.addWidget(dismiss, 0, Qt.AlignTop)

        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.opacity_effect.setOpacity(0.0)
        # Keep drop shadow on container or fade directly via windowOpacity fallback;
        # use opacity effect directly so nested rendering stays crisp.
        self.setGraphicsEffect(self.opacity_effect)
        self.adjustSize()


class ToastManager(QObject):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.cards = []
        self._animations = []

    def show(self, message, level="info", duration=None):
        if duration is None:
            duration = 5000 if level in ("warning", "error") else 3500
        card = ToastCard(message, level, self.host)
        card.closed.connect(self.dismiss)
        self.cards.append(card)
        while len(self.cards) > 4:
            self.dismiss(self.cards[0])
        card.show()
        self.reposition()

        target = card.pos()
        start = QPoint(target.x(), target.y() + 14)
        card.move(start)

        group = QParallelAnimationGroup(card)
        fade = QPropertyAnimation(card.opacity_effect, b"opacity", group)
        fade.setDuration(220)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)

        slide = QPropertyAnimation(card, b"pos", group)
        slide.setDuration(220)
        slide.setStartValue(start)
        slide.setEndValue(target)
        slide.setEasingCurve(QEasingCurve.OutCubic)

        group.addAnimation(fade)
        group.addAnimation(slide)
        group.start()
        self._animations.append(group)
        group.finished.connect(lambda g=group: self._animations.remove(g) if g in self._animations else None)

        QTimer.singleShot(duration, lambda c=card: self.dismiss(c))
        return card

    def dismiss(self, card):
        if card not in self.cards:
            return
        self.cards.remove(card)
        fade = QPropertyAnimation(card.opacity_effect, b"opacity", card)
        fade.setDuration(180)
        fade.setStartValue(card.opacity_effect.opacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        fade.finished.connect(card.deleteLater)
        fade.start()
        self._animations.append(fade)
        fade.finished.connect(lambda f=fade: self._animations.remove(f) if f in self._animations else None)
        self.reposition()

    def reposition(self):
        margin = 20
        y = self.host.height() - margin
        for card in reversed(self.cards):
            card.adjustSize()
            w = max(280, min(400, card.sizeHint().width()))
            h = card.sizeHint().height()
            card.resize(w, h)
            y -= h
            card.move(max(margin, self.host.width() - w - margin), max(54, y))
            y -= 10


class CommandPalette(QDialog):
    def __init__(self, commands, parent=None):
        super().__init__(parent)
        self.setObjectName("paletteDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setFixedWidth(560)
        self._all = commands
        self._chosen = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)

        tokens = get_palette_tokens()
        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        icon = label("")
        icon.setPixmap(svg_icon("search", tokens["accent"], 16).pixmap(16, 16))
        search_row.addWidget(icon)
        self.input = QLineEdit()
        self.input.setPlaceholderText(tr("palette_placeholder"))
        self.input.setAccessibleName(tr("palette_accessible"))
        self.input.textChanged.connect(self.populate)
        self.input.installEventFilter(self)
        search_row.addWidget(self.input, 1)
        search_row.addWidget(label("ESC", "kbd"))
        outer.addLayout(search_row)

        self.results = QListWidget()
        self.results.setMinimumHeight(240)
        self.results.setMaximumHeight(340)
        self.results.setIconSize(QSize(17, 17))
        self.results.itemActivated.connect(self.accept_item)
        outer.addWidget(self.results)

        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.reject)
        self.populate("")
        self.input.setFocus()

    def populate(self, query):
        needle = query.strip().lower()
        self.results.clear()
        for entry in self._all:
            haystack = f"{entry['title']} {entry.get('subtitle', '')} {entry.get('keywords', '')}".lower()
            if needle and needle not in haystack:
                continue
            subtitle = entry.get("subtitle", "")
            text = f"{entry['title']}   ·   {subtitle}" if subtitle else entry["title"]
            item = QListWidgetItem(svg_icon(entry.get("icon", "arrow"), get_palette_tokens()["accent"], 16), text)
            item.setData(Qt.UserRole, entry)
            item.setSizeHint(QSize(0, 38))
            self.results.addItem(item)
        if self.results.count():
            self.results.setCurrentRow(0)

    def eventFilter(self, obj, event):
        if obj is self.input and event.type() == QEvent.KeyPress:
            key = event.key()
            if key == Qt.Key_Down and self.results.count():
                self.results.setCurrentRow(min(self.results.count() - 1, self.results.currentRow() + 1))
                return True
            if key == Qt.Key_Up and self.results.count():
                self.results.setCurrentRow(max(0, self.results.currentRow() - 1))
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                current = self.results.currentItem()
                if current is not None:
                    self.accept_item(current)
                return True
        return super().eventFilter(obj, event)

    def accept_item(self, item):
        self._chosen = item.data(Qt.UserRole)
        self.accept()

    def execute(self):
        if self.exec() == QDialog.Accepted and self._chosen:
            self._chosen["callback"]()
            return True
        return False
