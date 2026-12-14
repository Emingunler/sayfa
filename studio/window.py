"""Ana pencere, çerçevesiz özel başlık, Bento Grid ana sayfa, animasyonlu yan menü ve Ayarlar."""
from pathlib import Path
import sys

from PySide6.QtCore import (QEasingCurve, QEvent, QLocale, QParallelAnimationGroup,
                            QPropertyAnimation, QSize, Qt, QTimer, QUrl, Signal)
from PySide6.QtGui import (QDesktopServices, QFont, QIcon, QKeySequence,
                           QShortcut)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QListWidget, QListWidgetItem,
                               QMainWindow, QPushButton, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from .chrome import CommandPalette, RecentStore, TitleBar, ToastManager
from .config_manager import ConfigManager
from .design import (APP_NAME, COLORS, SYMBOLS, asset_path, button, label,
                     logo_pixmap, nav_labels, refresh_widget_icons, svg_icon)
from .editor import Editor
from .files import FilesPage, dropped_paths
from .i18n import set_language, tr
from .settings import SettingsPage
from .theme import apply_theme as apply_app_theme, get_palette_tokens
from .updater import (UpdateCheckerThread, UpdateDownloadThread,
                      apply_windows_self_update)
from .version import RELEASES_API_URL, RELEASES_PAGE_URL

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

        self.title_lbl = label(tr("drop_title"), "heading")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        box.addWidget(self.title_lbl)

        self.hint_lbl = label(tr("drop_hint"), "hint", True)
        self.hint_lbl.setAlignment(Qt.AlignCenter)
        box.addWidget(self.hint_lbl)

        self.pick_button = button(tr("choose_files"), self.choose_callback, "primary", icon_name="plus")
        box.addWidget(self.pick_button, 0, Qt.AlignHCenter)

    def retranslate_ui(self):
        self.title_lbl.setText(tr("drop_title"))
        self.hint_lbl.setText(tr("drop_hint"))
        self.pick_button.setText(tr("choose_files"))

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
        self.hero_sub = label(tr("hero_subtitle"), "hint", True)
        title_col.addWidget(self.hero_sub)
        hero.addLayout(title_col, 1)
        outer.addLayout(hero)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)

        self.drop_card = SmartDropCard(smart_choose)
        self.drop_card.files_dropped.connect(self.smart_dropped.emit)
        grid.addWidget(self.drop_card, 0, 0, 3, 1)

        self._card_specs = [
            (2, "edit", "nav_edit", "desc_edit"),
            (1, "convert", "nav_convert", "desc_convert"),
            (3, "merge", "nav_merge", "desc_merge"),
        ]
        self.quick_buttons = {}
        self._card_labels = {}
        for row_idx, (target_index, key, title_key, desc_key) in enumerate(self._card_specs):
            tile = QPushButton()
            tile.setObjectName("bentoCard")
            tile.setCursor(Qt.PointingHandCursor)
            tile.setAccessibleName(tr(title_key))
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
            t_lbl = label(tr(title_key), "heading")
            d_lbl = label(tr(desc_key), "hint", True)
            texts.addWidget(t_lbl)
            texts.addWidget(d_lbl)
            inner.addLayout(texts, 1)

            arrow = label("")
            arrow.setPixmap(svg_icon("arrow", "#64748B", 16).pixmap(16, 16))
            inner.addWidget(arrow)

            grid.addWidget(tile, row_idx, 1)
            self.quick_buttons[target_index] = tile
            self._card_labels[target_index] = (tile, t_lbl, d_lbl, title_key, desc_key)

        grid.setColumnStretch(0, 6)
        grid.setColumnStretch(1, 5)
        outer.addLayout(grid)

        recent_card = QFrame()
        recent_card.setObjectName("bentoCard")
        recent_box = QVBoxLayout(recent_card)
        recent_box.setContentsMargins(16, 14, 16, 14)
        recent_box.setSpacing(8)
        recent_header = QHBoxLayout()
        self.clock_icon = label("")
        self.clock_icon.setPixmap(svg_icon("clock", "#94A3B8", 16).pixmap(16, 16))
        recent_header.addWidget(self.clock_icon)
        self.recent_title_lbl = label(tr("recents_title"), "heading")
        recent_header.addWidget(self.recent_title_lbl)
        recent_header.addStretch()
        recent_box.addLayout(recent_header)

        self.recent_empty = label(tr("recents_empty"), "hint", True)
        recent_box.addWidget(self.recent_empty)

        self.recent_list = QListWidget()
        self.recent_list.setMaximumHeight(160)
        self.recent_list.setIconSize(QSize(16, 16))
        self.recent_list.itemActivated.connect(self._emit_recent)
        self.recent_list.itemClicked.connect(self._emit_recent)
        recent_box.addWidget(self.recent_list)
        outer.addWidget(recent_card, 1)

    def retranslate_ui(self):
        self.hero_sub.setText(tr("hero_subtitle"))
        self.drop_card.retranslate_ui()
        for tile, t_lbl, d_lbl, title_key, desc_key in self._card_labels.values():
            title_text = tr(title_key)
            tile.setAccessibleName(title_text)
            t_lbl.setText(title_text)
            d_lbl.setText(tr(desc_key))
        self.recent_title_lbl.setText(tr("recents_title"))
        self.recent_empty.setText(tr("recents_empty"))

    def apply_theme(self, theme_name=None):
        refresh_widget_icons(self, theme_name)
        tokens = get_palette_tokens(theme_name)
        self.clock_icon.setPixmap(svg_icon("clock", tokens["icon_muted"], 16).pixmap(16, 16))

    def _emit_recent(self, item):
        entry = item.data(Qt.UserRole)
        if isinstance(entry, dict):
            self.recent_activated.emit(entry)

    def set_recents(self, entries):
        self.recent_list.clear()
        self.recent_empty.setVisible(not entries)
        self.recent_list.setVisible(bool(entries))
        tokens = get_palette_tokens()
        for entry in entries:
            name = entry.get("name", "")
            action = entry.get("action", "")
            stamp = entry.get("timestamp", "")
            text = f"{name}   ·   {action}" + (f"   ({stamp})" if stamp else "")
            item = QListWidgetItem(svg_icon("file", tokens["accent"], 16), text)
            item.setData(Qt.UserRole, entry)
            item.setToolTip(entry.get("path", ""))
            item.setSizeHint(QSize(0, 34))
            self.recent_list.addItem(item)


