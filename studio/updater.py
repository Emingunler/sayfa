"""GitHub Releases üzerinden çevrimdışı-dostu sürüm kontrolü ve Windows self-update modülü."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

from PySide6.QtCore import QThread, Signal

from .version import APP_VERSION, RELEASES_API_URL, RELEASES_PAGE_URL

MIN_VALID_EXE_BYTES = 1_048_576


def parse_version(text: str) -> tuple[int, ...]:
    cleaned = (text or "").strip().lstrip("vV")
    parts = [int(tok) for tok in re.findall(r"\d+", cleaned)]
    return tuple(parts) if parts else (0,)


def normalize_version_text(text: str) -> str:
    cleaned = (text or "").strip().lstrip("vV")
    return cleaned or "0.0.0"


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    p_latest = list(parse_version(latest))
    p_current = list(parse_version(current))
    max_len = max(len(p_latest), len(p_current))
    p_latest.extend([0] * (max_len - len(p_latest)))
    p_current.extend([0] * (max_len - len(p_current)))
    return tuple(p_latest) > tuple(p_current)


def fetch_latest_release(api_url: str = RELEASES_API_URL, timeout: float = 3.0) -> dict | None:
    """GitHub Releases API'den son sürümü sorgular; hata veya çevrimdışı durumda sessizce None döner."""
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Sayfa/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=min(3.0, float(timeout))) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None

    tag = str(payload.get("tag_name") or "").strip()
    if not tag:
        return None

    download_url = ""
    for asset in payload.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        if name == "sayfa.exe" or name.endswith(".exe"):
            download_url = str(asset.get("browser_download_url") or "")
            if name == "sayfa.exe":
                break

    return {
        "tag_name": tag,
        "version": normalize_version_text(tag),
        "html_url": str(payload.get("html_url") or RELEASES_PAGE_URL),
        "download_url": download_url,
    }


class UpdateCheckerThread(QThread):
    update_available = Signal(dict)
    up_to_date = Signal(str)
    check_failed = Signal()

    def __init__(self, api_url: str = RELEASES_API_URL, current_version: str = APP_VERSION, parent=None):
        super().__init__(parent)
        self.api_url = api_url
        self.current_version = current_version

    def run(self):
        info = fetch_latest_release(self.api_url, timeout=3.0)
        if info is None:
            self.check_failed.emit()
            return
        if is_newer_version(info["version"], self.current_version):
            self.update_available.emit(info)
        else:
            self.up_to_date.emit(info["version"])


class UpdateDownloadThread(QThread):
    progress = Signal(int)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, download_url: str, target_path: str | Path | None = None, parent=None):
        super().__init__(parent)
        self.download_url = download_url
        self.target_path = Path(target_path) if target_path else (Path(tempfile.gettempdir()) / "Sayfa_update.exe")

    def run(self):
        req = urllib.request.Request(
            self.download_url,
            headers={"User-Agent": f"Sayfa/{APP_VERSION}"},
        )
        try:
            self.target_path.parent.mkdir(parents=True, exist_ok=True)
            part_path = self.target_path.with_suffix(".part")
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with part_path.open("wb") as out:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            self.progress.emit(min(99, int(downloaded * 100 / total)))

            if downloaded <= MIN_VALID_EXE_BYTES:
                part_path.unlink(missing_ok=True)
                self.failed.emit("İndirilen dosya geçersiz veya eksik.")
                return

            part_path.replace(self.target_path)
            self.progress.emit(100)
            self.completed.emit(str(self.target_path))
        except Exception as exc:
            self.target_path.with_suffix(".part").unlink(missing_ok=True)
            self.failed.emit(str(exc) or type(exc).__name__)


def apply_windows_self_update(new_exe_path: str | Path, current_exe: str | Path | None = None) -> Path:
    """Uygulama kapandıktan 1 saniye sonra mevcut Sayfa.exe dosyasını yenisiyle değiştirir ve başlatır."""
    new_path = Path(new_exe_path).resolve()
    target = Path(current_exe or sys.executable).resolve()
    bat_path = Path(tempfile.gettempdir()) / "sayfa_self_update.bat"
    script = (
        "@echo off\r\n"
        "ping 127.0.0.1 -n 2 >nul\r\n"
        ":retry\r\n"
        f'move /y "{new_path}" "{target}" >nul 2>&1\r\n'
        "if errorlevel 1 (\r\n"
        "  ping 127.0.0.1 -n 2 >nul\r\n"
        "  goto retry\r\n"
        ")\r\n"
        f'start "" "{target}"\r\n'
        'del "%~f0"\r\n'
    )
    bat_path.write_text(script, encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(["cmd.exe", "/c", str(bat_path)], creationflags=flags)
    return bat_path
