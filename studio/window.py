"""Ana pencere, çerçevesiz özel başlık, Bento Grid ana sayfa ve animasyonlu yan menü."""
from pathlib import Path
import sys

from PySide6.QtCore import (QEasingCurve, QEvent, QLocale, QParallelAnimationGroup,
                            QPropertyAnimation, QSize, Qt, QUrl, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QKeySequence,
                           QPalette, QShortcut)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QListWidget, QListWidgetItem,
                               QMainWindow, QPushButton, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from .chrome import CommandPalette, RecentStore, TitleBar, ToastManager
from .design import (APP_NAME, COLORS, DESCRIPTIONS, LABELS, STYLE, SYMBOLS,
                     asset_path, button, label, logo_pixmap, svg_icon)
from .editor import Editor
from .files import FilesPage, dropped_paths
from .work import JobThread

ICON = asset_path("app.ico")


class SmartDropCard(QFrame):
    files_dropped = Signal(list)

    def __init__(self, choose_callback):
        super().__init__()
        self.choose_callback = choose_callback
        self.setObjectName("dropCard")
        self.setProperty("dragActive", False)
        self.setAcceptDrops(True)
        self.setMinimumHeight(210)

        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(12)
        box.setAlignment(Qt.AlignCenter)

        ico = label("")
        ico.setAlignment(Qt.AlignCenter)
        ico.setPixmap(svg_icon("upload", "#22D3EE", 38).pixmap(38, 38))
        box.addWidget(ico)

        title = label("Akıllı Sürükle & Bırak", "heading")
        title.setAlignment(Qt.AlignCenter)
        box.addWidget(title)

        hint = label(
            "PDF bırakırsanız doğrudan PDF Düzenle açılır; diğer dosyalarda Evrensel Dönüştürücü başlar.",
            "hint",
            True,
        )
        hint.setAlignment(Qt.AlignCenter)
        box.addWidget(hint)

        self.pick_button = button("Dosya Seç", self.choose_callback, "primary", icon_name="plus")
        box.addWidget(self.pick_button, 0, Qt.AlignHCenter)

    def _set_drag(self, active):
        if self.property("dragActive") != active:
            self.setProperty("dragActive", active)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragEnterEvent(self, event):
        if dropped_paths(event):
            self._set_drag(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._set_drag(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drag(False)
        paths = dropped_paths(event)
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()


class Home(QWidget):
    smart_dropped = Signal(list)
    recent_activated = Signal(dict)

    def __init__(self, navigate, smart_choose):
        super().__init__()
        self.setObjectName("surface")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 26, 32, 24)
        outer.setSpacing(18)

        hero = QHBoxLayout()
        hero.setSpacing(14)
        logo = label("")
        logo.setPixmap(logo_pixmap(44))
        hero.addWidget(logo)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(label(APP_NAME, "heroTitle"))
        title_col.addWidget(label("Belgeler, görseller, tablolar ve PDF düzenleme için tek çalışma alanı.", "hint", True))
        hero.addLayout(title_col, 1)
        outer.addLayout(hero)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)

        self.drop_card = SmartDropCard(smart_choose)
        self.drop_card.files_dropped.connect(self.smart_dropped.emit)
        grid.addWidget(self.drop_card, 0, 0, 3, 1)

        cards = [
            (2, "edit", "PDF Düzenle", DESCRIPTIONS[1]),
            (1, "convert", "Evrensel Dönüştürücü", DESCRIPTIONS[0]),
            (3, "merge", "PDF Birleştir & Sırala", DESCRIPTIONS[2]),
        ]
        self.quick_buttons = {}
        for row_idx, (target_index, key, title_text, desc_text) in enumerate(cards):
            tile = QPushButton()
            tile.setObjectName("bentoCard")
            tile.setCursor(Qt.PointingHandCursor)
            tile.setAccessibleName(title_text)
            tile.setMinimumHeight(88)
            tile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            tile.clicked.connect(lambda checked=False, n=target_index: navigate(n))

            inner = QHBoxLayout(tile)
            inner.setContentsMargins(16, 14, 16, 14)
            inner.setSpacing(14)

            pic = label("")
            pic.setPixmap(svg_icon(key, COLORS[key], 22).pixmap(22, 22))
            pic.setFixedSize(40, 40)
            pic.setAlignment(Qt.AlignCenter)
            tone = {"convert": "rgba(34, 211, 238, 0.14)", "edit": "rgba(129, 140, 248, 0.16)", "merge": "rgba(52, 211, 153, 0.14)"}[key]
            pic.setStyleSheet(f"background: {tone}; border-radius: 10px;")
            inner.addWidget(pic)

            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(label(title_text, "heading"))
            texts.addWidget(label(desc_text, "hint", True))
            inner.addLayout(texts, 1)

            arrow = label("")
            arrow.setPixmap(svg_icon("arrow", "#64748B", 16).pixmap(16, 16))
            inner.addWidget(arrow)

            grid.addWidget(tile, row_idx, 1)
            self.quick_buttons[target_index] = tile

        grid.setColumnStretch(0, 6)
        grid.setColumnStretch(1, 5)
        outer.addLayout(grid)

        recent_card = QFrame()
        recent_card.setObjectName("bentoCard")
        recent_box = QVBoxLayout(recent_card)
        recent_box.setContentsMargins(16, 14, 16, 14)
        recent_box.setSpacing(8)
        recent_header = QHBoxLayout()
        clock_icon = label("")
        clock_icon.setPixmap(svg_icon("clock", "#94A3B8", 16).pixmap(16, 16))
        recent_header.addWidget(clock_icon)
        recent_header.addWidget(label("Son İşlemler", "heading"))
        recent_header.addStretch()
        recent_box.addLayout(recent_header)

        self.recent_empty = label("Henüz kayıtlı işlem yok. Bir dosya düzenlediğinizde veya dönüştürdüğünüzde burada görünür.", "hint", True)
        recent_box.addWidget(self.recent_empty)

        self.recent_list = QListWidget()
        self.recent_list.setMaximumHeight(160)
        self.recent_list.setIconSize(QSize(16, 16))
        self.recent_list.itemActivated.connect(self._emit_recent)
        self.recent_list.itemClicked.connect(self._emit_recent)
        recent_box.addWidget(self.recent_list)
        outer.addWidget(recent_card, 1)

    def _emit_recent(self, item):
        entry = item.data(Qt.UserRole)
        if isinstance(entry, dict):
            self.recent_activated.emit(entry)

    def set_recents(self, entries):
        self.recent_list.clear()
        self.recent_empty.setVisible(not entries)
        self.recent_list.setVisible(bool(entries))
        for entry in entries:
            name = entry.get("name", "")
            action = entry.get("action", "")
            stamp = entry.get("timestamp", "")
            text = f"{name}   ·   {action}" + (f"   ({stamp})" if stamp else "")
            item = QListWidgetItem(svg_icon("file", "#A5B4FC", 16), text)
            item.setData(Qt.UserRole, entry)
            item.setToolTip(entry.get("path", ""))
            item.setSizeHint(QSize(0, 34))
            self.recent_list.addItem(item)


