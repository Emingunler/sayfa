import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from PySide6.QtCore import QThread, Signal


def worker_command(request, response):
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(Path(__file__).resolve().parents[1] / "main.py"))
    return [*command, "--worker", str(request), str(response)]


class JobThread(QThread):
    progress = Signal(int, str)
    result = Signal(list, list)

    def __init__(self, jobs, parent):
        super().__init__(parent)
        self.jobs = jobs

    def run(self):
        outputs, errors = [], []
        try:
            with tempfile.TemporaryDirectory(prefix="Sayfa-") as work:
                for index, job in enumerate(self.jobs):
                    title = Path(job["sources"][0]).name
                    self.progress.emit(index, title)
                    request = Path(work) / "istek.json"
                    response = Path(work) / "sonuc.json"
                    response.unlink(missing_ok=True)
                    request.write_text(json.dumps(job), encoding="utf-8")
                    # MuPDF has process-global state. Keep it apart from the active editor.
                    result = subprocess.run(worker_command(request, response),
                                            creationflags=subprocess.CREATE_NO_WINDOW)
                    if response.is_file():
                        data = json.loads(response.read_text(encoding="utf-8"))
                        if "error" in data:
                            errors.append(f"{title} — {data['error']}")
                        else:
                            outputs.extend(data["files"])
                    else:
                        errors.append(f"{title} — İşlem beklenmedik biçimde durdu ({result.returncode}).")
        except Exception as exc:
            errors.append(str(exc))
        self.result.emit(outputs, errors)
