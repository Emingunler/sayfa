"""Kullanıcı tercihlerini (tema ve dil) kalıcı JSON dosyasında yöneten yapılandırma modülü."""
import json
import os
from pathlib import Path

DEFAULT_SETTINGS = {"theme": "dark", "language": "tr"}
VALID_THEMES = ("dark", "light")
VALID_LANGUAGES = ("tr", "en")


def default_config_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "Sayfa" / "ayarlar.json"


class ConfigManager:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else default_config_path()
        self._data = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> dict:
        repaired = False
        loaded = None
        if self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    loaded = raw
                else:
                    repaired = True
            except Exception:
                repaired = True
        else:
            repaired = True

        theme = DEFAULT_SETTINGS["theme"]
        language = DEFAULT_SETTINGS["language"]
        if loaded is not None:
            raw_theme = loaded.get("theme")
            raw_lang = loaded.get("language")
            if raw_theme in VALID_THEMES:
                theme = raw_theme
            else:
                repaired = True
            if raw_lang in VALID_LANGUAGES:
                language = raw_lang
            else:
                repaired = True

        self._data = {"theme": theme, "language": language}
        if repaired:
            self.save()
        return dict(self._data)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    @property
    def theme(self) -> str:
        return self._data["theme"]

    @property
    def language(self) -> str:
        return self._data["language"]

    def set_theme(self, value: str) -> str:
        if value not in VALID_THEMES:
            raise ValueError(f"Geçersiz tema: {value}")
        self._data["theme"] = value
        self.save()
        return value

    def set_language(self, value: str) -> str:
        if value not in VALID_LANGUAGES:
            raise ValueError(f"Geçersiz dil: {value}")
        self._data["language"] = value
        self.save()
        return value
