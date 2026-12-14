import json
import sys
import tempfile
import traceback
from pathlib import Path


def worker(request, response):
    try:
        from converters.jobs import assemble, convert_to_folder
        job = json.loads(Path(request).read_text(encoding="utf-8"))
        if job["action"] == "assemble":
            paths = assemble(job["sources"], job["destination"])
        else:
            paths = convert_to_folder(job["sources"][0], job["destination"], job["target"])
        data = {"files": paths}
    except Exception as exc:
        data = {"error": str(exc) or type(exc).__name__}
    Path(response).write_text(json.dumps(data), encoding="utf-8")
    return int("error" in data)


def self_test(report_path):
    """Frozen Sayfa.exe icinden GUI, PDF studyosu ve birlestirme akislarini dogrular."""
    checks = []
    try:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import numpy as np
        import pymupdf as fitz
        from PIL import Image, ImageDraw
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QMessageBox
        from unittest.mock import patch

        from converters.jobs import assemble
        from studio.chrome import RecentStore
        from studio.config_manager import ConfigManager
        from studio.window import Window, application

        app = application(theme_name="dark", language="tr")
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")

        with tempfile.TemporaryDirectory(prefix="Sayfa-selftest-") as work:
            root = Path(work)
            cfg_path = root / "ayarlar.json"
            window = Window(
                recent_store=RecentStore(root / "recent.json"),
                config_manager=ConfigManager(cfg_path),
            )
            window.show()
            app.processEvents()
            try:
                assert window.windowTitle() == "Sayfa"
                assert not window.windowIcon().isNull()
                checks.append("window_init")

                # Ayarlar sekmesi: tema & dil canli gecisi ve kalicilik
                window.navigate(4)
                window.settings.light_btn.click()
                window.settings.en_btn.click()
                app.processEvents()
                assert "#F6F8FA" in app.styleSheet()
                assert window.buttons[4].text() == "Settings"
                saved_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                assert saved_cfg == {"theme": "light", "language": "en"}
                window.settings.dark_btn.click()
                window.settings.tr_btn.click()
                app.processEvents()
                assert "#0F1115" in app.styleSheet()
                assert window.buttons[4].text() == "Ayarlar"
                checks.append("settings_theme_language")

                source_pdf = root / "ornek.pdf"
                with fitz.open() as doc:
                    page = doc.new_page(width=480, height=620)
                    page.insert_text(
                        (50, 80),
                        "KORUNACAK METIN",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=15,
                    )
                    page.insert_text(
                        (50, 120),
                        "DEGISTIRILECEK SATIR",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=15,
                    )
                    doc.save(source_pdf)

                editor = window.editor
                window.navigate(2)
                editor.load(str(source_pdf))
                app.processEvents()
                assert editor.model is not None

                # Metin duzenleme + silme
                line = next(item for item in editor.model.lines(0) if "DEGISTIRILECEK" in item["text"])
                editor.model.change_text(0, line, "Guncel Turkce ğüşiöç", 15, "#1E293B")
                assert "Guncel Turkce" in editor.model.doc[0].get_text()
                checks.append("pdf_text_edit")

                # .webp ve .png gorsel ekleme + silme + geri alma
                webp_path = root / "foto.webp"
                png_path = root / "logo.png"
                Image.new("RGB", (90, 60), "#3B82F6").save(webp_path, format="WEBP")
                Image.new("RGB", (60, 40), "#10B981").save(png_path, format="PNG")

                editor.start_image_placement(str(webp_path))
                assert editor.image_placer is not None
                assert editor.confirm_image_placement()
                assert len(editor.model.images(0)) == 1

                img_item = editor.model.images(0)[0]
                editor.model.delete_image(0, img_item["xref"], img_item["bbox"])
                assert len(editor.model.images(0)) == 0
                assert "KORUNACAK METIN" in editor.model.doc[0].get_text()
                editor.history(False)
                assert len(editor.model.images(0)) == 1
                checks.append("pdf_image_insert_delete_undo")

                # Cizgi, dolgulu dikdortgen ve ok + silme + geri alma
                editor.activate_tool("line")
                editor.apply_shape(QPointF(50, 260), QPointF(240, 260))
                editor.activate_tool("rect")
                editor.draw_bar.set_fill_color("#3B82F6")
                editor.apply_shape(QPointF(50, 290), QPointF(200, 350))
                editor.activate_tool("arrow")
                editor.apply_shape(QPointF(50, 390), QPointF(220, 390))
                draw_count = len(editor.model.drawings(0))
                assert draw_count >= 4

                first_draw = editor.model.drawings(0)[0]
                editor.model.delete_drawing(0, first_draw["bbox"], first_draw["width"])
                assert len(editor.model.drawings(0)) == draw_count - 1
                assert "KORUNACAK METIN" in editor.model.doc[0].get_text()
                editor.history(False)
                assert len(editor.model.drawings(0)) == draw_count
                checks.append("pdf_shapes_delete_undo")

                # Taranmis PDF uzerinde Bolge Temizle
                scan_png = root / "scan.png"
                scan_img = Image.new("RGB", (320, 200), (242, 236, 220))
                ImageDraw.Draw(scan_img).line([(40, 120), (260, 120)], fill=(15, 15, 15), width=6)
                scan_img.save(scan_png)
                scan_pdf = root / "scan.pdf"
                with fitz.open() as sdoc:
                    spage = sdoc.new_page(width=320, height=200)
                    spage.insert_image(spage.rect, filename=str(scan_png))
                    spage.insert_text((40, 60), "TARAMA METNI", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=16)
                    sdoc.save(scan_pdf)
                with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                    editor.load(str(scan_pdf))
                editor.activate_tool("clean_region")
                editor.apply_region(QRectF(35, 110, 230, 22))
                assert "TARAMA METNI" in editor.model.doc[0].get_text()
                pix = editor.model.doc[0].get_pixmap(clip=fitz.Rect(50, 114, 240, 126), colorspace=fitz.csRGB, alpha=False)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                assert int(arr.min()) > 200
                checks.append("pdf_clean_region")

                # PDF kaydetme ve disari aktarma + birlestirme
                saved_pdf = root / "kayit.pdf"
                editor.model.save(saved_pdf)
                assert saved_pdf.is_file() and saved_pdf.stat().st_size > 0

                merged_pdf = root / "birlesik.pdf"
                assembled = assemble([str(source_pdf), str(png_path)], str(merged_pdf))
                assert len(assembled) == 1 and Path(assembled[0]).is_file()
                with fitz.open(merged_pdf) as mdoc:
                    assert len(mdoc) == 2
                checks.append("pdf_save_and_merge")
            finally:
                with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                    window.close()

        payload = {"ok": True, "checks": checks}
    except Exception as exc:
        payload = {"ok": False, "error": str(exc) or type(exc).__name__, "traceback": traceback.format_exc(), "checks": checks}
    Path(report_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        sys.exit(worker(*sys.argv[2:]))
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    from studio.window import launch
    sys.exit(launch())
