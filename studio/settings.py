"""Görünüm (Karanlık/Aydınlık Mod) ve Uygulama Dili (Türkçe/English) ayarlar sekmesi."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .design import label, page_layout, svg_icon
from .i18n import tr
from .theme import get_palette_tokens, get_theme


class SettingsPage(QWidget):
    theme_selected = Signal(str)
    language_selected = Signal(str)

    def __init__(self, initial_theme="dark", initial_language="tr"):
        super().__init__()
        self._theme = initial_theme
        self._language = initial_language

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

    def retranslate_ui(self) -> None:
        self._page_title_label.setText(tr("settings_title"))
        self._page_subtitle_label.setText(tr("settings_subtitle"))
        self.appearance_heading.setText(tr("appearance_title"))
        self.dark_btn.setText(tr("theme_dark"))
        self.light_btn.setText(tr("theme_light"))
        self.language_heading.setText(tr("language_title"))
        self.tr_btn.setText(tr("lang_tr"))
        self.en_btn.setText(tr("lang_en"))

    def apply_theme(self, theme_name: str | None = None) -> None:
        name = theme_name or get_theme()
        tokens = get_palette_tokens(name)
        self.dark_btn.setIcon(svg_icon("moon", "#FFFFFF" if self.dark_btn.isChecked() else tokens["icon"], 16))
        self.light_btn.setIcon(svg_icon("sun", "#FFFFFF" if self.light_btn.isChecked() else tokens["icon"], 16))
        self.tr_btn.setIcon(svg_icon("globe", "#FFFFFF" if self.tr_btn.isChecked() else tokens["icon"], 16))
        self.en_btn.setIcon(svg_icon("globe", "#FFFFFF" if self.en_btn.isChecked() else tokens["icon"], 16))