class Window(QMainWindow):
    def __init__(self, recent_store=None, config_manager=None, auto_check_updates=True):
        super().__init__()
        self.config = config_manager or ConfigManager()
        set_language(self.config.language)

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(ICON)))
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint)
        self.setMinimumSize(900, 580)
        self.resize(1260, 790)

        self.recents = recent_store or RecentStore()
        self._rail_anim = None
        self._update_checker = None
        self._update_downloader = None
        self._pending_update = None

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

        self.update_banner = QFrame()
        self.update_banner.setObjectName("updateBanner")
        banner_row = QHBoxLayout(self.update_banner)
        banner_row.setContentsMargins(16, 6, 12, 6)
        banner_row.setSpacing(10)
        self.update_banner_icon = label("")
        self.update_banner_icon.setPixmap(svg_icon("download", "#3B82F6", 15).pixmap(15, 15))
        banner_row.addWidget(self.update_banner_icon)
        self.update_banner_lbl = label("", "")
        banner_row.addWidget(self.update_banner_lbl, 1)
        self.banner_update_btn = button(tr("update_now_short"), self.start_update, "primary", icon_name="download")
        self.banner_update_btn.setFixedHeight(28)
        banner_row.addWidget(self.banner_update_btn)
        self.banner_close_btn = button("", self.update_banner.hide, icon_name="close")
        self.banner_close_btn.setObjectName("winBtn")
        self.banner_close_btn.setFixedSize(26, 26)
        banner_row.addWidget(self.banner_close_btn)
        self.update_banner.hide()
        shell.addWidget(self.update_banner)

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

        self.brand = label(tr("workspace"), "hint")
        self.toggle = button("", self.collapse, icon_name="rail")
        self.toggle.setAccessibleName(tr("collapse_accessible"))
        self.toggle.setToolTip(tr("collapse_tip"))
        self.toggle.setFixedSize(34, 32)
        self.toggle.setStyleSheet("padding: 3px;")
        brandrow = QHBoxLayout()
        brandrow.addWidget(self.brand, 1)
        brandrow.addWidget(self.toggle)
        nav.addLayout(brandrow)
        nav.addSpacing(8)

        self.buttons = []
        labels = nav_labels()
        for index in range(4):
            name = labels[index]
            item = button(name, lambda checked=False, n=index: self.navigate(n), "nav", icon_name=SYMBOLS[index])
            item.setCheckable(True)
            item.setAccessibleName(name)
            item.setToolTip(name)
            item.setIconSize(QSize(18, 18))
            nav.addWidget(item)
            self.buttons.append(item)
        nav.addStretch()

        # Sol menü en altında Ayarlar / Settings sekmesi
        settings_btn = button(labels[4], lambda checked=False: self.navigate(4), "nav", icon_name=SYMBOLS[4])
        settings_btn.setCheckable(True)
        settings_btn.setAccessibleName(labels[4])
        settings_btn.setToolTip(labels[4])
        settings_btn.setIconSize(QSize(18, 18))
        nav.addWidget(settings_btn)
        self.buttons.append(settings_btn)

        self.toast = ToastManager(frame)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)

        self.home = Home(self.navigate, self.choose_smart)
        self.home.smart_dropped.connect(self.handle_smart_drop)
        self.home.recent_activated.connect(self.open_recent)
        self.convert = FilesPage(notify=self.notify)
        self.editor = Editor(notify=self.notify)
        self.merge = FilesPage(True, notify=self.notify)
        self.settings = SettingsPage(self.config.theme, self.config.language)

        self.convert.completed.connect(self.record_outputs)
        self.merge.completed.connect(self.record_outputs)
        self.editor.saved.connect(self.record_editor_save)
        self.settings.theme_selected.connect(self.apply_theme)
        self.settings.language_selected.connect(self.apply_language)
        self.settings.check_updates_requested.connect(lambda: self.check_for_updates(silent=False))
        self.settings.update_now_requested.connect(self.start_update)

        for page in (self.home, self.convert, self.editor, self.merge, self.settings):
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

        # Açılışta kayıtlı tema ve dili anında uygula
        self.apply_theme(self.config.theme, persist=False)
        self.apply_language(self.config.language, persist=False)

        if auto_check_updates:
            QTimer.singleShot(2000, lambda: self.check_for_updates(silent=True))

    def check_for_updates(self, silent: bool = True, api_url: str = RELEASES_API_URL):
        if self._update_checker is not None or self._update_downloader is not None:
            return
        if not silent:
            self.settings.set_update_state("checking_updates", checking=True)
        thread = UpdateCheckerThread(api_url=api_url, parent=self)
        thread.update_available.connect(self._on_update_available)
        thread.up_to_date.connect(lambda _v: self._on_up_to_date(silent))
        thread.check_failed.connect(lambda: self._on_update_check_failed(silent))
        thread.finished.connect(lambda: self._clear_checker(thread))
        self._update_checker = thread
        thread.start()

    def _clear_checker(self, thread):
        if self._update_checker is thread:
            self._update_checker = None
        thread.deleteLater()

    def _on_update_available(self, info: dict):
        self._pending_update = dict(info)
        version = info.get("version", "")
        self.settings.set_update_state("update_available_text", available_version=version, version=version)
        self.update_banner_lbl.setText(tr("update_banner_text", version=version))
        self.banner_update_btn.setText(tr("update_now_short"))
        self.update_banner.show()

    def _on_up_to_date(self, silent: bool):
        if not silent:
            self.settings.set_update_state("up_to_date")
            self.notify(tr("up_to_date"), "info")

    def _on_update_check_failed(self, silent: bool):
        if not silent:
            self.settings.set_update_state("update_offline")
            self.notify(tr("update_offline"), "warning")

    def start_update(self):
        info = self._pending_update or {}
        if not getattr(sys, "frozen", False):
            url = info.get("html_url") or RELEASES_PAGE_URL
            QDesktopServices.openUrl(QUrl(url))
            self.notify(tr("update_dev_opened"), "info")
            return
        download_url = info.get("download_url")
        if not download_url:
            QDesktopServices.openUrl(QUrl(info.get("html_url") or RELEASES_PAGE_URL))
            self.notify(tr("update_dev_opened"), "info")
            return
        if self._update_downloader is not None:
            return
        version = info.get("version", "")
        self.banner_update_btn.setEnabled(False)
        self.settings.set_update_state("update_downloading", available_version=version, progress=0, pct=0)
        dl = UpdateDownloadThread(download_url, parent=self)
        dl.progress.connect(lambda pct: self.settings.set_update_state("update_downloading", available_version=version, progress=pct, pct=pct))
        dl.completed.connect(self._finish_self_update)
        dl.failed.connect(self._on_update_download_failed)
        dl.finished.connect(lambda: self._clear_downloader(dl))
        self._update_downloader = dl
        dl.start()

    def _clear_downloader(self, thread):
        if self._update_downloader is thread:
            self._update_downloader = None
        thread.deleteLater()

    def _finish_self_update(self, exe_path: str):
        apply_windows_self_update(exe_path)
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_update_download_failed(self, error_msg: str):
        version = (self._pending_update or {}).get("version")
        self.banner_update_btn.setEnabled(True)
        self.settings.set_update_state("update_download_err", available_version=version, err=error_msg)
        self.notify(tr("update_download_err", err=error_msg), "error")

    def apply_theme(self, theme_name: str, persist: bool = True) -> None:
        if persist:
            theme_name = self.config.set_theme(theme_name)
        app = QApplication.instance()
        apply_app_theme(app, theme_name)
        self.title_bar.apply_theme(theme_name)
        self.home.apply_theme(theme_name)
        self.convert.apply_theme(theme_name)
        self.editor.apply_theme(theme_name)
        self.merge.apply_theme(theme_name)
        self.settings.sync_state(theme_name, self.config.language)
        refresh_widget_icons(self.rail, theme_name)
        refresh_widget_icons(self.update_banner, theme_name)
        tokens = get_palette_tokens(theme_name)
        self.update_banner_icon.setPixmap(svg_icon("download", tokens["accent"], 15).pixmap(15, 15))
        if app is not None:
            for widget in app.topLevelWidgets():
                widget.style().unpolish(widget)
                widget.style().polish(widget)
                widget.update()

    def apply_language(self, lang: str, persist: bool = True) -> None:
        if persist:
            lang = self.config.set_language(lang)
        set_language(lang)
        if lang == "en":
            QLocale.setDefault(QLocale(QLocale.English, QLocale.UnitedStates))
        else:
            QLocale.setDefault(QLocale(QLocale.Turkish, QLocale.Turkey))
        self.retranslate_ui()
        self.settings.sync_state(self.config.theme, lang)

    def retranslate_ui(self) -> None:
        self.brand.setText(tr("workspace"))
        self.toggle.setAccessibleName(tr("collapse_accessible"))
        self.toggle.setToolTip(tr("collapse_tip"))
        labels = nav_labels()
        for item, title in zip(self.buttons, labels):
            item.setAccessibleName(title)
            item.setToolTip(title)
            item.setText(title.replace("&", "&&") if self.expanded else "")
        self.title_bar.retranslate_ui()
        self.home.retranslate_ui()
        self.convert.retranslate_ui()
        self.editor.retranslate_ui()
        self.merge.retranslate_ui()
        self.settings.retranslate_ui()
        self.banner_update_btn.setText(tr("update_now_short"))
        if self._pending_update:
            self.update_banner_lbl.setText(tr("update_banner_text", version=self._pending_update.get("version", "")))

    def notify(self, message, level="info"):
        self.toast.show(message, level)

    def record_outputs(self, outputs, kind):
        action = tr("action_merged") if kind == "merge" else tr("action_converted")
        entries = self.recents.load()
        for out in outputs[:3]:
            entries = self.recents.add(out, action, kind)
        self.home.set_recents(entries)

    def record_editor_save(self, path):
        entries = self.recents.add(path, tr("action_pdf_edited"), "pdf")
        self.home.set_recents(entries)

    def open_recent(self, entry):
        target = Path(entry.get("path", ""))
        if target.is_file() and target.suffix.lower() == ".pdf" and entry.get("kind") == "pdf":
            self.navigate(2)
            self.editor.load(str(target))
        elif target.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target if target.is_dir() else target.parent)))
        else:
            self.notify(tr("recent_missing", name=target.name), "warning")

    def choose_smart(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("choose_files"), "", tr("all_files_filter"))
        if paths:
            self.handle_smart_drop(paths)

    def handle_smart_drop(self, paths):
        valid = [str(Path(p)) for p in paths if Path(p).is_file()]
        if not valid:
            self.notify(tr("invalid_file"), "warning")
            return
        if len(valid) == 1 and Path(valid[0]).suffix.lower() == ".pdf":
            self.navigate(2)
            self.editor.load(valid[0])
        else:
            self.navigate(1)
            self.convert.add_files(valid)

    def build_palette_commands(self):
        commands = [
            {"title": tr("nav_home"), "subtitle": tr("cmd_home_sub"), "icon": "home",
             "keywords": "home baslangic ana sayfa", "callback": lambda: self.navigate(0)},
            {"title": tr("nav_convert"), "subtitle": tr("cmd_convert_sub"), "icon": "convert",
             "keywords": "donustur convert", "callback": lambda: self.navigate(1)},
            {"title": tr("nav_edit"), "subtitle": tr("cmd_edit_sub"), "icon": "edit",
             "keywords": "pdf edit duzenle", "callback": lambda: self.navigate(2)},
            {"title": tr("nav_merge"), "subtitle": tr("cmd_merge_sub"), "icon": "merge",
             "keywords": "birlestir merge", "callback": lambda: self.navigate(3)},
            {"title": tr("cmd_settings"), "subtitle": tr("cmd_settings_sub"), "icon": "settings",
             "keywords": "ayarlar settings theme language tema dil", "callback": lambda: self.navigate(4)},
            {"title": tr("cmd_open_pdf"), "subtitle": tr("cmd_open_pdf_sub"), "icon": "folder",
             "keywords": "open pdf ac", "callback": lambda: (self.navigate(2), self.editor.choose())},
            {"title": tr("cmd_add_convert"), "subtitle": tr("cmd_add_convert_sub"), "icon": "plus",
             "keywords": "dosya ekle convert", "callback": lambda: (self.navigate(1), self.convert.choose())},
            {"title": tr("cmd_add_merge"), "subtitle": tr("cmd_add_merge_sub"), "icon": "plus",
             "keywords": "birlestir ekle", "callback": lambda: (self.navigate(3), self.merge.choose())},
            {"title": tr("cmd_collapse"), "subtitle": "Ctrl+B", "icon": "rail",
             "keywords": "menu sidebar daralt", "callback": self.collapse},
            {"title": tr("cmd_about"), "subtitle": tr("cmd_about_sub"), "icon": "info",
             "keywords": "hakkinda about sayfa", "callback": self.open_about},
        ]
        if self.editor.model is not None:
            commands.append({
                "title": tr("cmd_save_pdf"),
                "subtitle": self.editor.model.path.name,
                "icon": "save",
                "keywords": "kaydet save",
                "callback": self.editor.save,
            })
            commands.append({
                "title": tr("cmd_close_pdf"),
                "subtitle": self.editor.model.path.name,
                "icon": "close",
                "keywords": "kapat kaldir close",
                "callback": self.editor.close_document,
            })
        for entry in self.recents.load():
            commands.append({
                "title": tr("cmd_recent_prefix", name=entry.get("name", "")),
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
        dialog.setWindowTitle(tr("about_title"))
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

        desc = label(tr("about_desc"), "hint", True)
        desc.setAlignment(Qt.AlignCenter)
        box.addWidget(desc)

        close_btn = button(tr("close"), dialog.accept, "primary")
        box.addWidget(close_btn, 0, Qt.AlignHCenter)
        return dialog

    def open_about(self):
        dialog = self.create_about_dialog()
        dialog.exec()

    def open_current(self):
        index = self.stack.currentIndex()
        if index == 0:
            self.choose_smart()
        elif index in (1, 2, 3):
            self.stack.currentWidget().choose()

    def save_current(self):
        if self.stack.currentWidget() is self.editor and self.editor.model:
            self.editor.save()

    def collapse(self):
        self.expanded = not self.expanded
        target = 224 if self.expanded else 64
        self.brand.setVisible(self.expanded)
        for item, title in zip(self.buttons, nav_labels()):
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
            self.notify(tr("busy_close_warning"), "warning")
            event.ignore()
        elif not self.editor.can_leave():
            event.ignore()
        else:
            for th in (self._update_checker, self._update_downloader):
                if th is not None and th.isRunning():
                    th.wait(1500)
            if self.editor.model:
                self.editor.model.close()
                self.editor.model = None
            event.accept()


def application(theme_name=None, language=None):
    app = QApplication.instance() or QApplication(sys.argv)
    cfg = ConfigManager()
    active_theme = theme_name or cfg.theme
    active_lang = language or cfg.language
    set_language(active_lang)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(ICON)))
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    apply_app_theme(app, active_theme)
    if active_lang == "en":
        QLocale.setDefault(QLocale(QLocale.English, QLocale.UnitedStates))
    else:
        QLocale.setDefault(QLocale(QLocale.Turkish, QLocale.Turkey))
    return app


def launch():
    app = application()
    window = Window()
    space = app.primaryScreen().availableGeometry()
    window.resize(min(window.width(), space.width() - 28), min(window.height(), space.height() - 36))
    window.show()
    return app.exec()
