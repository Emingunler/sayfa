"""Run against the built executable with python -m unittest tests.test_package."""
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import pefile
import pymupdf as fitz
from PIL import Image
from PyInstaller.archive.readers import CArchiveReader


EXE = Path(
    os.environ.get("SAYFA_TEST_EXE")
    or os.environ.get("STUDIOPDF_TEST_EXE")
    or Path(__file__).resolve().parents[1] / "dist" / "Sayfa.exe"
)


@unittest.skipUnless(EXE.is_file(), "Önce Windows paketini oluşturun.")
class PackageChecks(unittest.TestCase):
    def test_windows_resources(self):
        image = pefile.PE(str(EXE), fast_load=True)
        try:
            self.assertEqual(image.OPTIONAL_HEADER.Subsystem, 2)
            image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
            self.assertIn(14, [entry.id for entry in image.DIRECTORY_ENTRY_RESOURCE.entries])
        finally:
            image.close()
        archive = CArchiveReader(str(EXE))
        names = [key.replace("\\", "/").lower() for key in archive.toc]
        for resource in ("assets/app.ico", "assets/logo.png", "writer.zip", "pandoc.exe", "qwindows.dll", "qt6svg.dll"):
            self.assertTrue(any(key.endswith(resource) for key in names), resource)
        self.assertTrue(any("ffmpeg-" in key and key.endswith(".exe") for key in names))
        pure = archive.open_embedded_archive("PYZ.pyz")
        for excluded in ("fastapi", "uvicorn", "webview", "cv2"):
            self.assertNotIn(excluded, pure.toc)
        self.assertFalse(any("qtwebengine" in key for key in names))
        self.assertFalse(any(key.startswith("models/") or key.startswith("engines/") for key in names))

    def test_bundled_workers(self):
        with tempfile.TemporaryDirectory(prefix="Sayfa-paket-test-") as work:
            root = Path(work)
            folder = root / "çıktı"
            folder.mkdir()
            request, response = root / "istek.json", root / "sonuç.json"
            env = os.environ.copy()
            for key in ("PYTHONPATH", "STUDIOPDF_WRITER", "IMAGEIO_FFMPEG_EXE", "PYPANDOC_PANDOC"):
                env.pop(key, None)
            env["PATH"] = os.pathsep.join([str(Path(env["WINDIR"]) / "System32"), env["WINDIR"]])

            def convert(source, target):
                request.write_text(json.dumps(dict(action="convert", sources=[str(source)],
                                                   destination=str(folder), target=target)), encoding="utf-8")
                response.unlink(missing_ok=True)
                result = subprocess.run([EXE, "--worker", request, response], env=env, cwd=root, timeout=240)
                self.assertTrue(response.exists(), f"{source.name} -> {target}: {result.returncode}")
                payload = json.loads(response.read_text(encoding="utf-8"))
                self.assertNotIn("error", payload, payload)
                return Path(payload["files"][0])

            source = root / "Görüşme.txt"
            source.write_text("İstanbul çalışma notları", encoding="utf-8")
            binary = convert(source, "doc")
            self.assertTrue(binary.read_bytes().startswith(bytes.fromhex("d0cf11e0")))
            with fitz.open(convert(binary, "pdf")) as pdf:
                self.assertIn("İstanbul çalışma notları", pdf[0].get_text())
            image = root / "Örnek.png"
            Image.new("RGB", (64, 36), "#7372ac").save(image)
            heic = convert(image, "heic")
            svg = convert(heic, "svg")
            self.assertIn("<path", svg.read_text(encoding="utf-8"))
            csv = root / "örnek.csv"
            csv.write_text("şehir,sayı\nİzmir,2\n", encoding="utf-8")
            parquet = convert(csv, "parquet")
            self.assertEqual(parquet.read_bytes()[:4], b"PAR1")
            from openpyxl import load_workbook
            sheet = load_workbook(convert(parquet, "xlsx"), read_only=True)
            self.assertEqual(list(sheet.active.values)[1], ("İzmir", 2))
            sheet.close()
            archive = root / "örnek.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.write(csv, csv.name)
            self.assertTrue(convert(archive, "7z").read_bytes().startswith(b"7z"))
            import wave
            wav = root / "örnek.wav"
            with wave.open(str(wav), "wb") as stream:
                stream.setparams((1, 2, 16000, 0, "NONE", ""))
                stream.writeframes(bytes(8000))
            self.assertGreater(convert(wav, "mp3").stat().st_size, 100)


if __name__ == "__main__":
    unittest.main()
