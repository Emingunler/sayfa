"""Görünüm (Karanlık/Aydınlık Mod), Uygulama Dili (Türkçe/English) ve Güncellemeler sekmesi."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QProgressBar, QPushButton,
                               QVBoxLayout, QWidget)

from .design import button, label, page_layout, refresh_widget_icons, svg_icon
from .i18n import tr
from .theme import get_palette_tokens, get_theme
from .version import APP_VERSION


class SettingsPage(QWidget):
    theme_selected = Signal(str)
    language_selected = Signal(str)
    check_updates_requested = Signal()
    update_now_requested = Signal()

    def __init__(self, initial_theme="dark", initial_language="tr"):
        super().__init__()
        self._theme = initial_theme
        self._language = initial_language
        self._update_version = None
        self._update_status_key = ""
        self._update_status_kwargs = {}

        layout = page_layout(self, tr("settings_title"), tr("settings_subtitle"))
        layout.setSpacing(14)

        # 1. Görünüm Kartı
        appearance_card = QFrame()
        appearance_card.setObjectName("panel")
        app_box = QVBoxLayout(appearance_card)
        app_box.setContentsMargins(18, 16, 18, 16)
        app_box.setSpacing(12)

        self.appearance_heading = label(tr("appearance_title"), "heading")
        app_box.addWidget(self.appearance_heading)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(10)

        self.dark_btn = QPushButton(tr("theme_dark"))
        self.dark_btn.setObjectName("optionBtn")
        self.dark_btn.setCheckable(True)
        self.dark_btn.setCursor(Qt.PointingHandCursor)
        self.dark_btn.setIconSize(QSize(16, 16))
        self.dark_btn.clicked.connect(lambda: self.theme_selected.emit("dark"))

        self.light_btn = QPushButton(tr("theme_light"))
        self.light_btn.setObjectName("optionBtn")
        self.light_btn.setCheckable(True)
        self.light_btn.setCursor(Qt.PointingHandCursor)
        self.light_btn.setIconSize(QSize(16, 16))
        self.light_btn.clicked.connect(lambda: self.theme_selected.emit("light"))

        theme_row.addWidget(self.dark_btn)
        theme_row.addWidget(self.light_btn)
        theme_row.addStretch()
        app_box.addLayout(theme_row)
        layout.addWidget(appearance_card)

        # 2. Uygulama Dili Kartı
        lang_card = QFrame()
        lang_card.setObjectName("panel")
        lang_box = QVBoxLayout(lang_card)
        lang_box.setContentsMargins(18, 16, 18, 16)
        lang_box.setSpacing(12)

        self.language_heading = label(tr("language_title"), "heading")
        lang_box.addWidget(self.language_heading)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)

        self.tr_btn = QPushButton(tr("lang_tr"))
        self.tr_btn.setObjectName("optionBtn")
        self.tr_btn.setCheckable(True)
        self.tr_btn.setCursor(Qt.PointingHandCursor)
        self.tr_btn.setIconSize(QSize(16, 16))
        self.tr_btn.clicked.connect(lambda: self.language_selected.emit("tr"))

        self.en_btn = QPushButton(tr("lang_en"))
        self.en_btn.setObjectName("optionBtn")
        self.en_btn.setCheckable(True)
        self.en_btn.setCursor(Qt.PointingHandCursor)
        self.en_btn.setIconSize(QSize(16, 16))
        self.en_btn.clicked.connect(lambda: self.language_selected.emit("en"))

        lang_row.addWidget(self.tr_btn)
        lang_row.addWidget(self.en_btn)
        lang_row.addStretch()
        lang_box.addLayout(lang_row)
        layout.addWidget(lang_card)

        # 3. Güncellemeler Kartı
        update_card = QFrame()
        update_card.setObjectName("panel")
        upd_box = QVBoxLayout(update_card)
        upd_box.setContentsMargins(18, 16, 18, 16)
        upd_box.setSpacing(10)

        upd_header = QHBoxLayout()
        upd_header.setSpacing(10)
        self.updates_heading = label(tr("updates_title"), "heading")
        upd_header.addWidget(self.updates_heading)
        self.version_lbl = label(tr("version_label", version=APP_VERSION), "badge")
        upd_header.addWidget(self.version_lbl)
        upd_header.addStretch()
        upd_box.addLayout(upd_header)

        self.update_status_lbl = label("", "hint", True)
        self.update_status_lbl.hide()
        upd_box.addWidget(self.update_status_lbl)

        upd_actions = QHBoxLayout()
        upd_actions.setSpacing(10)
        self.check_updates_btn = button(tr("check_updates"), self.check_updates_requested.emit, icon_name="refresh")
        upd_actions.addWidget(self.check_updates_btn)
        self.update_now_btn = button(tr("update_now_short"), self.update_now_requested.emit, "primary", icon_name="download")
        self.update_now_btn.setEnabled(False)
        self.update_now_btn.hide()
        upd_actions.addWidget(self.update_now_btn)
        upd_actions.addStretch()
        upd_box.addLayout(upd_actions)

        self.update_progress = QProgressBar()
        self.update_progress.setRange(0, 100)
        self.update_progress.setTextVisible(False)
        self.update_progress.hide()
        upd_box.addWidget(self.update_progress)

        layout.addWidget(update_card)

        layout.addStretch()
        self.sync_state(initial_theme, initial_language)
        self.apply_theme(initial_theme)

    def sync_state(self, theme_name: str, language: str) -> None:
        self._theme = theme_name
        self._language = language
        self.dark_btn.setChecked(theme_name == "dark")
        self.light_btn.setChecked(theme_name == "light")
        self.tr_btn.setChecked(language == "tr")
        self.en_btn.setChecked(language == "en")
        self.apply_theme(theme_name)

    def set_update_state(
        self,
        status_key: str = "",
        available_version: str | None = None,
        checking: bool = False,
        progress: int | None = None,
        **status_kwargs,
    ) -> None:
        self._update_status_key = status_key
        self._update_status_kwargs = dict(status_kwargs)
        self._update_version = available_version
        self.check_updates_btn.setEnabled(not checking and progress is None)
        if status_key:
            self.update_status_lbl.setText(tr(status_key, **status_kwargs))
            self.update_status_lbl.show()
        else:
            self.update_status_lbl.clear()
            self.update_status_lbl.hide()

        if available_version:
            self.update_now_btn.setText(tr("update_now_btn", version=available_version))
            self.update_now_btn.setEnabled(progress is None)
            self.update_now_btn.show()
        else:
            self.update_now_btn.setEnabled(False)
            self.update_now_btn.hide()

        if progress is not None:
            self.update_progress.setValue(max(0, min(100, int(progress))))
            self.update_progress.show()
        else:
            self.update_progress.hide()

    def retranslate_ui(self) -> None:
        self._page_title_label.setText(tr("settings_title"))
        self._page_subtitle_label.setText(tr("settings_subtitle"))
        self.appearance_heading.setText(tr("appearance_title"))
        self.dark_btn.setText(tr("theme_dark"))
        self.light_btn.setText(tr("theme_light"))
        self.language_heading.setText(tr("language_title"))
        self.tr_btn.setText(tr("lang_tr"))
        self.en_btn.setText(tr("lang_en"))
        self.updates_heading.setText(tr("updates_title"))
        self.version_lbl.setText(tr("version_label", version=APP_VERSION))
        self.check_updates_btn.setText(tr("check_updates"))
        if self._update_version:
            self.update_now_btn.setText(tr("update_now_btn", version=self._update_version))
        else:
            self.update_now_btn.setText(tr("update_now_short"))
        if self._update_status_key:
            self.update_status_lbl.setText(tr(self._update_status_key, **self._update_status_kwargs))

    def apply_theme(self, theme_name: str | None = None) -> None:
        name = theme_name or get_theme()
        tokens = get_palette_tokens(name)
        refresh_widget_icons(self, name)
        self.dark_btn.setIcon(svg_icon("moon", "#FFFFFF" if self.dark_btn.isChecked() else tokens["icon"], 16))
        self.light_btn.setIcon(svg_icon("sun", "#FFFFFF" if self.light_btn.isChecked() else tokens["icon"], 16))
        self.tr_btn.setIcon(svg_icon("globe", "#FFFFFF" if self.tr_btn.isChecked() else tokens["icon"], 16))
        self.en_btn.setIcon(svg_icon("globe", "#FFFFFF" if self.en_btn.isChecked() else tokens["icon"], 16))
