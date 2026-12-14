import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import pymupdf as fitz
from PIL import Image

from converters.jobs import assemble, convert_to_folder
from converters.registry import AUDIO, DOCUMENT, IMAGE, RASTER, VIDEO


class FormatChecks(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.output = self.root / "çıktılar"
        self.output.mkdir()
        self.image = self.root / "işaret.png"
        Image.new("RGB", (90, 60), "#876dbc").save(self.image)

    def convert(self, source, fmt):
        return Path(convert_to_folder(source, self.output, fmt)[0])

    def test_images(self):
        from converters.image_ops import open_image_any
        for fmt in IMAGE:
            with self.subTest(fmt=fmt):
                output = self.image if fmt == "png" else self.convert(self.image, fmt)
                with open_image_any(output) as image:
                    self.assertGreater(image.width, 0)
                    self.assertGreater(image.convert("RGB").getpixel((image.width//2,image.height//2))[0], 65)
                if fmt != "png":
                    with Image.open(self.convert(output, "png")) as roundtrip:
                        self.assertGreater(roundtrip.width, 0)
        ico = self.root / "küçük.png"
        Image.new("RGB", (5, 8)).save(ico)
        with Image.open(self.convert(ico, "ico")) as icon:
            self.assertEqual(icon.size, (16, 16))

    def test_pdf(self):
        source = self.root / "iki sayfa.pdf"
        assemble([self.image, self.image], source)
        with fitz.open(source) as document:
            self.assertEqual(len(document), 2)
        for fmt in RASTER:
            with self.subTest(fmt=fmt):
                outputs = convert_to_folder(source, self.output, fmt)
                self.assertEqual(len(outputs), 2)
                with Image.open(outputs[-1]) as im:
                    im.verify()
        for output in convert_to_folder(source, self.output, "split"):
            with fitz.open(output) as part:
                self.assertEqual(len(part), 1)
        with fitz.open(self.convert(source, "compress")) as reduced:
            self.assertEqual(len(reduced), 2)
        with fitz.open(self.convert(self.image, "pdf")) as doc:
            self.assertEqual(len(doc), 1)

    def test_documents(self):
        source = self.root / "Çalışma notları.txt"
        phrase = "Görüşme için özgün belge"
        source.write_text(phrase, encoding="utf-8")
        for fmt in [*DOCUMENT, "pdf"]:
            if fmt == "txt":
                continue
            with self.subTest(fmt=fmt):
                converted = self.convert(source, fmt)
                if fmt == "doc":
                    self.assertTrue(converted.read_bytes().startswith(bytes.fromhex("d0cf11e0a1b11ae1")))
                restored = self.convert(converted, "txt")
                self.assertIn(phrase, restored.read_text(encoding="utf-8").strip())
        with fitz.open() as doc:
            doc.new_page().insert_text((72, 72), "StudioPDF")
            pdf = self.root / "metin.pdf"
            doc.save(pdf)
        for fmt in ("docx", "md"):
            converted = self.convert(pdf, fmt)
            self.assertIn("StudioPDF", self.convert(converted, "txt").read_text(encoding="utf-8"))

    def test_data(self):
        from converters.data_ops import read_data_as_df
        source = self.root / "tablo.csv"
        source.write_text("name,count\nİzmir,2\nBursa,3\n", encoding="utf-8")
        for fmt in ("xlsx", "tsv", "json", "xml", "yaml", "parquet"):
            with self.subTest(fmt=fmt):
                converted = self.convert(source, fmt)
                restored = read_data_as_df(self.convert(converted, "csv"))
                self.assertEqual(list(restored["name"]), ["İzmir", "Bursa"])
                self.assertEqual(list(restored["count"]), [2, 3])

    def test_archives(self):
        source = self.root / "kitap.zip"
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("alt/not.txt", "sample")
            archive.writestr("boş/", "")
        for fmt in ("tar", "tar.gz", "7z"):
            with self.subTest(fmt=fmt):
                converted = self.convert(source, fmt)
                with zipfile.ZipFile(self.convert(converted, "zip")) as archive:
                    self.assertEqual(archive.read("alt/not.txt"), b"sample")
                    self.assertIn("boş/", archive.namelist())

    def test_media(self):
        from converters.media_ops import get_ffmpeg_exe
        ffmpeg = get_ffmpeg_exe()
        video = self.root / "klip.mp4"
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=s=96x64:d=0.5",
                        "-f", "lavfi", "-i", "sine=duration=0.5", "-shortest", str(video)], check=True)
        for fmt in [*VIDEO, *AUDIO]:
            if fmt == "mp4":
                continue
            with self.subTest(fmt=fmt):
                output = self.convert(video, fmt)
                target = "wav" if fmt in AUDIO and fmt != "wav" else "mp4"
                restored = self.convert(output, target)
                subprocess.run([ffmpeg, "-v", "error", "-i", str(restored), "-f", "null", "-"], check=True)
        for fmt in VIDEO:
            with self.subTest(audio_to=fmt):
                converted = self.convert(self.output / "klip.wav", fmt)
                subprocess.run([ffmpeg, "-v", "error", "-i", str(converted), "-f", "null", "-"], check=True)


if __name__ == "__main__":
    unittest.main()