class Window(QMainWindow):
    def __init__(self, recent_store=None):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(ICON)))
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint)
        self.setMinimumSize(900, 580)
        self.resize(1260, 790)

        self.recents = recent_store or RecentStore()
        self._rail_anim = None

        frame = QWidget()
        frame.setObjectName("windowFrame")
        self.frame = frame
        self.setCentralWidget(frame)

        shell = QVBoxLayout(frame)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        self.title_bar = TitleBar(self)
        self.title_bar.open_palette.connect(self.open_palette)
        self.title_bar.open_about.connect(self.open_about)
        shell.addWidget(self.title_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        shell.addLayout(body, 1)

        self.rail = QFrame()
        self.rail.setObjectName("rail")
        body.addWidget(self.rail)

        nav = QVBoxLayout(self.rail)
        nav.setContentsMargins(10, 14, 10, 14)
        nav.setSpacing(6)

        self.brand = label("Çalışma Alanı", "hint")
        self.toggle = button("", self.collapse)
        self.toggle.setIcon(svg_icon("rail", "#CBD5E1", 17))
        self.toggle.setAccessibleName("Yan menüyü daralt veya genişlet")
        self.toggle.setToolTip("Yan menüyü daralt veya genişlet (Ctrl+B)")
        self.toggle.setFixedSize(34, 32)
        self.toggle.setStyleSheet("padding: 3px;")
        brandrow = QHBoxLayout()
        brandrow.addWidget(self.brand, 1)
        brandrow.addWidget(self.toggle)
        nav.addLayout(brandrow)
        nav.addSpacing(8)

        self.buttons = []
        for index, name in enumerate(LABELS):
            item = button(name, lambda checked=False, n=index: self.navigate(n), "nav")
            item.setCheckable(True)
            item.setAccessibleName(name)
            item.setToolTip(name)
            item.setIcon(svg_icon(SYMBOLS[index], "#CBD5E1", 18))
            item.setIconSize(QSize(18, 18))
            nav.addWidget(item)
            self.buttons.append(item)
        nav.addStretch()

        self.toast = ToastManager(frame)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)

        self.home = Home(self.navigate, self.choose_smart)
        self.home.smart_dropped.connect(self.handle_smart_drop)
        self.home.recent_activated.connect(self.open_recent)
        self.convert = FilesPage(notify=self.notify)
        self.editor = Editor(notify=self.notify)
        self.merge = FilesPage(True, notify=self.notify)

        self.convert.completed.connect(self.record_outputs)
        self.merge.completed.connect(self.record_outputs)
        self.editor.saved.connect(self.record_editor_save)

        for page in (self.home, self.convert, self.editor, self.merge):
            self.stack.addWidget(page)

        self.expanded = True
        self.rail.setMinimumWidth(224)
        self.rail.setMaximumWidth(224)
        self.navigate(0)
        self.home.set_recents(self.recents.load())

        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.open_palette)
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self.collapse)
        QShortcut(QKeySequence.Save, self, activated=self.save_current)
        QShortcut(QKeySequence.Open, self, activated=self.open_current)

        frame.installEventFilter(self)

    def notify(self, message, level="info"):
        self.toast.show(message, level)

    def record_outputs(self, outputs, kind):
        action = "PDF Birleştirildi" if kind == "merge" else "Dönüştürüldü"
        entries = self.recents.load()
        for out in outputs[:3]:
            entries = self.recents.add(out, action, kind)
        self.home.set_recents(entries)

    def record_editor_save(self, path):
        entries = self.recents.add(path, "PDF Düzenlendi", "pdf")
        self.home.set_recents(entries)

    def open_recent(self, entry):
        target = Path(entry.get("path", ""))
        if target.is_file() and target.suffix.lower() == ".pdf" and entry.get("kind") == "pdf":
            self.navigate(2)
            self.editor.load(str(target))
        elif target.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target if target.is_dir() else target.parent)))
        else:
            self.notify(f"Dosya artık konumunda bulunamıyor: {target.name}", "warning")

    def choose_smart(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Dosya Seç", "", "Tüm dosyalar (*)")
        if paths:
            self.handle_smart_drop(paths)

    def handle_smart_drop(self, paths):
        valid = [str(Path(p)) for p in paths if Path(p).is_file()]
        if not valid:
            self.notify("Geçerli bir dosya bulunamadı.", "warning")
            return
        if len(valid) == 1 and Path(valid[0]).suffix.lower() == ".pdf":
            self.navigate(2)
            self.editor.load(valid[0])
        else:
            self.navigate(1)
            self.convert.add_files(valid)

    def build_palette_commands(self):
        commands = [
            {"title": "Ana Sayfa", "subtitle": "Bento çalışma alanı", "icon": "home",
             "keywords": "home baslangic", "callback": lambda: self.navigate(0)},
            {"title": "Evrensel Dönüştürücü", "subtitle": "Belge, görsel, tablo, medya", "icon": "convert",
             "keywords": "donustur convert", "callback": lambda: self.navigate(1)},
            {"title": "PDF Düzenle", "subtitle": "Figma tarzı PDF stüdyosu", "icon": "edit",
             "keywords": "pdf edit duzenle", "callback": lambda: self.navigate(2)},
            {"title": "PDF Birleştir & Sırala", "subtitle": "Çoklu PDF ve görsel birleştir", "icon": "merge",
             "keywords": "birlestir merge", "callback": lambda: self.navigate(3)},
            {"title": "PDF Aç", "subtitle": "Düzenlemek için PDF seç", "icon": "folder",
             "keywords": "open pdf ac", "callback": lambda: (self.navigate(2), self.editor.choose())},
            {"title": "Dönüştürmek İçin Dosya Ekle", "subtitle": "Evrensel dönüştürücüye dosya seç", "icon": "plus",
             "keywords": "dosya ekle convert", "callback": lambda: (self.navigate(1), self.convert.choose())},
            {"title": "Birleştirmek İçin Dosya Ekle", "subtitle": "Birleştirme listesine dosya seç", "icon": "plus",
             "keywords": "birlestir ekle", "callback": lambda: (self.navigate(3), self.merge.choose())},
            {"title": "Yan Menüyü Daralt / Genişlet", "subtitle": "Ctrl+B", "icon": "rail",
             "keywords": "menu sidebar daralt", "callback": self.collapse},
            {"title": f"{APP_NAME} Hakkında", "subtitle": "Uygulama bilgileri", "icon": "info",
             "keywords": "hakkinda about sayfa", "callback": self.open_about},
        ]
        if self.editor.model is not None:
            commands.append({
                "title": "Açık PDF'i Farklı Kaydet",
                "subtitle": self.editor.model.path.name,
                "icon": "save",
                "keywords": "kaydet save",
                "callback": self.editor.save,
            })
            commands.append({
                "title": "Açık PDF'i Kapat",
                "subtitle": self.editor.model.path.name,
                "icon": "close",
                "keywords": "kapat kaldir close",
                "callback": self.editor.close_document,
            })
        for entry in self.recents.load():
            commands.append({
                "title": f"Son: {entry.get('name', '')}",
                "subtitle": entry.get("action", ""),
                "icon": "clock",
                "keywords": entry.get("path", ""),
                "callback": lambda e=entry: self.open_recent(e),
            })
        return commands

    def create_palette(self):
        return CommandPalette(self.build_palette_commands(), self)

    def open_palette(self):
        palette = self.create_palette()
        palette.execute()

    def create_about_dialog(self):
        dialog = QDialog(self)
        dialog.setObjectName("paletteDialog")
        dialog.setWindowTitle(f"{APP_NAME} Hakkında")
        dialog.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        dialog.setModal(True)
        dialog.setFixedWidth(360)

        box = QVBoxLayout(dialog)
        box.setContentsMargins(24, 24, 24, 20)
        box.setSpacing(12)

        pic = label("")
        pic.setAlignment(Qt.AlignCenter)
        pic.setPixmap(logo_pixmap(64))
        box.addWidget(pic)

        title = label(APP_NAME, "title")
        title.setAlignment(Qt.AlignCenter)
        box.addWidget(title)

        desc = label("PDF düzenleme, birleştirme ve belge dönüştürme uygulaması.", "hint", True)
        desc.setAlignment(Qt.AlignCenter)
        box.addWidget(desc)

        close_btn = button("Kapat", dialog.accept, "primary")
        box.addWidget(close_btn, 0, Qt.AlignHCenter)
        return dialog

    def open_about(self):
        dialog = self.create_about_dialog()
        dialog.exec()

    def open_current(self):
        index = self.stack.currentIndex()
        if index == 0:
            self.choose_smart()
        else:
            self.stack.currentWidget().choose()

    def save_current(self):
        if self.stack.currentWidget() is self.editor and self.editor.model:
            self.editor.save()

    def collapse(self):
        self.expanded = not self.expanded
        target = 224 if self.expanded else 64
        self.brand.setVisible(self.expanded)
        for item, title in zip(self.buttons, LABELS):
            item.setText(title.replace("&", "&&") if self.expanded else "")
        if self._rail_anim is not None:
            self._rail_anim.stop()
        group = QParallelAnimationGroup(self)
        for prop in (b"minimumWidth", b"maximumWidth"):
            anim = QPropertyAnimation(self.rail, prop, group)
            anim.setDuration(220)
            anim.setStartValue(self.rail.width())
            anim.setEndValue(target)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            group.addAnimation(anim)
        self._rail_anim = group
        group.start()

    def navigate(self, index):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.buttons):
            btn.setChecked(i == index)

    def eventFilter(self, obj, event):
        if obj is self.frame and event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if not self.isMaximized():
                pos = event.position().toPoint()
                margin = 6
                edges = Qt.Edges()
                if pos.x() <= margin:
                    edges |= Qt.LeftEdge
                elif pos.x() >= self.frame.width() - margin:
                    edges |= Qt.RightEdge
                if pos.y() <= margin:
                    edges |= Qt.TopEdge
                elif pos.y() >= self.frame.height() - margin:
                    edges |= Qt.BottomEdge
                if edges:
                    handle = self.windowHandle()
                    if handle is not None and handle.startSystemResize(edges):
                        return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.toast.reposition()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.title_bar.sync_maximized()

    def closeEvent(self, event):
        if self.convert.thread or self.merge.thread:
            self.notify("Dosya işlemi sürüyor. Tamamlandığında pencereyi kapatabilirsiniz.", "warning")
            event.ignore()
        elif not self.editor.can_leave():
            event.ignore()
        else:
            if self.editor.model:
                self.editor.model.close()
                self.editor.model = None
            event.accept()


def application():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(ICON)))
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    palette = app.palette()
    for role, color in (
        (QPalette.Window, "#0B0D12"),
        (QPalette.WindowText, "#E2E8F0"),
        (QPalette.Base, "#111520"),
        (QPalette.Text, "#E2E8F0"),
        (QPalette.Button, "#151924"),
        (QPalette.ButtonText, "#E2E8F0"),
        (QPalette.Highlight, "#6366F1"),
        (QPalette.HighlightedText, "#FFFFFF"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    QLocale.setDefault(QLocale(QLocale.Turkish, QLocale.Turkey))
    return app


def launch():
    app = application()
    window = Window()
    space = app.primaryScreen().availableGeometry()
    window.resize(min(window.width(), space.width() - 28), min(window.height(), space.height() - 36))
    window.show()
    return app.exec()
