import json
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QMimeData, QPoint, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLabel, QMessageBox

from studio.chrome import RecentStore
from studio.config_manager import ConfigManager
from studio.window import Window, application


class DesktopChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application(theme_name="dark", language="tr")
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config_path = self.root / "ayarlar.json"
        self.window = Window(
            recent_store=RecentStore(self.root / "recent.json"),
            config_manager=ConfigManager(self.config_path),
            auto_check_updates=False,
        )
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_window)
        self.png = self.root / "imza.png"
        Image.new("RGB", (40, 25), "teal").save(self.png)

    def close_window(self):
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            self.window.close()

    def wait_for(self, page):
        deadline = time.monotonic() + 90
        while page.thread and time.monotonic() < deadline:
            QTest.qWait(30)
        self.assertIsNone(page.thread)

    def test_checkbox_actions_on_both_lists(self):
        for page, section in ((self.window.convert, 1), (self.window.merge, 3)):
            self.window.navigate(section)
            page.add_files([self.png] * 4)
            page.list.setFocus()
            checks = list(page.checks())
            checks[0].click()
            checks[2].click()
            if page.merge:
                page.list.setCurrentRow(0)
                page.move(1)
                self.assertEqual([c.isChecked() for c in page.checks()], [False, True, True, False])
            page.select_button.menu().actions()[0].trigger()
            self.assertEqual(sum(c.isChecked() for c in page.checks()), 2)
            page.list.setCurrentRow(next(i for i, c in enumerate(page.checks()) if not c.isChecked()))
            QTest.keyClick(page.list, Qt.Key_Delete)
            self.assertEqual(page.list.count(), 2)
            self.assertFalse(any(c.isChecked() for c in page.checks()))
            QTest.keyClick(page.list, Qt.Key_A, Qt.ControlModifier)
            self.assertTrue(all(c.isChecked() for c in page.checks()))
            page.select_button.click()
            self.assertFalse(any(c.isChecked() for c in page.checks()))
            page.select_button.click()
            page.remove_button.click()
            self.assertEqual(page.list.count(), 0)
            page.add_files([self.png] * 2)
            page.clear_files()
            self.assertEqual(page.stack.currentIndex(), 0)
            self.assertTrue(self.png.is_file())

    def test_navigation_drop_background_and_merge(self):
        w = self.window
        QTest.mouseClick(w.home.quick_buttons[1], Qt.LeftButton)
        self.assertEqual(w.stack.currentIndex(), 1)
        QTest.mouseClick(w.toggle, Qt.LeftButton)
        self.assertFalse(w.expanded)
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(self.png))])
        enter = QDragEnterEvent(QPoint(10, 10), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        w.convert.dragEnterEvent(enter)
        self.assertTrue(enter.isAccepted())
        event = QDropEvent(QPointF(10, 10), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        w.convert.dropEvent(event)
        self.assertEqual(w.convert.list.count(), 1)
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root)):
            QTest.mouseClick(w.convert.start, Qt.LeftButton)
        self.wait_for(w.convert)
        self.assertTrue((self.root / "imza.jpg").is_file(), w.convert.status.text())
        QTest.mouseClick(w.buttons[3], Qt.LeftButton)
        target = self.root / "son.pdf"
        w.merge.add_files([str(self.png), str(self.root / "imza.jpg")])
        w.merge.list.setCurrentRow(1)
        w.merge.move(-1)
        self.assertTrue(w.merge.list.item(0).data(Qt.UserRole).endswith(".jpg"))
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")):
            QTest.mouseClick(w.merge.start, Qt.LeftButton)
        self.wait_for(w.merge)
        with fitz.open(target) as doc:
            self.assertEqual(len(doc), 2)

    def test_bento_smart_drop_palette_and_toast(self):
        w = self.window
        pdf_path = self.root / "akilli.pdf"
        with fitz.open() as doc:
            doc.new_page().insert_text((50, 70), "Akıllı Kart")
            doc.save(pdf_path)

        pdf_mime = QMimeData()
        pdf_mime.setUrls([QUrl.fromLocalFile(str(pdf_path))])
        drop_pdf = QDropEvent(QPointF(20, 20), Qt.CopyAction, pdf_mime, Qt.LeftButton, Qt.NoModifier)
        w.home.drop_card.dropEvent(drop_pdf)
        self.app.processEvents()
        self.assertEqual(w.stack.currentIndex(), 2)
        self.assertIsNotNone(w.editor.model)
        self.assertEqual(w.editor.model.path, pdf_path)

        w.editor.close_document()
        w.navigate(0)
        png_mime = QMimeData()
        png_mime.setUrls([QUrl.fromLocalFile(str(self.png))])
        drop_png = QDropEvent(QPointF(20, 20), Qt.CopyAction, png_mime, Qt.LeftButton, Qt.NoModifier)
        w.home.drop_card.dropEvent(drop_png)
        self.app.processEvents()
        self.assertEqual(w.stack.currentIndex(), 1)
        self.assertEqual(w.convert.list.count(), 1)

        palette = w.create_palette()
        try:
            palette.input.setText("Birleştir")
            self.app.processEvents()
            self.assertGreaterEqual(palette.results.count(), 1)
            palette.accept_item(palette.results.item(0))
            palette._chosen["callback"]()
            self.assertEqual(w.stack.currentIndex(), 3)
        finally:
            palette.close()
            palette.deleteLater()

        w.notify("İşlem başarıyla tamamlandı", "success")
        self.app.processEvents()
        self.assertEqual(len(w.toast.cards), 1)

        self.assertTrue(w.expanded)
        w.collapse()
        self.assertFalse(w.expanded)
        w.collapse()
        self.assertTrue(w.expanded)

    def test_turkish_text_delete_replace_and_insert(self):
        for rotation in (0, 90):
            with self.subTest(rotation=rotation):
                source = self.root / f"turkce_{rotation}.pdf"
                with fitz.open() as doc:
                    page = doc.new_page()
                    page.insert_text(
                        (50, 80),
                        "SİLİNECEK SATIR",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=14,
                    )
                    page.insert_text(
                        (50, 120),
                        "DEĞİŞECEK METİN",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=14,
                    )
                    page.insert_text(
                        (50, 160),
                        "KORUNACAK İFADE",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=14,
                    )
                    page.insert_text(
                        (50, 200),
                        "KAPATILACAK ALAN",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=14,
                    )
                    if rotation:
                        page.set_rotation(rotation)
                    doc.new_page().insert_text((30, 50), "İkinci Sayfa", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1")
                    doc.save(source)

                editor = self.window.editor
                self.window.navigate(2)
                try:
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                        editor.choose()
                    self.app.processEvents()
                    m = editor.model

                    def click_at(x, y):
                        point = fitz.Point(x, y) * m.doc[editor.index].rotation_matrix
                        pos = editor.view.mapFromScene(QPointF(point.x, point.y))
                        QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)

                    click_at(70, 75)
                    self.assertIn("SİLİNECEK", editor.text.toPlainText())
                    QTest.mouseClick(editor.delete_button, Qt.LeftButton)
                    self.assertNotIn("SİLİNECEK", m.doc[0].get_text())
                    self.assertIn("DEĞİŞECEK", m.doc[0].get_text())

                    click_at(70, 115)
                    self.assertIn("DEĞİŞECEK", editor.text.toPlainText())
                    editor.text.setPlainText("Yeni İçerik ğüşiöçĞÜŞİÖÇ")
                    editor.size.setValue(16)
                    editor.set_color("#336699")
                    self.assertTrue(editor.apply())
                    text_after_replace = m.doc[0].get_text()
                    self.assertNotIn("DEĞİŞECEK", text_after_replace)
                    self.assertIn("Yeni İçerik ğüşiöçĞÜŞİÖÇ", text_after_replace)
                    self.assertIn("KORUNACAK İFADE", text_after_replace)

                    editor.history(False)
                    self.assertIn("DEĞİŞECEK", m.doc[0].get_text())
                    editor.history(True)
                    self.assertIn("Yeni İçerik", m.doc[0].get_text())

                    editor.place("text")
                    click_at(90, 240)
                    editor.text.setPlainText("Eklenen Türkçe ğüşiöçĞÜŞİÖÇ")
                    self.assertTrue(editor.apply())

                    editor.set_tool("whiteout")
                    r = fitz.Rect(45, 185, 220, 210) * m.doc[0].rotation_matrix
                    r = r.normalize()
                    editor.apply_region(QRectF(r.x0, r.y0, r.width, r.height))
                    self.assertNotIn("KAPATILACAK", m.doc[0].get_text())

                    editor.set_tool("highlight")
                    hr = fitz.Rect(45, 145, 210, 168) * m.doc[0].rotation_matrix
                    hr = hr.normalize()
                    editor.apply_region(QRectF(hr.x0, hr.y0, hr.width, hr.height))

                    editor.place("signature", str(self.png))
                    click_at(120, 280)
                    self.assertTrue(m.doc[0].get_images())

                    with patch.object(QInputDialog, "getText", return_value=("Taslak", True)):
                        editor.watermark()

                    editor.page_action("rotate")
                    self.assertEqual(m.doc[0].rotation, (rotation + 90) % 360)
                    editor.page_action("down")
                    self.assertEqual(editor.index, 1)
                    editor.thumbs.setCurrentRow(0)
                    self.assertIn("İkinci", m.doc[0].get_text())
                    editor.page_action("delete")

                    dest = self.root / f"duzenlendi_{rotation}.pdf"
                    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                        self.assertTrue(editor.save())

                    with fitz.open(dest) as doc:
                        self.assertEqual(len(doc), 1)
                        final_text = doc[0].get_text()
                        for expected in ("KORUNACAK İFADE", "Yeni İçerik ğüşiöçĞÜŞİÖÇ", "Eklenen Türkçe ğüşiöçĞÜŞİÖÇ", "Taslak"):
                            self.assertIn(expected, final_text)
                        for removed in ("SİLİNECEK", "DEĞİŞECEK", "KAPATILACAK", "İkinci"):
                            self.assertNotIn(removed, final_text)
                        self.assertTrue(doc[0].get_images())
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

    def test_editor_close_button_resets_state(self):
        source = self.root / "kapatma.pdf"
        with fitz.open() as doc:
            doc.new_page().insert_text((50, 80), "Kapatma Testi")
            doc.save(source)
        editor = self.window.editor
        self.window.navigate(2)
        self.assertFalse(editor.close_button.isEnabled())
        self.assertFalse(editor.save_button.isEnabled())
        self.assertFalse(editor.floating.isVisible())
        self.assertEqual(editor.stack.currentIndex(), 0)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
            editor.choose()
        self.app.processEvents()
        self.assertIsNotNone(editor.model)
        self.assertTrue(editor.close_button.isEnabled())
        self.assertTrue(editor.save_button.isEnabled())
        self.assertTrue(editor.floating.isVisible())
        self.assertEqual(editor.stack.currentIndex(), 1)
        self.assertEqual(editor.thumbs.count(), 1)
        editor.text.setPlainText("Geçici")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            QTest.mouseClick(editor.close_button, Qt.LeftButton)
        self.app.processEvents()
        self.assertIsNone(editor.model)
        self.assertEqual(editor.thumbs.count(), 0)
        self.assertEqual(editor.scene.items(), [])
        self.assertEqual(editor.text.toPlainText(), "")
        self.assertFalse(editor.floating.isVisible())
        self.assertFalse(editor.close_button.isEnabled())
        self.assertFalse(editor.save_button.isEnabled())
        self.assertEqual(editor.stack.currentIndex(), 0)

    def _open_scan_paragraph(self):
        source = self.root / "paragraf.pdf"
        with fitz.open() as raster_doc, fitz.open() as doc:
            raster = raster_doc.new_page(width=380, height=260)
            page = doc.new_page(width=380, height=260)
            lines = (
                (30, 34, "Sampling", 20, "tibo"),
                (30, 70, "A scanned page contains a paragraph of ordinary text", 11, "tiro"),
                (30, 83, "with several printed lines. The reader can edit an ex-", 11, "tiro"),
                (30, 96, "ample in the paragraph and finish the first section", 11, "tiro"),
                (30, 109, "by removing the final words.", 11, "tiro"),
                (50, 122, "Another paragraph starts with an indent.", 11, "tiro"),
                (30, 195, "This is a separate line of text.", 11, "tiro"),
            )
            for x, y, text, size, font in lines:
                for target, mode in ((raster, 0), (page, 3)):
                    target.insert_text((x, y), text, fontname=font, fontsize=size, render_mode=mode)
            page.insert_image(page.rect, pixmap=raster.get_pixmap(matrix=fitz.Matrix(3, 3)), overlay=False)
            doc.save(source)
        self.window.navigate(2)
        editor = self.window.editor
        editor.load(str(source))
        block = next(b for b in editor.blocks if "scanned page" in b["text"])
        self.assertEqual(len(block["lines"]), 4)
        editor.open_inline_block_editor(block, fitz.Point(80, 104))
        return editor

    def test_scan_paragraph_tail_keeps_upper_scan_and_regular_weight(self):
        editor = self._open_scan_paragraph()
        text = editor.text.toPlainText()
        self.assertIn("an example", text)
        self.assertNotIn("\n", text)
        self.assertNotIn("Another paragraph", text)
        self.assertNotIn("Sampling", text)
        self.assertEqual(editor.inline_editor.toPlainText(), text)
        self.assertGreater(editor.inline_editor.textCursor().position(), text.index("by removing"))
        self.assertGreater(editor.inline_editor.document().begin().layout().lineCount(), 1)

        def pixels(page):
            pix = page.get_pixmap(matrix=fitz.Matrix(3, 3), colorspace=fitz.csGRAY)
            return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)

        before = pixels(editor.model.doc[0])
        editor.text.setPlainText(text.replace("the final words", "words"))
        with patch.object(editor, "alert", side_effect=AssertionError):
            self.assertTrue(editor.apply())
        after = pixels(editor.model.doc[0])
        self.assertTrue(np.array_equal(before[:99 * 3], after[:99 * 3]))
        self.assertTrue(np.array_equal(before[113 * 3:], after[113 * 3:]))
        self.assertFalse(np.array_equal(before, after))
        traces = [s for s in editor.model.doc[0].get_texttrace() if s["type"] != 3]
        self.assertTrue(traces)
        self.assertTrue(all(s["type"] == 0 and not s["flags"] & 16 for s in traces))
        self.assertNotIn("final words", editor.model.doc[0].get_text())

    def test_scan_paragraph_append_wraps_and_reopens_as_one_paragraph(self):
        editor = self._open_scan_paragraph()
        cursor = editor.inline_editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(" The editor continues automatically and wraps the new text on a new line.")
        with patch.object(editor, "alert", side_effect=AssertionError):
            self.assertTrue(editor.apply())
        result = self.root / "flow.pdf"
        editor.model.save(result)
        editor.load(str(result))
        block = next(b for b in editor.blocks if "scanned page" in b["text"])
        self.assertGreater(len(block["lines"]), 4)
        self.assertIn("continues automatically and wraps the new text on a new line.", block["text"].replace("\xa0", " "))
        self.assertNotIn("Another paragraph", block["text"])
        following = next(b for b in editor.blocks if "Another paragraph" in b["text"])
        self.assertAlmostEqual(following["origin"][1], 122, delta=0.2)
        self.assertLess(block["lines"][-1]["spans"][0]["origin"][1], 114)
        self.assertTrue(all(line["bbox"][2] < 290 for line in block["lines"]))

    def test_scan_single_line_can_grow_in_free_space(self):
        editor = self._open_scan_paragraph()
        block = next(b for b in editor.blocks if "separate" in b["text"])
        editor.open_inline_block_editor(block)
        editor.text.setPlainText("This is a separate line of text and it now needs more room on the page.")
        with patch.object(editor, "alert", side_effect=AssertionError):
            self.assertTrue(editor.apply())
        rows = [s for s in editor.model.doc[0].get_texttrace() if s["type"] == 0]
        self.assertGreater(len(rows), 1)
        self.assertTrue(all(s["size"] > 10 and s["bbox"][2] <= block["bbox"][2] + 0.5 for s in rows))

    def _open_dense_scan(self):
        # Gerçek taramalardaki gibi görünmez kelime kutuları üst üste biner.
        source = self.root / "siki_tarama.pdf"
        with fitz.open() as raster_doc, fitz.open() as doc:
            raster = raster_doc.new_page(width=320, height=120)
            page = doc.new_page(width=320, height=120)
            for target, mode in ((raster, 0), (page, 3)):
                for y, text in ((48, "Keep the upper line with descending glyphs."),
                                (72, "Keep the lower line in its original position.")):
                    target.insert_text((24, y), text, fontname="tiro", fontsize=11, render_mode=mode)
                x = 24
                for text, size in (("First part ", 10.8), ("middle ", 11.0), ("last part", 10.7)):
                    target.insert_text((x, 60), text, fontname="tiro", fontsize=size, render_mode=mode)
                    x += fitz.get_text_length(text, fontname="tiro", fontsize=size)
            page.insert_image(page.rect, pixmap=raster.get_pixmap(matrix=fitz.Matrix(4, 4)), overlay=False)
            doc.save(source)
        self.window.navigate(2)
        editor = self.window.editor
        editor.load(str(source))
        block = next(b for b in editor.blocks if "middle" in b["text"])
        self.assertTrue(block["is_scanned"])
        self.assertEqual(len(block["lines"][0]["spans"]), 3)
        editor.open_inline_block_editor(block)
        return editor

    def test_dense_scan_preserves_neighbor_pixels_and_baseline(self):
        editor = self._open_dense_scan()

        def pixels(page):
            pix = page.get_pixmap(matrix=fitz.Matrix(4, 4), colorspace=fitz.csGRAY)
            return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)

        before = pixels(editor.model.doc[0])
        editor.text.setPlainText("First part edited last part")
        with patch.object(editor, "alert", side_effect=AssertionError):
            self.assertTrue(editor.apply())
        dest = self.root / "satir.pdf"
        editor.model.save(dest)
        with fitz.open(dest) as saved:
            page = saved[0]
            after = pixels(page)
            self.assertTrue(np.array_equal(before[:51 * 4], after[:51 * 4]))
            self.assertTrue(np.array_equal(before[63 * 4:], after[63 * 4:]))
            self.assertTrue(np.array_equal(before[:, :60 * 4], after[:, :60 * 4]))
            self.assertTrue(np.array_equal(before[:, 102 * 4:], after[:, 102 * 4:]))
            self.assertFalse(np.array_equal(before, after))
            text = page.get_text().replace("\xa0", " ")
            self.assertNotIn("middle", text)
            self.assertIn("First part edited last part", text)
            visible = [s for s in page.get_texttrace() if s["type"] == 0 and s["chars"]]
            self.assertTrue(visible)
            self.assertAlmostEqual(visible[0]["chars"][0][2][1], 60, delta=0.5)

    def test_scan_overflow_does_not_damage_original_line(self):
        editor = self._open_dense_scan()
        before = editor.model.doc[0].get_pixmap().samples
        editor.text.setPlainText("First part\nSecond line")
        with patch.object(editor, "alert") as alert:
            self.assertFalse(editor.apply())
            alert.assert_called_once()
        self.assertTrue(editor.pending())
        self.assertFalse(editor.model.dirty)
        self.assertEqual(before, editor.model.doc[0].get_pixmap().samples)

    def test_panel_contrast_is_preview_only_in_both_themes(self):
        editor = self._open_dense_scan()
        self.assertEqual(editor.color, "#000000")
        overlays = editor.text.extraSelections()
        self.assertEqual(len(overlays), 1)
        self.assertEqual(overlays[0].cursor.selectedText(), editor.text.toPlainText())
        self.assertGreater(overlays[0].format.foreground().color().lightness(), 180)
        self.window.apply_theme("light", persist=False)
        try:
            self.assertFalse(editor.text.extraSelections())
            self.assertFalse(editor.pending())
        finally:
            self.window.apply_theme("dark", persist=False)
        self.assertTrue(editor.text.extraSelections())
        editor.text.setPlainText("First part")
        self.assertTrue(editor.apply())
        spans = editor.model.style_runs(0)
        self.assertEqual(next(s for s in spans if "First" in s["text"])["color"], 0)
        self.assertNotIn("middle", editor.model.doc[0].get_text())

    def test_scanned_ocr_pdf_pixel_delete_and_replace(self):
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24)
        for rotation in (0, 90):
            with self.subTest(rotation=rotation):
                scan_img = self.root / f"scan_{rotation}.png"
                img = Image.new("RGB", (620, 420), (245, 240, 225))
                draw = ImageDraw.Draw(img)
                draw.text((50, 50), "TARANMIŞ SİLİNECEK SATIR", fill=(20, 20, 20), font=font)
                draw.text((50, 140), "TARANMIŞ ÇOK UZUN ESKİ SATIR", fill=(20, 20, 20), font=font)
                draw.text((50, 240), "KORUNACAK TARAMA", fill=(20, 20, 20), font=font)
                img.save(scan_img)

                source = self.root / f"ocr_{rotation}.pdf"
                with fitz.open() as doc:
                    page = doc.new_page(width=620, height=420)
                    page.insert_image(page.rect, filename=str(scan_img))
                    page.insert_text((50, 74), "TARANMIŞ SİLİNECEK SATIR", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=24, render_mode=3)
                    page.insert_text((50, 164), "TARANMIŞ ÇOK UZUN ESKİ SATIR", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=24, render_mode=3)
                    page.insert_text((50, 264), "KORUNACAK TARAMA", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=24, render_mode=3)
                    if rotation:
                        page.set_rotation(rotation)
                    doc.save(source)

                editor = self.window.editor
                self.window.navigate(2)
                try:
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                        editor.choose()
                    self.app.processEvents()
                    m = editor.model

                    def line_rot_rect(needle):
                        line = next(l for l in m.lines(0) if needle in l["text"])
                        return (fitz.Rect(line["bbox"]) * m.doc[0].rotation_matrix).normalize()

                    del_rect = line_rot_rect("SİLİNECEK")
                    rep_rect = line_rot_rect("UZUN ESKİ")
                    keep_rect = line_rot_rect("KORUNACAK")

                    def click_at(x, y):
                        point = fitz.Point(x, y) * m.doc[0].rotation_matrix
                        pos = editor.view.mapFromScene(QPointF(point.x, point.y))
                        QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)

                    before_cache_key = editor.current_pixmap.cacheKey()
                    click_at(110, 65)
                    self.assertIn("SİLİNECEK", editor.text.toPlainText())
                    QTest.mouseClick(editor.delete_button, Qt.LeftButton)
                    self.assertNotEqual(editor.current_pixmap.cacheKey(), before_cache_key)
                    self.assertNotIn("SİLİNECEK", m.doc[0].get_text())

                    pix_del = m.doc[0].get_pixmap(clip=del_rect, colorspace=fitz.csRGB, alpha=False)
                    arr_del = np.frombuffer(pix_del.samples, dtype=np.uint8).reshape(pix_del.height, pix_del.width, 3)
                    self.assertGreater(int(arr_del.min()), 210)

                    click_at(110, 155)
                    self.assertIn("UZUN ESKİ", editor.text.toPlainText())
                    editor.text.setPlainText("Kısa ğüşiöç")
                    self.assertTrue(editor.apply())
                    self.assertNotIn("UZUN ESKİ", m.doc[0].get_text())
                    self.assertIn("Kısa ğüşiöç", m.doc[0].get_text())

                    # Tail of the previously long scanned line must be cleared to background colour.
                    if rotation == 0:
                        tail_clip = fitz.Rect(rep_rect.x0 + rep_rect.width * 0.65, rep_rect.y0 + 2, rep_rect.x1 - 2, rep_rect.y1 - 2)
                    else:
                        tail_clip = fitz.Rect(rep_rect.x0 + 2, rep_rect.y0 + rep_rect.height * 0.65, rep_rect.x1 - 2, rep_rect.y1 - 2)
                    pix_tail = m.doc[0].get_pixmap(clip=tail_clip, colorspace=fitz.csRGB, alpha=False)
                    arr_tail = np.frombuffer(pix_tail.samples, dtype=np.uint8).reshape(pix_tail.height, pix_tail.width, 3)
                    self.assertGreater(int(arr_tail.min()), 210)

                    self.assertIn("KORUNACAK TARAMA", m.doc[0].get_text())
                    pix_keep = m.doc[0].get_pixmap(clip=keep_rect, colorspace=fitz.csRGB, alpha=False)
                    arr_keep = np.frombuffer(pix_keep.samples, dtype=np.uint8).reshape(pix_keep.height, pix_keep.width, 3)
                    self.assertLess(int(arr_keep.min()), 80)
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

    def test_tight_lines_and_exact_background_colors(self):
        # 1. Düz renkli (beyaz, sarı, koyu) ve birbirine temas eden sıkı satırlı vektör PDF'ler
        themes = [
            ("beyaz", (255, 255, 255), (0, 0, 0)),
            ("sari", (255, 245, 157), (25, 25, 25)),
            ("koyu", (20, 24, 36), (235, 240, 250)),
        ]
        editor = self.window.editor
        self.window.navigate(2)
        for name, bg255, fg255 in themes:
            with self.subTest(theme=name):
                source = self.root / f"duz_{name}.pdf"
                bg = tuple(c / 255.0 for c in bg255)
                fg = tuple(c / 255.0 for c in fg255)
                with fitz.open() as doc:
                    page = doc.new_page(width=460, height=280)
                    page.draw_rect(page.rect, color=None, fill=bg)
                    page.insert_text((50, 92), "ÜST SATIR gypşç", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=20, color=fg)
                    page.insert_text((50, 114), "SİLİNECEK ORTA SATIR", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=20, color=fg)
                    page.insert_text((50, 136), "ALT SATIR İÜĞ", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=20, color=fg)
                    doc.save(source)
                try:
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                        editor.choose()
                    self.app.processEvents()
                    m = editor.model
                    mid_line = next(l for l in m.lines(0) if "ORTA SATIR" in l["text"])
                    mid_rect = fitz.Rect(mid_line["bbox"]).normalize()
                    # _sample_background tam arka plan modunu 0 hata ile bulmalı
                    sampled = m._sample_background(m.doc[0], mid_rect)
                    self.assertEqual(tuple(round(c * 255) for c in sampled), bg255)

                    pt = fitz.Point((mid_rect.x0 + mid_rect.x1) / 2, (mid_rect.y0 + mid_rect.y1) / 2)
                    pos = editor.view.mapFromScene(QPointF(pt.x, pt.y))
                    QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)
                    self.assertIn("ORTA SATIR", editor.inline_editor.toPlainText())
                    # Paragraf editörü içinden yalnızca orta satırı kaldırıp Uygula'ya bas
                    cur = editor.inline_editor.textCursor()
                    doc_txt = editor.inline_editor.toPlainText()
                    s_idx = doc_txt.find("SİLİNECEK ORTA SATIR")
                    self.assertGreaterEqual(s_idx, 0)
                    cur.setPosition(s_idx)
                    cur.setPosition(s_idx + len("SİLİNECEK ORTA SATIR"), cur.MoveMode.KeepAnchor)
                    cur.insertText(" ")
                    self.assertTrue(editor.apply())

                    after_text = m.doc[0].get_text().replace("\xa0", " ")
                    self.assertNotIn("ORTA SATIR", after_text)
                    self.assertIn("ÜST SATIR gypşç", after_text)
                    self.assertIn("ALT SATIR İÜĞ", after_text)

                    # Silinen orta satırın iç şeridi tam arka plan RGB rengiyle 0 sapma ile eşleşmeli
                    alt_line = next(l for l in m.lines(0) if "ALT SATIR" in l["text"].replace("\xa0", " "))
                    gap_y = (mid_rect.y0 + mid_rect.y1) * 0.5
                    strip = fitz.Rect(mid_rect.x0 + 2, alt_line["bbox"][3] + 4, mid_rect.x1 - 2, alt_line["bbox"][3] + 10)
                    pix = m.doc[0].get_pixmap(clip=strip, colorspace=fitz.csRGB, alpha=False)
                    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                    max_diff = int(np.abs(arr.astype(np.int32) - np.array(bg255, dtype=np.int32)).max())
                    self.assertEqual(max_diff, 0)
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

        # 2. Renk geçişli ve dokulu taranmış/OCR'lı PDF (rotation=0 ve rotation=90)
        rng = np.random.default_rng(7)
        h, w = 400, 600
        gy = np.linspace(0, 1, h)[:, None]
        gx = np.linspace(0, 1, w)[None, :]
        base = np.zeros((h, w, 3), dtype=np.float32)
        base[:, :, 0] = 248 - 18 * gy - 8 * gx
        base[:, :, 1] = 242 - 12 * gy - 5 * gx
        base[:, :, 2] = 220 + 18 * gy
        noisy = np.clip(base + rng.normal(0, 1.5, base.shape), 0, 255).astype(np.uint8)
        img = Image.fromarray(noisy, "RGB")
        draw = ImageDraw.Draw(img)
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
        draw.text((60, 72), "ÜST SATIR gypşç", fill=(20, 20, 20), font=font)
        draw.text((60, 100), "SİLİNECEK ORTA SATIR", fill=(20, 20, 20), font=font)
        draw.text((60, 128), "ALT SATIR İÜĞ", fill=(20, 20, 20), font=font)
        grad_img = self.root / "grad_scan.png"
        img.save(grad_img)

        for rotation in (0, 90):
            with self.subTest(gradient_rotation=rotation):
                source = self.root / f"grad_ocr_{rotation}.pdf"
                with fitz.open() as doc:
                    page = doc.new_page(width=w, height=h)
                    page.insert_image(page.rect, filename=str(grad_img))
                    page.insert_text((60, 92), "ÜST SATIR gypşç", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=22, render_mode=3)
                    page.insert_text((60, 120), "SİLİNECEK ORTA SATIR", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=22, render_mode=3)
                    page.insert_text((60, 148), "ALT SATIR İÜĞ", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=22, render_mode=3)
                    if rotation:
                        page.set_rotation(rotation)
                    doc.save(source)
                try:
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                        editor.choose()
                    self.app.processEvents()
                    m = editor.model
                    prev_line = next(l for l in m.lines(0) if "ÜST SATIR" in l["text"])
                    mid_line = next(l for l in m.lines(0) if "ORTA SATIR" in l["text"])
                    next_line = next(l for l in m.lines(0) if "ALT SATIR" in l["text"])
                    prev_rot = (fitz.Rect(prev_line["bbox"]) * m.doc[0].rotation_matrix).normalize()
                    mid_unrot = fitz.Rect(mid_line["bbox"]).normalize()
                    mid_rot = (mid_unrot * m.doc[0].rotation_matrix).normalize()
                    next_rot = (fitz.Rect(next_line["bbox"]) * m.doc[0].rotation_matrix).normalize()

                    pt = fitz.Point((mid_unrot.x0 + mid_unrot.x1) / 2, (mid_unrot.y0 + mid_unrot.y1) / 2) * m.doc[0].rotation_matrix
                    pos = editor.view.mapFromScene(QPointF(pt.x, pt.y))
                    QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)
                    self.assertIn("ORTA SATIR", editor.text.toPlainText())
                    QTest.mouseClick(editor.delete_button, Qt.LeftButton)

                    after_text = m.doc[0].get_text()
                    self.assertNotIn("ORTA SATIR", after_text)
                    self.assertIn("ÜST SATIR gypşç", after_text)
                    self.assertIn("ALT SATIR İÜĞ", after_text)

                    for neighbor_rect in (prev_rot, next_rot):
                        npix = m.doc[0].get_pixmap(clip=neighbor_rect, colorspace=fitz.csRGB, alpha=False)
                        narr = np.frombuffer(npix.samples, dtype=np.uint8).reshape(npix.height, npix.width, 3)
                        self.assertLess(int(narr.min()), 80)

                    cpix = m.doc[0].get_pixmap(clip=mid_rot, colorspace=fitz.csRGB, alpha=False)
                    carr = np.frombuffer(cpix.samples, dtype=np.uint8).reshape(cpix.height, cpix.width, 3)
                    if rotation:
                        carr = np.rot90(carr, k=rotation // 90)
                    true_patch = base[int(mid_unrot.y0):int(mid_unrot.y1), int(mid_unrot.x0):int(mid_unrot.x1)]
                    th, tw = min(carr.shape[0], true_patch.shape[0]), min(carr.shape[1], true_patch.shape[1])
                    mae = float(np.abs(carr[:th, :tw].astype(float) - true_patch[:th, :tw]).mean())
                    self.assertLess(mae, 6.0)
                    self.assertGreater(float(np.median(carr)), 215.0)
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

    def test_horizontal_projection_clears_descenders_without_clipping(self):
        h, w = 400, 620
        img = Image.new("RGB", (w, h), (245, 240, 225))
        draw = ImageDraw.Draw(img)
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24)
        draw.text((50, 60), "ÜST SATIR gpqyşç", fill=(20, 20, 20), font=font)
        draw.text((50, 96), "ORTA gpqyşç İÜÖĞ", fill=(20, 20, 20), font=font)
        draw.text((50, 132), "ALT SATIR İÜÖĞ", fill=(20, 20, 20), font=font)
        scan_path = self.root / "proj_scan.png"
        img.save(scan_path)

        editor = self.window.editor
        self.window.navigate(2)
        for rotation in (0, 90):
            with self.subTest(rotation=rotation):
                source = self.root / f"proj_ocr_{rotation}.pdf"
                with fitz.open() as doc:
                    page = doc.new_page(width=w, height=h)
                    page.insert_image(page.rect, filename=str(scan_path))
                    # Deliberately misaligned OCR bboxes (shifted 2pt up) so g/p/q/y/ş/ç tails extend below OCR y1
                    page.insert_text((50, 82), "ÜST SATIR gpqyşç", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=24, render_mode=3)
                    page.insert_text((50, 116), "ORTA gpqyşç İÜÖĞ", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=24, render_mode=3)
                    page.insert_text((50, 152), "ALT SATIR İÜÖĞ", fontfile="C:/Windows/Fonts/segoeui.ttf", fontname="F1", fontsize=24, render_mode=3)
                    if rotation:
                        page.set_rotation(rotation)
                    doc.save(source)
                try:
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                        editor.choose()
                    self.app.processEvents()
                    m = editor.model

                    prev_line = next(l for l in m.lines(0) if "ÜST SATIR" in l["text"])
                    mid_line = next(l for l in m.lines(0) if "ORTA" in l["text"])
                    next_line = next(l for l in m.lines(0) if "ALT SATIR" in l["text"])

                    prev_rot = (fitz.Rect(prev_line["bbox"]) * m.doc[0].rotation_matrix).normalize()
                    next_rot = (fitz.Rect(next_line["bbox"]) * m.doc[0].rotation_matrix).normalize()
                    # Full visual band of the middle line including descender tails (y=96..126 in unrotated image)
                    mid_visual_rot = (fitz.Rect(48, 96, 360, 126) * m.doc[0].rotation_matrix).normalize()

                    def dark_count(rect):
                        pix = m.doc[0].get_pixmap(clip=rect, colorspace=fitz.csRGB, alpha=False)
                        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                        return int((arr.min(axis=2) < 80).sum()), int(arr.min())

                    prev_dark_before, _ = dark_count(prev_rot)
                    next_dark_before, _ = dark_count(next_rot)

                    mid_unrot = fitz.Rect(mid_line["bbox"]).normalize()
                    pt = fitz.Point((mid_unrot.x0 + mid_unrot.x1) / 2, (mid_unrot.y0 + mid_unrot.y1) / 2) * m.doc[0].rotation_matrix
                    pos = editor.view.mapFromScene(QPointF(pt.x, pt.y))
                    QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)
                    self.assertIn("ORTA", editor.text.toPlainText())
                    QTest.mouseClick(editor.delete_button, Qt.LeftButton)

                    after_text = m.doc[0].get_text()
                    self.assertNotIn("ORTA", after_text)
                    self.assertIn("ÜST SATIR gpqyşç", after_text)
                    self.assertIn("ALT SATIR İÜÖĞ", after_text)

                    # Zero descender fragments or grey dots remaining anywhere in middle line's visual band!
                    mid_dark_after, mid_min_after = dark_count(mid_visual_rot)
                    self.assertEqual(mid_dark_after, 0)
                    self.assertGreater(mid_min_after, 215)

                    # Upper and lower lines must remain completely unclipped!
                    prev_dark_after, prev_min_after = dark_count(prev_rot)
                    next_dark_after, next_min_after = dark_count(next_rot)
                    self.assertLess(prev_min_after, 60)
                    self.assertLess(next_min_after, 60)
                    self.assertGreaterEqual(prev_dark_after, int(prev_dark_before * 0.95))
                    self.assertGreaterEqual(next_dark_after, int(next_dark_before * 0.95))
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

    def test_brand_sayfa_and_concept_a_logo(self):
        w = self.window
        self.assertEqual(w.windowTitle(), "Sayfa")
        self.assertFalse(w.windowIcon().isNull())

        root = Path(__file__).resolve().parents[1]
        logo_png = root / "assets" / "logo.png"
        app_ico = root / "assets" / "app.ico"
        self.assertTrue(logo_png.is_file())
        self.assertTrue(app_ico.is_file())
        with Image.open(logo_png) as img:
            self.assertEqual(img.size, (512, 512))

        ico_bytes = app_ico.read_bytes()
        _, _, count = struct.unpack("<HHH", ico_bytes[:6])
        dims = {
            (
                256 if ico_bytes[6 + i * 16] == 0 else ico_bytes[6 + i * 16],
                256 if ico_bytes[7 + i * 16] == 0 else ico_bytes[7 + i * 16],
            )
            for i in range(count)
        }
        self.assertEqual(dims, {(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)})

        dlg = w.create_about_dialog()
        try:
            texts = [lbl.text() for lbl in dlg.findChildren(QLabel)]
            self.assertIn("Sayfa", texts)
        finally:
            dlg.close()
            dlg.deleteLater()

    def test_image_insert_resize_save_delete_and_undo(self):
        webp_path = self.root / "foto.webp"
        Image.new("RGB", (120, 80), "#3B82F6").save(webp_path, format="WEBP")

        for rotation in (0, 90):
            with self.subTest(rotation=rotation):
                source = self.root / f"img_flow_{rotation}.pdf"
                with fitz.open() as doc:
                    page = doc.new_page(width=460, height=580)
                    page.insert_text(
                        (50, 80),
                        "KORUNACAK BELGE METNİ",
                        fontfile="C:/Windows/Fonts/segoeui.ttf",
                        fontname="F1",
                        fontsize=15,
                    )
                    if rotation:
                        page.set_rotation(rotation)
                    doc.save(source)

                editor = self.window.editor
                self.window.navigate(2)
                try:
                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                        editor.choose()
                    self.app.processEvents()

                    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(webp_path), "")):
                        editor.activate_tool("image")
                    self.app.processEvents()
                    self.assertIsNotNone(editor.image_placer)
                    self.assertTrue(editor.draw_bar.isVisible())

                    # Canlı çerçeveyi taşı ve köşesinden orantılı boyutlandır
                    orig = editor.image_placer.scene_rect()
                    start_pt = editor.view.mapFromScene(orig.bottomRight())
                    end_pt = editor.view.mapFromScene(orig.bottomRight() + QPointF(45, 30))
                    QTest.mousePress(editor.view.viewport(), Qt.LeftButton, pos=start_pt)
                    QTest.mouseMove(editor.view.viewport(), pos=end_pt)
                    QTest.mouseRelease(editor.view.viewport(), Qt.LeftButton, pos=end_pt)
                    self.app.processEvents()
                    resized = editor.image_placer.scene_rect()
                    self.assertGreater(resized.width(), orig.width())
                    self.assertAlmostEqual(resized.width() / resized.height(), orig.width() / orig.height(), delta=0.05)

                    self.assertTrue(editor.confirm_image_placement())
                    self.assertIsNone(editor.image_placer)
                    self.assertEqual(len(editor.model.images(0)), 1)

                    dest = self.root / f"img_saved_{rotation}.pdf"
                    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                        self.assertTrue(editor.save())
                    with fitz.open(dest) as saved_doc:
                        self.assertEqual(len(saved_doc[0].get_images(full=True)), 1)
                        self.assertIn("KORUNACAK BELGE METNİ", saved_doc[0].get_text())

                    # Hover -> kesikli vurgu, ardından tıkla -> Delete ile metne dokunmadan sil
                    img_box = fitz.Rect(editor.model.images(0)[0]["bbox"])
                    center_scene = fitz.Point((img_box.x0 + img_box.x1) * 0.5, (img_box.y0 + img_box.y1) * 0.5) * editor.model.doc[0].rotation_matrix
                    editor.on_canvas_hover(QPointF(center_scene.x, center_scene.y))
                    self.assertIsNotNone(editor.hover_outline)
                    self.assertEqual(editor.hover_outline.pen().style(), Qt.DashLine)

                    vp_pos = editor.view.mapFromScene(QPointF(center_scene.x, center_scene.y))
                    QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=vp_pos)
                    self.assertIsNotNone(editor.selected_object)
                    self.assertEqual(editor.selected_object["kind"], "image")

                    QTest.keyClick(editor, Qt.Key_Delete)
                    self.app.processEvents()
                    self.assertEqual(len(editor.model.images(0)), 0)
                    self.assertIn("KORUNACAK BELGE METNİ", editor.model.doc[0].get_text())

                    # Ctrl+Z ile geri al
                    editor.history(False)
                    self.assertEqual(len(editor.model.images(0)), 1)
                    self.assertIn("KORUNACAK BELGE METNİ", editor.model.doc[0].get_text())
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

    def test_draw_line_rect_arrow_hover_delete_and_undo(self):
        source = self.root / "draw_flow.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=500, height=620)
            page.insert_text(
                (50, 70),
                "ÇİZİM TEST METNİ",
                fontfile="C:/Windows/Fonts/segoeui.ttf",
                fontname="F1",
                fontsize=15,
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                editor.choose()
            self.app.processEvents()

            # 1. Çizgi aracı + Shift ile yatay kilitleme + kesikli
            editor.activate_tool("line")
            self.assertTrue(editor.draw_bar.isVisible())
            editor.draw_bar.set_stroke_color("#EF4444")
            editor.draw_bar.width_spin.setValue(4)
            editor.draw_bar.dashed_btn.setChecked(True)
            p1 = editor.view.mapFromScene(QPointF(60, 140))
            p2 = editor.view.mapFromScene(QPointF(260, 152))
            QTest.mousePress(editor.view.viewport(), Qt.LeftButton, Qt.ShiftModifier, pos=p1)
            QTest.mouseMove(editor.view.viewport(), pos=p2)
            QTest.mouseRelease(editor.view.viewport(), Qt.LeftButton, Qt.ShiftModifier, pos=p2)
            self.app.processEvents()

            # 2. Dikdörtgen / Çerçeve (dolgulu)
            editor.activate_tool("rect")
            editor.draw_bar.set_stroke_color("#10B981")
            editor.draw_bar.width_spin.setValue(2)
            editor.draw_bar.dashed_btn.setChecked(False)
            editor.draw_bar.set_fill_color("#3B82F6")
            editor.apply_shape(QPointF(60, 190), QPointF(220, 270))

            # 3. Ok aracı
            editor.activate_tool("arrow")
            editor.draw_bar.set_stroke_color("#F59E0B")
            editor.draw_bar.width_spin.setValue(3)
            editor.apply_shape(QPointF(60, 320), QPointF(240, 320))

            drawings = editor.model.drawings(0)
            self.assertGreaterEqual(len(drawings), 4)
            # İlk çizgi Shift ile yatay kilitlendiği için y0 == y1 olmalı
            line_box = fitz.Rect(drawings[0]["bbox"])
            self.assertAlmostEqual(line_box.y0, line_box.y1, delta=0.5)

            dest = self.root / "draw_saved.pdf"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                self.assertTrue(editor.save())
            with fitz.open(dest) as saved_doc:
                self.assertGreaterEqual(len(saved_doc[0].get_drawings()), 4)
                self.assertIn("ÇİZİM TEST METNİ", saved_doc[0].get_text())

            # Seçim aracına dön, çizgiye hover & tıkla & sil, metin korunmalı
            editor.activate_tool("select")
            line_mid = QPointF((line_box.x0 + line_box.x1) * 0.5, line_box.y0)
            editor.on_canvas_hover(line_mid)
            self.assertIsNotNone(editor.hover_outline)
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(line_mid))
            self.assertIsNotNone(editor.selected_object)
            self.assertEqual(editor.selected_object["kind"], "drawing")

            count_before = len(editor.model.drawings(0))
            editor.delete_selected()
            self.assertEqual(len(editor.model.drawings(0)), count_before - 1)
            self.assertIn("ÇİZİM TEST METNİ", editor.model.doc[0].get_text())

            # Ctrl+Z ile geri al
            editor.history(False)
            self.assertEqual(len(editor.model.drawings(0)), count_before)
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_clean_region_on_scanned_pdf(self):
        bg255 = (242, 236, 220)
        img = Image.new("RGB", (460, 320), bg255)
        draw = ImageDraw.Draw(img)
        draw.line([(60, 180), (300, 180)], fill=(15, 15, 15), width=6)
        scan_path = self.root / "stained_scan.png"
        img.save(scan_path)

        source = self.root / "stained.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=460, height=320)
            page.insert_image(page.rect, filename=str(scan_path))
            page.insert_text(
                (60, 90),
                "KORUNACAK TARAMA METNİ",
                fontfile="C:/Windows/Fonts/segoeui.ttf",
                fontname="F1",
                fontsize=18,
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
                editor.choose()
            self.app.processEvents()

            editor.activate_tool("clean_region")
            editor.apply_region(QRectF(55, 170, 250, 22))
            self.app.processEvents()

            self.assertIn("KORUNACAK TARAMA METNİ", editor.model.doc[0].get_text())
            pix = editor.model.doc[0].get_pixmap(clip=fitz.Rect(65, 174, 290, 186), colorspace=fitz.csRGB, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
            self.assertGreater(int(arr.min()), 200)

            # Geri al (Ctrl+Z)
            editor.history(False)
            pix_undo = editor.model.doc[0].get_pixmap(clip=fitz.Rect(65, 174, 290, 186), colorspace=fitz.csRGB, alpha=False)
            arr_undo = np.frombuffer(pix_undo.samples, dtype=np.uint8).reshape(pix_undo.height, pix_undo.width, 3)
            self.assertLess(int(arr_undo.min()), 50)
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_settings_theme_language_and_persistence(self):
        w = self.window
        # 1. Varsayılan değerlerle (dark, tr) açılış
        self.assertEqual(w.config.theme, "dark")
        self.assertEqual(w.config.language, "tr")
        self.assertIn("#0F1115", self.app.styleSheet())
        self.assertEqual(w.buttons[0].text(), "Ana Sayfa")
        self.assertEqual(w.buttons[4].text(), "Ayarlar")
        self.assertEqual(json.loads(self.config_path.read_text(encoding="utf-8")), {"theme": "dark", "language": "tr"})

        # 2. Ayarlar sekmesine geç ve canlı tema geçişi yap (dark -> light -> dark)
        w.navigate(4)
        self.assertEqual(w.stack.currentIndex(), 4)
        w.settings.light_btn.click()
        self.app.processEvents()
        self.assertEqual(w.config.theme, "light")
        self.assertIn("#F6F8FA", self.app.styleSheet())
        self.assertIn("#E6EBF1", self.app.styleSheet())
        self.assertTrue(w.settings.light_btn.isChecked())
        self.assertFalse(w.settings.dark_btn.isChecked())

        # Aydınlık temada PDF Stüdyosu beyaz kağıt ve render çıktısı bozulmamalı
        sample_pdf = self.root / "tema_test.pdf"
        with fitz.open() as doc:
            doc.new_page(width=300, height=400).insert_text((40, 60), "TEMA TEST")
            doc.save(sample_pdf)
        w.navigate(2)
        w.editor.load(str(sample_pdf))
        self.app.processEvents()
        paper_items = [it for it in w.editor.scene.items() if hasattr(it, "brush") and it.brush().color() == Qt.white]
        self.assertTrue(paper_items)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            w.editor.close_document()

        # 3. Canlı dil geçişi (tr -> en -> tr)
        w.navigate(4)
        w.settings.en_btn.click()
        self.app.processEvents()
        self.assertEqual(w.config.language, "en")
        self.assertEqual(w.buttons[0].text(), "Home")
        self.assertEqual(w.buttons[1].text(), "Universal Converter")
        self.assertEqual(w.buttons[2].text(), "Edit PDF")
        self.assertEqual(w.buttons[3].text(), "Merge && Reorder PDF")
        self.assertEqual(w.buttons[4].text(), "Settings")
        self.assertEqual(w.settings.appearance_heading.text(), "Appearance")
        self.assertEqual(w.settings.language_heading.text(), "Language")
        self.assertEqual(w.editor.apply_button.text(), "Apply Text")

        # 4. Yeni pencere örneğinde son ayarların (light, en) ayarlar.json üzerinden korunduğunu doğrula
        w2 = Window(
            recent_store=RecentStore(self.root / "recent.json"),
            config_manager=ConfigManager(self.config_path),
        )
        try:
            self.assertEqual(w2.config.theme, "light")
            self.assertEqual(w2.config.language, "en")
            self.assertEqual(w2.buttons[4].text(), "Settings")
            self.assertIn("#F6F8FA", self.app.styleSheet())
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                w2.close()

        # 5. Bozuk ayarlar.json kurtarma
        bad_cfg_path = self.root / "bozuk_ayarlar.json"
        bad_cfg_path.write_text("{bozuk json", encoding="utf-8")
        repaired = ConfigManager(bad_cfg_path)
        self.assertEqual(repaired.theme, "dark")
        self.assertEqual(repaired.language, "tr")
        self.assertEqual(json.loads(bad_cfg_path.read_text(encoding="utf-8")), {"theme": "dark", "language": "tr"})

        # Test sonrası uygulama temasını varsayılan dark + tr konumuna döndür
        w.settings.dark_btn.click()
        w.settings.tr_btn.click()
        self.app.processEvents()
        self.assertEqual(w.buttons[4].text(), "Ayarlar")
        self.assertIn("#0F1115", self.app.styleSheet())

    def test_auto_detect_font_size_color_and_style(self):
        source = self.root / "stiller.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=842)
            page.insert_text(
                (50, 90),
                "Kalın Serif Başlık",
                fontfile="C:/Windows/Fonts/timesbd.ttf",
                fontname="T1",
                fontsize=18,
                color=(0xC0 / 255.0, 0x39 / 255.0, 0x2B / 255.0),
            )
            page.insert_text(
                (50, 150),
                "İtalik Mono Kod",
                fontfile="C:/Windows/Fonts/consolai.ttf",
                fontname="C1",
                fontsize=11,
                color=(0x16 / 255.0, 0xA0 / 255.0, 0x85 / 255.0),
            )
            page.insert_text(
                (50, 210),
                "Düz Calibri Metin",
                fontfile="C:/Windows/Fonts/calibri.ttf",
                fontname="B1",
                fontsize=14,
                color=(0x25 / 255.0, 0x63 / 255.0, 0xEB / 255.0),
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()

            def click_line(needle):
                line = next(l for l in editor.model.lines(0) if needle in l["text"].replace("\xa0", " "))
                cx = (line["bbox"][0] + line["bbox"][2]) * 0.5
                cy = (line["bbox"][1] + line["bbox"][3]) * 0.5
                pos = editor.view.mapFromScene(QPointF(cx, cy))
                QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)

            click_line("Kalın Serif")
            self.assertEqual(editor.font_family.currentText(), "Times New Roman")
            self.assertTrue(editor.bold_btn.isChecked())
            self.assertFalse(editor.italic_btn.isChecked())
            self.assertAlmostEqual(editor.size.value(), 18.0, delta=0.2)
            self.assertEqual(editor.color.lower(), "#c0392b")

            click_line("İtalik Mono")
            self.assertEqual(editor.font_family.currentText(), "Consolas")
            self.assertFalse(editor.bold_btn.isChecked())
            self.assertTrue(editor.italic_btn.isChecked())
            self.assertAlmostEqual(editor.size.value(), 11.0, delta=0.2)
            self.assertEqual(editor.color.lower(), "#16a085")

            click_line("Düz Calibri")
            self.assertEqual(editor.font_family.currentText(), "Calibri")
            self.assertFalse(editor.bold_btn.isChecked())
            self.assertFalse(editor.italic_btn.isChecked())
            self.assertAlmostEqual(editor.size.value(), 14.0, delta=0.2)
            self.assertEqual(editor.color.lower(), "#2563eb")
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_auto_fit_narrow_box_turkish_and_manual_lock(self):
        source = self.root / "autofit.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=842)
            page.insert_text(
                (50, 120),
                "Kısa Alan",
                fontfile="C:/Windows/Fonts/segoeui.ttf",
                fontname="F1",
                fontsize=16,
            )
            page.insert_text(
                (165, 120),
                "SAĞ SÜTUN",
                fontfile="C:/Windows/Fonts/segoeui.ttf",
                fontname="F1",
                fontsize=16,
            )
            page.insert_text(
                (50, 220),
                "Manuel Satır",
                fontfile="C:/Windows/Fonts/segoeui.ttf",
                fontname="F1",
                fontsize=12,
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()
            self.assertTrue(editor.auto_fit_cb.isChecked())

            line = next(l for l in editor.model.lines(0) if "Kısa Alan" in l["text"])
            cx = (line["bbox"][0] + line["bbox"][2]) * 0.5
            cy = (line["bbox"][1] + line["bbox"][3]) * 0.5
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(QPointF(cx, cy)))
            self.assertFalse(editor._size_manual_lock)

            editor.text.setPlainText("Uzun Türkçe içerik Şğüİöç ğüşiöç")
            self.assertTrue(editor.apply())

            updated = next(l for l in editor.model.lines(0) if "Uzun Türkçe" in l["text"])
            right_col = next(l for l in editor.model.lines(0) if "SAĞ SÜTUN" in l["text"])
            self.assertGreaterEqual(updated["size"], 6.0)
            self.assertLess(updated["size"], 16.0)
            self.assertLess(updated["bbox"][2], right_col["bbox"][0])

            # Kullanıcı puntoyu manuel değiştirirse Auto-Fit kilitlenir ve seçilen punto korunur
            m_line = next(l for l in editor.model.lines(0) if "Manuel Satır" in l["text"])
            mcx = (m_line["bbox"][0] + m_line["bbox"][2]) * 0.5
            mcy = (m_line["bbox"][1] + m_line["bbox"][3]) * 0.5
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(QPointF(mcx, mcy)))
            editor.size.setValue(20.0)
            self.assertTrue(editor._size_manual_lock)
            editor.text.setPlainText("Sabit 20pt Şğüİöç")
            self.assertTrue(editor.apply())
            manual_updated = next(l for l in editor.model.lines(0) if "Sabit 20pt" in l["text"])
            self.assertAlmostEqual(manual_updated["size"], 20.0, delta=0.2)
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_empty_space_proportional_font_size_and_margin_wrap(self):
        editor = self.window.editor
        self.window.navigate(2)

        for label_name, width, height, min_expected, max_expected in (
            ("A4", 595, 842, 11.0, 13.0),
            ("Wide", 1400, 900, 17.5, 22.0),
        ):
            with self.subTest(page=label_name):
                source = self.root / f"bos_{label_name}.pdf"
                with fitz.open() as doc:
                    doc.new_page(width=width, height=height)
                    doc.save(source)
                try:
                    editor.load(str(source))
                    self.app.processEvents()
                    editor.activate_tool("text")
                    click_pt = QPointF(width * 0.55, 160)
                    QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(click_pt))

                    self.assertGreaterEqual(editor.size.value(), min_expected)
                    self.assertLessEqual(editor.size.value(), max_expected)

                    editor.text.setPlainText(
                        "Bu çok uzun Türkçe cümle Şğüİöç sağ kenar boşluğunu aşmadan sayfanın içine sığdırılmalıdır."
                    )
                    self.assertTrue(editor.apply())

                    placed = editor.model.lines(0)
                    self.assertTrue(placed)
                    for item in placed:
                        self.assertLessEqual(item["bbox"][2], width - 10.0)
                finally:
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                        editor.close_document()

    def test_download_and_save_as_pdf_and_converter(self):
        downloads = self.root / "Downloads"
        editor = self.window.editor
        editor.downloads_dir = downloads

        source = self.root / "rapor.pdf"
        with fitz.open() as doc:
            doc.new_page(width=400, height=500).insert_text((50, 80), "İndirme Testi")
            doc.save(source)

        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()
            self.assertTrue(editor.download_button.isEnabled())
            self.assertTrue(editor.save_button.isEnabled())

            # 1. İndir iki kez çalıştırılınca çakışmasız (1) eklemeli
            first = editor.quick_download()
            second = editor.quick_download()
            self.assertTrue(first and Path(first).is_file())
            self.assertTrue(second and Path(second).is_file())
            self.assertEqual(Path(first).name, "rapor_duzenlenmis.pdf")
            self.assertEqual(Path(second).name, "rapor_duzenlenmis (1).pdf")
            self.assertEqual(Path(first).parent, downloads)
            self.assertTrue(editor.open_folder_button.isVisible())

            # 2. Farklı Kaydet seçilen yola yazmalı
            custom_dest = self.root / "ozel" / "farkli_kayit.pdf"
            custom_dest.parent.mkdir(parents=True, exist_ok=True)
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(custom_dest), "")):
                self.assertTrue(editor.save())
            self.assertTrue(custom_dest.is_file())
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

        # 3. Dönüştürücü İndir & Farklı Kaydet
        conv = self.window.convert
        conv.downloads_dir = downloads
        self.window.navigate(1)
        conv.add_files([str(self.png)])
        work_out = self.root / "conv_work"
        work_out.mkdir()
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(work_out)):
            conv.begin()
        self.wait_for(conv)
        self.assertTrue(conv.download_button.isVisible())
        self.assertTrue(conv.save_as_button.isVisible())

        dl1 = conv.download_outputs()
        dl2 = conv.download_outputs()
        self.assertEqual(len(dl1), 1)
        self.assertEqual(len(dl2), 1)
        self.assertEqual(Path(dl1[0]).parent, downloads)
        self.assertTrue(Path(dl2[0]).stem.endswith("(1)"))

        save_as_file = self.root / "hedef" / "tekil.jpg"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(save_as_file), "")):
            res_single = conv.save_outputs_as()
        self.assertEqual(res_single, [str(save_as_file)])
        self.assertTrue(save_as_file.is_file())

    def test_updater_version_compare_offline_safety_and_i18n_theme(self):
        from studio.updater import UpdateCheckerThread, fetch_latest_release, is_newer_version
        from studio.version import APP_VERSION

        self.assertEqual(APP_VERSION, "1.2.0")
        self.assertTrue(is_newer_version("1.2.0", "1.1.1"))
        self.assertTrue(is_newer_version("v1.10.0", "1.2.0"))
        self.assertFalse(is_newer_version("v1.1.1", "1.1.1"))
        self.assertFalse(is_newer_version("1.1.0", "1.1.1"))

        # Ayarlar sekmesindeki Güncellemeler kartı her zaman görünür olmalı
        w = self.window
        w.navigate(4)
        self.app.processEvents()
        self.assertTrue(w.settings.update_card.isVisible())
        self.assertTrue(w.settings.updates_heading.isVisible())
        self.assertEqual(w.settings.updates_heading.text(), "Güncellemeler")
        self.assertTrue(w.settings.version_lbl.isVisible())
        self.assertIn(APP_VERSION, w.settings.version_lbl.text())
        self.assertTrue(w.settings.check_updates_btn.isVisible())
        self.assertTrue(w.settings.check_updates_btn.isEnabled())
        self.assertEqual(w.settings.check_updates_btn.text(), "Güncellemeleri Denetle")
        self.assertTrue(w.settings.update_now_btn.isVisible())
        self.assertFalse(w.settings.update_now_btn.isEnabled())

        # Durum mesajları (Güncel / Çevrimdışı / Yeni Sürüm / İndirme İlerlemesi)
        w._on_up_to_date(silent=False)
        self.assertTrue(w.settings.update_status_lbl.isVisible())
        self.assertEqual(w.settings.update_status_lbl.text(), "Sürümünüz güncel.")

        w._on_update_check_failed(silent=False)
        self.assertIn("İnternet bağlantısı", w.settings.update_status_lbl.text())

        # Çevrimdışı / hatalı URL sessizce None dönmeli, hata fırlatmamalı
        bad_url = "http://127.0.0.1:1/nonexistent"
        self.assertIsNone(fetch_latest_release(api_url=bad_url, timeout=0.5))

        w.check_for_updates(silent=True, api_url=bad_url)
        deadline = time.monotonic() + 5
        while w._update_checker is not None and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertIsNone(w._update_checker)
        self.assertFalse(w.update_banner.isVisible())

        # Yeni sürüm bildirimi geldiğinde üst şerit ve Ayarlar butonu açılmalı; ilerleme çubuğu çalışmalı
        w._on_update_available({
            "tag_name": "v1.2.1",
            "version": "1.2.1",
            "html_url": "https://github.com/Emingunler/sayfa/releases/tag/v1.2.1",
            "download_url": "https://github.com/Emingunler/sayfa/releases/download/v1.2.1/Sayfa.exe",
        })
        self.assertTrue(w.update_banner.isVisible())
        self.assertIn("1.2.1", w.update_banner_lbl.text())
        self.assertIn("Yeni sürüm mevcut: v1.2.1", w.settings.update_status_lbl.text())
        self.assertTrue(w.settings.update_now_btn.isEnabled())
        self.assertIn("1.2.1", w.settings.update_now_btn.text())

        w.settings.set_update_state("update_downloading", available_version="1.2.1", progress=45, pct=45)
        self.assertTrue(w.settings.update_progress.isVisible())
        self.assertEqual(w.settings.update_progress.value(), 45)
        w.settings.set_update_state("update_available_text", available_version="1.2.1", version="1.2.1")
        self.assertFalse(w.settings.update_progress.isVisible())

        w.apply_language("en", persist=False)
        w.apply_theme("light", persist=False)
        self.app.processEvents()
        self.assertEqual(w.editor.download_button.text(), "Download")
        self.assertEqual(w.editor.save_button.text(), "Save As")
        self.assertEqual(w.convert.download_button.text(), "Download")
        self.assertEqual(w.convert.save_as_button.text(), "Save As")
        self.assertEqual(w.settings.check_updates_btn.text(), "Check for Updates")
        self.assertIn(APP_VERSION, w.settings.version_lbl.text())
        self.assertIn("Update Now", w.settings.update_now_btn.text())
        self.assertIn("1.2.1", w.update_banner_lbl.text())

        w.apply_language("tr", persist=False)
        w.apply_theme("dark", persist=False)
        self.app.processEvents()
        self.assertEqual(w.editor.download_button.text(), "İndir")
        self.assertEqual(w.editor.save_button.text(), "Farklı Kaydet")
        self.assertEqual(w.settings.check_updates_btn.text(), "Güncellemeleri Denetle")

    def _mixed_pdf(self, rotated=False):
        source = self.root / "karisik_bicim.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=480, height=480 if rotated else 145)
            offset = 0
            for name, text, size, color in (
                ("georgiab", "Özet  ", 19, (0.6, 0, 0)),
                ("arial", "İstanbul proje ", 11, (0, 0, 0)),
                ("timesbi", "raporu ", 13, (0, 0.3, 0.5)),
                ("consola", "kod_01", 10, (0, 0.4, 0.2)),
            ):
                path = "C:/Windows/Fonts/" + name + ".ttf"
                pos = (60, 440 - offset) if rotated else (32 + offset, 68)
                page.insert_text(pos, text, fontfile=path, fontname=name, fontsize=size,
                                 color=color, rotate=90 if rotated else 0)
                offset += fitz.Font(fontfile=path).text_length(text, fontsize=size)
            doc.save(source)
        self.window.navigate(2)
        editor = self.window.editor
        editor.load(str(source))
        self.app.processEvents()
        block = next(b for b in editor.blocks if "proje" in b["text"])
        self.assertIn("Özet", block["text"])
        editor.open_inline_block_editor(block)
        return editor

    def test_panel_edit_keeps_original_pdf_heading_and_mixed_faces(self):
        editor = self._mixed_pdf()
        clip = fitz.Rect(27, 41, 78, 78)
        before = editor.model.doc[0].get_pixmap(clip=clip, matrix=fitz.Matrix(2, 2)).samples
        editor.text.setPlainText(editor.text.toPlainText().replace("kod_01", "kod_02"))
        self.assertIn("kod_02", editor.inline_editor.toPlainText())
        self.assertTrue(editor.apply())
        dest = self.root / "son.pdf"
        editor.model.save(dest)
        with fitz.open(dest) as doc:
            page = doc[0]
            after = page.get_pixmap(clip=clip, matrix=fitz.Matrix(2, 2)).samples
            self.assertEqual(before, after)
            spans = [s for b in page.get_text("dict")["blocks"] for ln in b["lines"] for s in ln["spans"]]
            for word, family, style, size, color in (
                ("Özet", "Georgia", 16, 19, 0x990000),
                ("İstanbul", "Arial", 0, 11, 0x000000),
                ("raporu", "TimesNewRoman", 18, 13, 0x004d80),
                ("kod_02", "Consolas", 0, 10, 0x006633),
            ):
                sp = next(s for s in spans if word in s["text"])
                self.assertIn(family, sp["font"])
                self.assertEqual(sp["flags"] & 18, style)
                self.assertAlmostEqual(sp["size"], size, places=2)
                self.assertAlmostEqual(sp["origin"][1], 68, places=2)
                self.assertEqual(sp["color"], color)
            self.assertNotIn("kod_01", page.get_text())

    def test_moving_caret_across_styles_does_not_rewrite_pdf(self):
        editor = self._mixed_pdf()
        for widget in (editor.text, editor.inline_editor):
            widget.setFocus()
            cursor = widget.document().find("raporu")
            widget.setTextCursor(cursor)
            self.assertTrue(editor.bold_btn.isChecked())
            self.assertTrue(editor.italic_btn.isChecked())
            self.assertFalse(editor.pending())
        self.assertTrue(editor.apply())
        self.assertFalse(editor.model.dirty)
        self.assertEqual(editor.model.position, 0)

    def test_panel_and_inline_preserve_selections_and_typing_style(self):
        editor = self._mixed_pdf()
        editor.text.setFocus()
        editor.text.setTextCursor(editor.text.document().find("proje"))
        editor.bold_btn.click()
        editor.inline_editor.setFocus()
        editor.inline_editor.setTextCursor(editor.inline_editor.document().find("raporu"))
        QTest.keyClicks(editor.inline_editor, "belgesi")
        self.assertIn("belgesi", editor.text.toPlainText())
        self.assertTrue(editor.apply())
        spans = editor.model.style_runs(0)
        for word, family, style in (("Özet", "Georgia", 16), ("İstanbul", "Arial", 0),
                                    ("proje", "Arial", 16), ("belgesi", "TimesNewRoman", 18),
                                    ("kod_01", "Consolas", 0)):
            sp = next(s for s in spans if word in s["text"])
            self.assertIn(family, sp["font"])
            self.assertEqual(sp["flags"] & 18, style)

    def test_rotated_text_keeps_individual_faces(self):
        editor = self._mixed_pdf(rotated=True)
        editor.text.setPlainText(editor.text.toPlainText().replace("kod_01", "kod_02"))
        with patch.object(editor, "alert", side_effect=AssertionError):
            self.assertTrue(editor.apply())
        spans = editor.model.style_runs(0)
        self.assertIn("Consolas", next(s for s in spans if "kod_02" in s["text"])["font"])
        self.assertEqual(next(s for s in spans if "raporu" in s["text"])["flags"] & 18, 18)

    def test_body_edit_keeps_separate_heading_in_same_pdf_block(self):
        source = self.root / "baslik.pdf"
        with fitz.open() as doc:
            page = doc.new_page()
            for y, size, name, text in ((60, 17, "arialbd", "Başlık"),
                                        (76, 11, "arial", "Birinci metin"),
                                        (89, 11, "arial", "İkinci metin")):
                page.insert_text((50, y), text, fontname=name, fontsize=size,
                                 fontfile=f"C:/Windows/Fonts/{name}.ttf")
            self.assertEqual(len(page.get_text("dict")["blocks"]), 1)
            doc.save(source)
        self.window.navigate(2)
        editor = self.window.editor
        editor.load(str(source))
        block = next(b for b in editor.blocks if "Birinci" in b["text"])
        editor.open_inline_block_editor(block)
        self.assertNotIn("Başlık", editor.text.toPlainText())
        editor.text.setPlainText("Yeni metin\nİkinci metin")
        self.assertTrue(editor.apply())
        spans = editor.model.style_runs(0)
        heading = next(s for s in spans if "Başlık" in s["text"])
        self.assertEqual(heading["origin"], (50, 60))
        self.assertEqual(heading["size"], 17)
        self.assertTrue(heading["flags"] & 16)
        self.assertTrue(any("Yeni" in s["text"] for s in spans))
        self.assertFalse(any("Birinci" in s["text"] for s in spans))

    def test_embedded_bold_face_without_system_font(self):
        source = self.root / "gomulu.pdf"
        with fitz.open() as doc:
            doc.new_page().insert_text((30, 80), "Başlık", fontsize=17, fontname="G1",
                                       fontfile="C:/Windows/Fonts/georgiab.ttf")
            doc.save(source)
        self.window.navigate(2)
        editor = self.window.editor
        with patch("studio.pdfmodel.resolve_exact_system_font", return_value=(None, None)):
            editor.load(str(source))
            editor.open_inline_block_editor(editor.blocks[0])
            editor.text.setPlainText("Değişen Başlık")
            self.assertTrue(editor.apply())
            sp = editor.model.style_runs(0)[0]
            self.assertIn("Değişen", sp["text"])
            self.assertIn("Georgia", sp["font"])
            self.assertTrue(sp["flags"] & 16)

    def test_span_edit_preserves_sibling_heading_style_and_baseline(self):
        source = self.root / "karisik_satir.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=842)
            page.insert_text(
                (50, 120),
                "BAŞLIK ",
                fontfile="C:/Windows/Fonts/arialbd.ttf",
                fontname="H1",
                fontsize=20,
                color=(1.0, 0.0, 0.0),
            )
            page.insert_text(
                (135, 120),
                "normal metin satırı",
                fontfile="C:/Windows/Fonts/arial.ttf",
                fontname="B1",
                fontsize=11,
                color=(0.0, 0.0, 0.0),
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()

            black_span = next(
                s for s in editor.model.text_spans(0)
                if "normal metin satırı" in s["text"].replace("\xa0", " ")
            )
            cx = (black_span["bbox"][0] + black_span["bbox"][2]) * 0.5
            cy = (black_span["bbox"][1] + black_span["bbox"][3]) * 0.5
            pos = editor.view.mapFromScene(QPointF(cx, cy))
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)
            self.app.processEvents()

            self.assertTrue(editor.inline_editor.isVisible())
            self.assertIn("BAŞLIK", editor.inline_editor.toPlainText())
            self.assertIn("normal metin satırı", editor.inline_editor.toPlainText())
            self.assertAlmostEqual(editor.size.value(), 11.0, delta=0.2)
            self.assertEqual(editor.color.lower(), "#000000")
            self.assertFalse(editor.bold_btn.isChecked())

            cur = editor.inline_editor.textCursor()
            plain = editor.inline_editor.toPlainText()
            idx = plain.find("satırı")
            self.assertGreaterEqual(idx, 0)
            cur.setPosition(idx)
            cur.setPosition(idx + len("satırı"), cur.MoveMode.KeepAnchor)
            cur.insertText("satırx")
            self.assertTrue(editor.apply())

            dest = self.root / "karisik_satir_duzenlendi.pdf"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                self.assertTrue(editor.save())

            with fitz.open(dest) as saved_doc:
                spans = []
                for blk in saved_doc[0].get_text("dict").get("blocks", []):
                    for line in blk.get("lines", []):
                        for sp in line.get("spans", []):
                            if sp.get("text", "").strip():
                                spans.append(sp)

                red_head = next(s for s in spans if "BAŞLIK" in s["text"])
                updated_black = next(s for s in spans if "satırx" in s["text"].replace("\xa0", " "))

                self.assertEqual(int(red_head["color"]) & 0xffffff, 0xff0000)
                self.assertAlmostEqual(float(red_head["size"]), 20.0, delta=0.2)
                self.assertAlmostEqual(float(red_head["origin"][0]), 50.0, delta=1.5)

                self.assertEqual(int(updated_black["color"]) & 0xffffff, 0x000000)
                self.assertAlmostEqual(float(updated_black["size"]), 11.0, delta=0.2)
                self.assertNotIn("satırı", saved_doc[0].get_text())
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_subset_exact_system_font_matching_and_fallback(self):
        from studio.pdfmodel import _pick_font, resolve_exact_system_font

        g_path, g_fam = resolve_exact_system_font("ABCDEF+Georgia-Bold", bold=True, italic=False, text="Başlık")
        self.assertIsNotNone(g_path)
        self.assertEqual(g_path.name.lower(), "georgiab.ttf")
        self.assertEqual(g_fam, "Georgia")

        t_path, t_fam = resolve_exact_system_font("XYZABC+Tahoma-Bold", bold=True, italic=False, text="Başlık")
        self.assertIsNotNone(t_path)
        self.assertEqual(t_path.name.lower(), "tahomabd.ttf")
        self.assertEqual(t_fam, "Tahoma")

        tr_path, _ = resolve_exact_system_font("MNOPQR+TimesNewRomanPS-BoldItalicMT", bold=True, italic=True, text="Şğüİöç")
        self.assertIsNotNone(tr_path)
        self.assertEqual(tr_path.name.lower(), "timesbi.ttf")

        fb_serif = _pick_font(flags=4 | 16, font_name="ABCDEF+UnknownCustomSerif-Bold", text="Şğüİöç")
        self.assertEqual(fb_serif.name.lower(), "timesbd.ttf")
        fb_mono = _pick_font(flags=8 | 2, font_name="ABCDEF+UnknownCustomMono-Italic", text="Şğüİöç")
        self.assertEqual(fb_mono.name.lower(), "consolai.ttf")

        # Gerçek PDF içinde subset Georgia-Bold düzenlemesi yapıldığında Georgia ailesi korunmalı
        source = self.root / "georgia.pdf"
        with fitz.open() as doc:
            doc.new_page(width=500, height=300).insert_text(
                (50, 90),
                "Georgia Başlık",
                fontfile="C:/Windows/Fonts/georgiab.ttf",
                fontname="G1",
                fontsize=16,
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()
            sp = editor.model.text_spans(0)[0]
            cx = (sp["bbox"][0] + sp["bbox"][2]) * 0.5
            cy = (sp["bbox"][1] + sp["bbox"][3]) * 0.5
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(QPointF(cx, cy)))
            self.app.processEvents()
            self.assertEqual(editor.font_family.currentText(), "Georgia")

            editor.text.setPlainText("Georgia Başlıx")
            self.assertTrue(editor.apply())
            saved_sp = editor.model.text_spans(0)[0]
            self.assertIn("georgia", saved_sp["font"].lower())
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_span_growth_prevents_right_sibling_overlap(self):
        source = self.root / "sibling_overlap.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=400)
            page.insert_text((50, 100), "Sol", fontfile="C:/Windows/Fonts/arial.ttf", fontname="F1", fontsize=14)
            page.insert_text(
                (130, 100),
                "Sağ Komşu",
                fontfile="C:/Windows/Fonts/arial.ttf",
                fontname="F2",
                fontsize=14,
                color=(0x25 / 255.0, 0x63 / 255.0, 0xEB / 255.0),
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()
            left_sp = next(s for s in editor.model.text_spans(0) if "Sol" in s["text"])
            cx = (left_sp["bbox"][0] + left_sp["bbox"][2]) * 0.5
            cy = (left_sp["bbox"][1] + left_sp["bbox"][3]) * 0.5
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(QPointF(cx, cy)))
            editor.text.setPlainText("Çok uzun yeni metin Şğüİöç")
            self.assertTrue(editor.apply())

            spans = editor.model.text_spans(0)
            updated_left = next(s for s in spans if "Çok" in s["text"])
            right_sp = next(s for s in spans if "Sağ" in s["text"])
            self.assertLess(updated_left["bbox"][2], right_sp["bbox"][0])
            self.assertGreaterEqual(updated_left["origin"][1], 88.0)
            self.assertLessEqual(updated_left["origin"][1], 106.0)
            self.assertEqual(int(right_sp["color"]) & 0xffffff, 0x2563eb)
            self.assertAlmostEqual(right_sp["size"], 14.0, delta=0.2)
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_rich_text_block_edit_preserves_multiple_styles(self):
        source = self.root / "zengin_blok.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=400)
            page.insert_text(
                (50, 120),
                "KIRMIZI ",
                fontfile="C:/Windows/Fonts/arialbd.ttf",
                fontname="H1",
                fontsize=20,
                color=(1.0, 0.0, 0.0),
            )
            page.insert_text(
                (145, 120),
                "siyah metin",
                fontfile="C:/Windows/Fonts/arial.ttf",
                fontname="B1",
                fontsize=11,
                color=(0.0, 0.0, 0.0),
            )
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()
            black_sp = next(s for s in editor.model.text_spans(0) if "siyah" in s["text"])
            cx = (black_sp["bbox"][0] + black_sp["bbox"][2]) * 0.5
            cy = (black_sp["bbox"][1] + black_sp["bbox"][3]) * 0.5
            pos = editor.view.mapFromScene(QPointF(cx, cy))

            # Tek tık doğrudan yerinde Zengin Metin editörünü açmalı
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)
            self.assertTrue(editor._rich_mode)
            self.assertTrue(editor.inline_editor.isVisible())
            self.assertTrue(editor.inline_editor.acceptRichText())
            self.assertTrue(editor.text.acceptRichText())

            html_content = editor.text.toHtml()
            self.assertIn("20", html_content)
            self.assertIn("11", html_content)
            self.assertTrue("#ff0000" in html_content.lower() or "rgb(255, 0, 0)" in html_content.lower())

            cursor = editor.inline_editor.textCursor()
            plain = editor.inline_editor.toPlainText()
            idx = plain.find("metin")
            self.assertGreaterEqual(idx, 0)
            cursor.setPosition(idx)
            cursor.setPosition(idx + len("metin"), cursor.MoveMode.KeepAnchor)
            cursor.insertText("satır")
            self.assertTrue(editor.apply())

            dest = self.root / "zengin_blok_kayit.pdf"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                self.assertTrue(editor.save())

            with fitz.open(dest) as saved_doc:
                spans = []
                for blk in saved_doc[0].get_text("dict").get("blocks", []):
                    for line in blk.get("lines", []):
                        for sp in line.get("spans", []):
                            if sp.get("text", "").strip():
                                spans.append(sp)
                red_sp = next(s for s in spans if "KIRMIZI" in s["text"])
                blk_sp = next(s for s in spans if "satır" in s["text"].replace("\xa0", " "))
                self.assertEqual(int(red_sp["color"]) & 0xffffff, 0xff0000)
                self.assertAlmostEqual(float(red_sp["size"]), 20.0, delta=0.2)
                self.assertEqual(int(blk_sp["color"]) & 0xffffff, 0x000000)
                self.assertAlmostEqual(float(blk_sp["size"]), 11.0, delta=0.2)
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_bold_regular_same_line_style_run_split_and_preserve(self):
        source = self.root / "bold_regular_satir.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=842)
            # Satır 1: Bold + aynı stilde bitişik 2 Regular span (Style Run birleşmeli, Bold->Regular kesilmeli)
            x = 50.0
            y1 = 120.0
            bold_text = "İzole Python 3.12 Ar-Ge Ortamı: "
            page.insert_text((x, y1), bold_text, fontfile="C:/Windows/Fonts/calibrib.ttf", fontname="CB", fontsize=11)
            x += fitz.Font(fontfile="C:/Windows/Fonts/calibrib.ttf").text_length(bold_text, fontsize=11)
            reg_part1 = "Windows 11 ve "
            page.insert_text((x, y1), reg_part1, fontfile="C:/Windows/Fonts/calibri.ttf", fontname="CR", fontsize=11)
            x += fitz.Font(fontfile="C:/Windows/Fonts/calibri.ttf").text_length(reg_part1, fontsize=11)
            reg_part2 = "NVIDIA RTX 3050 donanımı"
            page.insert_text((x, y1), reg_part2, fontfile="C:/Windows/Fonts/calibri.ttf", fontname="CR", fontsize=11)

            # Satır 2: Regular -> Monospace -> Regular (3 ayrı Style Run)
            x2 = 50.0
            y2 = 160.0
            p2a = "Proje: "
            page.insert_text((x2, y2), p2a, fontfile="C:/Windows/Fonts/calibri.ttf", fontname="CR", fontsize=11)
            x2 += fitz.Font(fontfile="C:/Windows/Fonts/calibri.ttf").text_length(p2a, fontsize=11)
            p2b = "Bedlab_proje"
            page.insert_text((x2, y2), p2b, fontfile="C:/Windows/Fonts/consola.ttf", fontname="CM", fontsize=11)
            x2 += fitz.Font(fontfile="C:/Windows/Fonts/consola.ttf").text_length(p2b, fontsize=11)
            p2c = " klasörü"
            page.insert_text((x2, y2), p2c, fontfile="C:/Windows/Fonts/calibri.ttf", fontname="CR", fontsize=11)
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()

            runs = editor.model.style_runs(0)
            line1_runs = [r for r in runs if abs(r["origin"][1] - 120.0) < 2.0]
            line2_runs = [r for r in runs if abs(r["origin"][1] - 160.0) < 2.0]

            # Aynı satırdaki Bold ve Regular metin tek kutu değil, ayrı Style Run kutuları olmalı
            self.assertGreaterEqual(len(line1_runs), 2)
            self.assertGreaterEqual(len(line2_runs), 3)
            self.assertEqual(len(editor.model.lines(0)), len(runs))

            bold_box = next(r for r in line1_runs if "İzole" in r["text"].replace("\xa0", " "))
            reg_box = next(r for r in line1_runs if "NVIDIA" in r["text"].replace("\xa0", " "))
            self.assertTrue(bool(bold_box["flags"] & 16) or "bold" in bold_box["font"].lower())
            self.assertIn("Windows 11 ve NVIDIA RTX 3050 donanımı", reg_box["text"].replace("\xa0", " "))
            self.assertLess(bold_box["bbox"][2], reg_box["bbox"][0] + 1.0)

            # Canlı Rich-Text kutu tüm satırı stilleriyle yüklemeli; Regular konumuna tıklanınca Bold=False yansımalı
            cx = (reg_box["bbox"][0] + reg_box["bbox"][2]) * 0.5
            cy = (reg_box["bbox"][1] + reg_box["bbox"][3]) * 0.5
            pos = editor.view.mapFromScene(QPointF(cx, cy))
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=pos)
            self.app.processEvents()

            self.assertTrue(editor.inline_editor.isVisible())
            inline_plain = editor.inline_editor.toPlainText()
            self.assertIn("İzole Python 3.12 Ar-Ge Ortamı:", inline_plain)
            self.assertIn("Windows 11 ve NVIDIA RTX 3050 donanımı", inline_plain)
            self.assertFalse(editor.bold_btn.isChecked())

            # Regular metinden son kelimeyi sil ("donanımı" -> "dona") ve kaydet
            cur = editor.inline_editor.textCursor()
            idx = inline_plain.find("donanımı")
            self.assertGreaterEqual(idx, 0)
            cur.setPosition(idx)
            cur.setPosition(idx + len("donanımı"), cur.MoveMode.KeepAnchor)
            cur.insertText("dona")
            self.assertTrue(editor.apply())

            dest = self.root / "bold_regular_kayit.pdf"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                self.assertTrue(editor.save())

            with fitz.open(dest) as saved_doc:
                spans = []
                for blk in saved_doc[0].get_text("dict").get("blocks", []):
                    for line in blk.get("lines", []):
                        for sp in line.get("spans", []):
                            if sp.get("text", "").strip():
                                spans.append(sp)

                saved_bold = next(s for s in spans if "İzole" in s["text"].replace("\xa0", " "))
                saved_reg = next(s for s in spans if "dona" in s["text"].replace("\xa0", " "))

                # Baştaki Bold kısım stilini %100 korumalı
                self.assertTrue(bool(saved_bold["flags"] & 16) or "bold" in saved_bold["font"].lower())
                self.assertAlmostEqual(float(saved_bold["origin"][0]), float(bold_box["origin"][0]), delta=1.5)

                # Düzenlenen Regular kısım yeni metni Regular olarak tutmalı
                self.assertFalse(bool(saved_reg["flags"] & 16))
                self.assertNotIn("donanımı", saved_doc[0].get_text().replace("\xa0", " "))
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()

    def test_visible_download_and_save_as_real_downloads_zero_dialog(self):
        from uuid import uuid4

        w = self.window
        real_downloads = Path.home() / "Downloads"
        created_files = []

        def cleanup_downloads():
            for p in created_files:
                Path(p).unlink(missing_ok=True)

        self.addCleanup(cleanup_downloads)

        # 1. PDF Stüdyosu: İndir ve Farklı Kaydet görünür olmalı
        w.navigate(2)
        self.app.processEvents()
        self.assertTrue(w.editor.download_button.isVisible())
        self.assertTrue(w.editor.save_button.isVisible())
        self.assertEqual(w.editor.download_button.text(), "İndir")
        self.assertEqual(w.editor.save_button.text(), "Farklı Kaydet")

        # 2. Evrensel Dönüştürücü: İndir ve Farklı Kaydet işlem öncesi bile görünür olmalı
        w.navigate(1)
        self.app.processEvents()
        self.assertTrue(w.convert.download_button.isVisible())
        self.assertTrue(w.convert.save_as_button.isVisible())
        self.assertEqual(w.convert.download_button.text(), "İndir")
        self.assertEqual(w.convert.save_as_button.text(), "Farklı Kaydet")

        # 3. PDF Birleştir & Sırala: İndir ve Farklı Kaydet görünür olmalı
        w.navigate(3)
        self.app.processEvents()
        self.assertTrue(w.merge.download_button.isVisible())
        self.assertTrue(w.merge.save_as_button.isVisible())
        self.assertEqual(w.merge.download_button.text(), "İndir")
        self.assertEqual(w.merge.save_as_button.text(), "Farklı Kaydet")

        # 4. Gerçek Downloads klasörüne diyalog açmadan indirme + (1)/(2) numaralandırma
        tag = uuid4().hex[:8]
        sample_pdf = self.root / f"sayfa_test_{tag}.pdf"
        with fitz.open() as doc:
            doc.new_page(width=400, height=500).insert_text((40, 60), "Gerçek İndirilenler Testi")
            doc.save(sample_pdf)

        sample_png = self.root / f"sayfa_conv_{tag}.png"
        Image.new("RGB", (32, 32), "#2563EB").save(sample_png)

        with patch.object(QFileDialog, "getSaveFileName", side_effect=AssertionError("İndir QFileDialog açmamalı!")), \
             patch.object(QFileDialog, "getExistingDirectory", side_effect=AssertionError("İndir QFileDialog açmamalı!")):

            # PDF Stüdyosu gerçek Downloads klasörüne 3 ardışık indirme
            w.navigate(2)
            try:
                w.editor.load(str(sample_pdf))
                self.app.processEvents()
                self.assertEqual(w.editor.downloads_dir, real_downloads)

                d1 = w.editor.quick_download()
                d2 = w.editor.quick_download()
                d3 = w.editor.quick_download()
                created_files.extend([d1, d2, d3])

                self.assertEqual(Path(d1), real_downloads / f"sayfa_test_{tag}_duzenlenmis.pdf")
                self.assertEqual(Path(d2), real_downloads / f"sayfa_test_{tag}_duzenlenmis (1).pdf")
                self.assertEqual(Path(d3), real_downloads / f"sayfa_test_{tag}_duzenlenmis (2).pdf")
                for p in (d1, d2, d3):
                    self.assertTrue(Path(p).is_file())
                self.assertIn("İndirilenler klasörüne kaydedildi", w.editor.status.text())
            finally:
                with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                    w.editor.close_document()

            # Evrensel Dönüştürücü: doğrudan İndir butonuna tıklayınca diyalogsuz Downloads'a yazar
            w.navigate(1)
            w.convert.add_files([str(sample_png)])
            self.assertEqual(w.convert.downloads_dir, real_downloads)
            self.assertTrue(w.convert.download_button.isEnabled())
            QTest.mouseClick(w.convert.download_button, Qt.LeftButton)
            self.wait_for(w.convert)

            conv_1 = real_downloads / f"sayfa_conv_{tag}.jpg"
            created_files.append(conv_1)
            self.assertTrue(conv_1.is_file())
            self.assertIn("İndirilenler klasörüne kaydedildi", w.convert.status.text())

            # İkinci indirmede üzerine yazmayıp (1) üretir
            conv_2_list = w.convert.download_outputs()
            self.assertEqual(len(conv_2_list), 1)
            created_files.append(conv_2_list[0])
            self.assertEqual(Path(conv_2_list[0]), real_downloads / f"sayfa_conv_{tag} (1).jpg")
            self.assertTrue(Path(conv_2_list[0]).is_file())

            # PDF Birleştir: doğrudan İndir butonuna tıklayınca diyalogsuz çıktı üretir
            merge_dl_dir = self.root / "MergeDownloads"
            w.navigate(3)
            w.merge.downloads_dir = merge_dl_dir
            w.merge.add_files([str(sample_png), str(conv_1)])
            self.assertTrue(w.merge.download_button.isEnabled())
            QTest.mouseClick(w.merge.download_button, Qt.LeftButton)
            self.wait_for(w.merge)
            self.assertTrue((merge_dl_dir / "Birleştirilmiş.pdf").is_file())

        # TR/EN dil geçişi ve Dark/Light tema her 3 ekranda buton metinlerini güncellemeli
        w.apply_language("en", persist=False)
        w.apply_theme("light", persist=False)
        self.app.processEvents()
        self.assertEqual(w.editor.download_button.text(), "Download")
        self.assertEqual(w.editor.save_button.text(), "Save As")
        self.assertEqual(w.convert.download_button.text(), "Download")
        self.assertEqual(w.convert.save_as_button.text(), "Save As")
        self.assertEqual(w.merge.download_button.text(), "Download")
        self.assertEqual(w.merge.save_as_button.text(), "Save As")

        w.apply_language("tr", persist=False)
        w.apply_theme("dark", persist=False)
        self.app.processEvents()
        self.assertEqual(w.editor.download_button.text(), "İndir")
        self.assertEqual(w.editor.save_button.text(), "Farklı Kaydet")
        self.assertEqual(w.convert.download_button.text(), "İndir")
        self.assertEqual(w.convert.save_as_button.text(), "Farklı Kaydet")
        self.assertEqual(w.merge.download_button.text(), "İndir")
        self.assertEqual(w.merge.save_as_button.text(), "Farklı Kaydet")

    def test_inplace_rich_text_htmlbox_preserves_bold_mono_turkish_and_background(self):
        source = self.root / "rich_htmlbox.pdf"
        bg_rgb = (237, 245, 255)
        with fitz.open() as doc:
            page = doc.new_page(width=595, height=842)
            # Renkli arka plan kutusu (silinmemeli)
            page.draw_rect(
                fitz.Rect(36, 70, 560, 190),
                color=(0.58, 0.64, 0.72),
                fill=tuple(c / 255.0 for c in bg_rgb),
                width=1.0,
            )
            x = 50.0
            y = 115.0
            parts = [
                ("İzole Python 3.12 Ar-Ge Ortamı: ", "C:/Windows/Fonts/arialbd.ttf", "H1", (17 / 255.0, 24 / 255.0, 39 / 255.0)),
                ("Windows 11 üzerinde ", "C:/Windows/Fonts/arial.ttf", "R1", (31 / 255.0, 41 / 255.0, 55 / 255.0)),
                ("Bedlab_proje", "C:/Windows/Fonts/consola.ttf", "M1", (15 / 255.0, 118 / 255.0, 110 / 255.0)),
                (" ğüşiöçİĞÜŞÖÇ çalışıyor.", "C:/Windows/Fonts/arial.ttf", "R2", (31 / 255.0, 41 / 255.0, 55 / 255.0)),
            ]
            for txt, fpath, fname, col in parts:
                page.insert_text((x, y), txt, fontfile=fpath, fontname=fname, fontsize=11, color=col)
                x += fitz.Font(fontfile=fpath).text_length(txt, fontsize=11)
            doc.save(source)

        editor = self.window.editor
        self.window.navigate(2)
        try:
            editor.load(str(source))
            self.app.processEvents()

            blk = next(b for b in editor.model.paragraph_blocks(0) if "İzole Python" in b["text"].replace("\xa0", " "))
            cx = (blk["bbox"][0] + blk["bbox"][2]) * 0.5
            cy = (blk["bbox"][1] + blk["bbox"][3]) * 0.5
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=editor.view.mapFromScene(QPointF(cx, cy)))
            self.app.processEvents()

            # Yerinde (In-Place) QTextEdit canlı olarak görünmeli ve tüm stilli parçaları içermeli
            self.assertTrue(editor.inline_editor.isVisible())
            inline_plain = editor.inline_editor.toPlainText()
            self.assertIn("İzole Python 3.12 Ar-Ge Ortamı:", inline_plain)
            self.assertIn("Bedlab_proje", inline_plain)
            self.assertIn("ğüşiöçİĞÜŞÖÇ", inline_plain)

            # QTextCursor ile sondaki kelimeyi ("çalışıyor." -> "tamamlandı.") değiştir
            cursor = editor.inline_editor.textCursor()
            idx = inline_plain.find("çalışıyor.")
            self.assertGreaterEqual(idx, 0)
            cursor.setPosition(idx)
            cursor.setPosition(idx + len("çalışıyor."), cursor.MoveMode.KeepAnchor)
            cursor.insertText("tamamlandı.")

            # "Windows" kelimesini seçip üst araç çubuğundan İtalik uygula
            updated_plain = editor.inline_editor.toPlainText()
            w_idx = updated_plain.find("Windows")
            self.assertGreaterEqual(w_idx, 0)
            cursor.setPosition(w_idx)
            cursor.setPosition(w_idx + len("Windows"), cursor.MoveMode.KeepAnchor)
            editor.inline_editor.setTextCursor(cursor)
            editor.italic_btn.click()
            self.app.processEvents()

            # Boş alana (kutunun dışına) tıklayarak değişikliği onayla ve kaydet
            outside_pos = editor.view.mapFromScene(QPointF(100, 320))
            QTest.mouseClick(editor.view.viewport(), Qt.LeftButton, pos=outside_pos)
            self.app.processEvents()
            self.assertFalse(editor.inline_editor.isVisible())

            dest = self.root / "rich_htmlbox_saved.pdf"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
                self.assertTrue(editor.save())

            with fitz.open(dest) as saved_doc:
                p0 = saved_doc[0]
                spans = [
                    sp
                    for b in p0.get_text("dict").get("blocks", [])
                    for ln in b.get("lines", [])
                    for sp in ln.get("spans", [])
                    if sp.get("text", "").strip()
                ]
                norm = lambda s: s["text"].replace("\xa0", " ")
                bold_sp = next(s for s in spans if "İzole" in norm(s))
                mono_sp = next(s for s in spans if "Bedlab_proje" in norm(s))
                win_sp = next(s for s in spans if "Windows" in norm(s))
                full_text = p0.get_text().replace("\xa0", " ")

                # 1. Kalın başlık hâlâ Bold
                self.assertTrue(bool(bold_sp["flags"] & 16) or "bold" in bold_sp["font"].lower())
                # 2. Monospace kod stili ve rengi korunmuş
                self.assertTrue(bool(mono_sp["flags"] & 8) or "consola" in mono_sp["font"].lower())
                self.assertEqual(int(mono_sp["color"]) & 0xffffff, 0x0f766e)
                # Araç çubuğundan uygulanan İtalik de işlenmiş
                self.assertTrue(bool(win_sp["flags"] & 2) or "italic" in win_sp["font"].lower())
                # 3. Türkçe karakterler eksiksiz ve kelime değişimi tamamlanmış
                self.assertIn("ğüşiöçİĞÜŞÖÇ", full_text)
                self.assertIn("tamamlandı.", full_text)
                self.assertNotIn("çalışıyor.", full_text)
                # 4. Arka plan çizimi ve rengi silinmemiş
                self.assertGreaterEqual(len(p0.get_drawings()), 1)
                bg_pix = p0.get_pixmap(clip=fitz.Rect(45, 155, 120, 175), colorspace=fitz.csRGB, alpha=False)
                bg_arr = np.frombuffer(bg_pix.samples, dtype=np.uint8).reshape(bg_pix.height, bg_pix.width, 3)
                bg_med = tuple(int(np.median(bg_arr[:, :, ch])) for ch in range(3))
                self.assertEqual(bg_med, bg_rgb)
        finally:
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
                editor.close_document()


if __name__ == "__main__":
    unittest.main()
