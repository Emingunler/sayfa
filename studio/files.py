"""Evrensel Dosya Dönüştürücü ve PDF Birleştir & Sırala ekranları."""
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog,
                               QFrame, QHBoxLayout, QListWidget, QListWidgetItem,
                               QMenu, QMessageBox, QProgressBar, QSizePolicy,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from converters.registry import detect_category, targets_for
from .design import LABELS, button, label, page_layout, svg_icon
from .work import JobThread


def dropped_paths(event):
    return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]


class FileList(QListWidget):
    dropped = Signal(list)
    check_all = Signal()
    remove_checked = Signal()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.SelectAll):
            self.check_all.emit()
        elif event.matches(QKeySequence.Delete):
            self.remove_checked.emit()
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if dropped_paths(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if dropped_paths(event):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        paths = dropped_paths(event)
        if paths:
            self.dropped.emit(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class FilesPage(QWidget):
    completed = Signal(list, str)

    def __init__(self, merge=False, notify=None):
        super().__init__()
        self.merge = merge
        self.notify = notify
        self.thread = None
        self.last_folder = None
        self.setAcceptDrops(True)

        subtitle = (
            "PDF ve görselleri ekleyin, sürükleyerek sırasını belirleyip tek belgede birleştirin."
            if merge else
            "Belgeleri, görselleri, tabloları ve medyayı ekleyin; her dosya için çıktı biçimi seçin."
        )
        layout = page_layout(self, LABELS[3 if merge else 1], subtitle)

        self.selection_bar = QWidget()
        selection = QHBoxLayout(self.selection_bar)
        selection.setContentsMargins(0, 0, 0, 0)
        selection.setSpacing(8)
        self.select_button = QToolButton()
        self.select_button.setText("Tümünü Seç")
        self.select_button.setCursor(Qt.PointingHandCursor)
        self.select_button.setPopupMode(QToolButton.MenuButtonPopup)
        menu = QMenu(self.select_button)
        menu.addAction("Seçimi Tersine Çevir", lambda: self.mark_rows("invert"))
        menu.addAction("İşaretleri Kaldır", lambda: self.mark_rows("none"))
        self.select_button.setMenu(menu)
        self.select_button.clicked.connect(lambda: self.mark_rows("toggle"))
        selection.addWidget(self.select_button)
        self.remove_button = button("Seçilenleri Kaldır", self.remove, icon_name="trash")
        selection.addWidget(self.remove_button)
        selection.addWidget(button("Tümünü Temizle", self.clear_files, icon_name="close"))
        selection.addStretch()
        layout.addWidget(self.selection_bar)
        self.selection_bar.hide()

        QShortcut(QKeySequence.SelectAll, self, activated=lambda: self.mark_rows("all"))
        QShortcut(QKeySequence.Delete, self, activated=self.remove)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.empty_card = QFrame()
        self.empty_card.setObjectName("dropCard")
        self.empty_card.setProperty("dragActive", False)
        middle = QVBoxLayout(self.empty_card)
        middle.setAlignment(Qt.AlignCenter)
        middle.setSpacing(14)
        picture = label("")
        picture.setAlignment(Qt.AlignCenter)
        picture.setPixmap(svg_icon("merge" if merge else "upload", "#818CF8", 40).pixmap(40, 40))
        middle.addWidget(picture)
        middle.addWidget(label("PDF veya görselleri buraya bırakın" if merge else "Dosyaları buraya bırakın", "heading"))
        middle.addWidget(label("Çoklu dosya seçimi ve sürükle-bırak desteklenir.", "hint"))
        middle.addWidget(button("Dosya Seç", self.choose, "primary", icon_name="plus"), 0, Qt.AlignHCenter)
        self.stack.addWidget(self.empty_card)

        self.list = FileList()
        self.list.check_all.connect(lambda: self.mark_rows("all"))
        self.list.remove_checked.connect(self.remove)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setAcceptDrops(True)
        if merge:
            self.list.setDragDropMode(QAbstractItemView.InternalMove)
            self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.dropped.connect(self.add_files)
        self.stack.addWidget(self.list)

        self.tools = QWidget()
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(button("Dosya Ekle", self.choose, icon_name="plus"))
        if merge:
            row.addWidget(button("Yukarı", lambda: self.move(-1), icon_name="arrow_up"))
            row.addWidget(button("Aşağı", lambda: self.move(1), icon_name="arrow_down"))
        row.addStretch()
        self.start = button("PDF Oluştur" if merge else "Dönüştür", self.begin, "primary", icon_name="check")
        row.addWidget(self.start)
        layout.addWidget(self.tools)
        self.tools.hide()

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)

        bottom = QHBoxLayout()
        self.status = label("", "hint", True)
        bottom.addWidget(self.status, 1)
        self.reveal = button("Çıktı Klasörünü Aç", self.open_folder, icon_name="folder")
        self.reveal.hide()
        bottom.addWidget(self.reveal)
        layout.addLayout(bottom)

    def _set_drag(self, active):
        if self.empty_card.property("dragActive") != active:
            self.empty_card.setProperty("dragActive", active)
            self.empty_card.style().unpolish(self.empty_card)
            self.empty_card.style().polish(self.empty_card)

    def _toast(self, message, level="info"):
        if self.notify:
            self.notify(message, level)
        elif level in ("warning", "error"):
            QMessageBox.warning(self, LABELS[3 if self.merge else 1], message)

    def dragEnterEvent(self, event):
        if self.thread is None and dropped_paths(event):
            self._set_drag(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._set_drag(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drag(False)
        self.add_files(dropped_paths(event))
        event.acceptProposedAction()

    def choose(self):
        filters = (
            "PDF ve görseller (*.pdf *.png *.jpg *.jpeg *.webp *.avif *.heic *.heif *.tif *.tiff "
            "*.bmp *.gif *.ico *.tga *.svg)" if self.merge else "Tüm dosyalar (*)"
        )
        paths, _ = QFileDialog.getOpenFileNames(self, "Dosya Seç", "", filters)
        self.add_files(paths)

    def add_files(self, paths):
        if self.thread is not None:
            return
        errors = []
        for value in paths:
            path = Path(value)
            try:
                if not path.is_file():
                    raise ValueError(f"Dosya bulunamadı: {path.name}")
                category, ext = detect_category(path.name)
                if self.merge and category not in ("PDF", "Görsel"):
                    raise ValueError(f"{path.name} bir PDF veya görsel olmalı.")
            except ValueError as exc:
                errors.append(str(exc))
                continue
            item = QListWidgetItem(self.list)
            item.setData(Qt.UserRole, str(path.resolve()))
            item.setToolTip(str(path))
            item.setData(Qt.AccessibleTextRole, path.name)
            item.setSizeHint(QSize(0, 48 if self.merge else 56))

            widget = QWidget()
            row = QHBoxLayout(widget)
            row.setContentsMargins(10, 0, 10, 0)
            row.setSpacing(10)
            check = QCheckBox()
            check.setAccessibleName(f"{path.name} dosyasını işaretle")
            check.toggled.connect(self.sync_marks)
            row.addWidget(check)

            symbol = label("")
            symbol.setPixmap(svg_icon("file", "#94A3B8", 18).pixmap(18, 18))
            row.addWidget(symbol)

            name = label(path.name)
            name.setToolTip(str(path))
            name.setMinimumWidth(20)
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            row.addWidget(name, 1)

            if not self.merge:
                row.addWidget(label(ext.upper(), "kbd"))
                formats = QComboBox()
                formats.setAccessibleName(f"{path.name} çıktı biçimi")
                for fmt in targets_for(path.name):
                    title = {"compress": "PDF sıkıştır", "split": "Sayfaları ayır"}.get(fmt, fmt.upper())
                    formats.addItem(title, fmt)
                formats.currentIndexChanged.connect(lambda i, f=formats, it=item: it.setData(Qt.UserRole + 1, f.itemData(i)))
                item.setData(Qt.UserRole + 1, formats.currentData())
                row.addWidget(formats)
            self.list.setItemWidget(item, widget)
        self.sync_count()
        if errors:
            self._toast(" | ".join(errors[:2]), "warning")

    def sync_count(self):
        count = self.list.count()
        self.stack.setCurrentIndex(int(count > 0))
        self.tools.setVisible(count > 0)
        self.selection_bar.setVisible(count > 0)
        self.sync_marks()

    def checks(self):
        for index in range(self.list.count()):
            row = self.list.itemWidget(self.list.item(index))
            yield row.findChild(QCheckBox)

    def sync_marks(self):
        count = self.list.count()
        checked = sum(box.isChecked() for box in self.checks())
        self.remove_button.setEnabled(checked > 0)
        self.status.setText(f"{count} dosya · {checked} işaretli" if checked else (f"{count} dosya" if count else ""))

    def mark_rows(self, action):
        if self.thread:
            return
        boxes = list(self.checks())
        state = action == "all" or (action == "toggle" and not all(box.isChecked() for box in boxes))
        for box in boxes:
            box.blockSignals(True)
            box.setChecked(not box.isChecked() if action == "invert" else state)
            box.blockSignals(False)
        self.sync_marks()

    def remove(self):
        if self.thread:
            return
        marked = [i for i, box in enumerate(self.checks()) if box.isChecked()]
        for index in reversed(marked):
            self.list.takeItem(index)
        self.sync_count()

    def clear_files(self):
        if self.thread:
            return
        self.list.clear()
        self.sync_count()

    def move(self, step):
        index = self.list.currentRow()
        target = index + step
        if index >= 0 and 0 <= target < self.list.count():
            root = self.list.rootIndex()
            self.list.model().moveRow(root, index, root, target + int(step > 0))
            self.list.setCurrentRow(target)

    def begin(self):
        items = [self.list.item(i) for i in range(self.list.count())]
        if not items or self.thread:
            return
        if self.merge:
            value, _ = QFileDialog.getSaveFileName(self, "Birleştirilmiş PDF'i Kaydet", "Birleştirilmiş.pdf", "PDF (*.pdf)")
            if not value:
                return
            source_paths = [it.data(Qt.UserRole) for it in items]
            jobs = [dict(action="assemble", sources=source_paths, destination=value)]
        else:
            value = QFileDialog.getExistingDirectory(self, "Çıktı Klasörünü Seç", str(self.last_folder or ""))
            if not value:
                return
            jobs = [
                dict(action="convert", sources=[it.data(Qt.UserRole)], target=it.data(Qt.UserRole + 1), destination=value)
                for it in items
            ]
        self.last_folder = Path(value).parent if self.merge else Path(value)
        self.reveal.hide()
        self.list.setEnabled(False)
        self.tools.setEnabled(False)
        self.selection_bar.setEnabled(False)
        self.progress.setRange(0, 0 if len(jobs) == 1 else len(jobs))
        self.progress.show()
        self.thread = JobThread(jobs, self)
        self.thread.progress.connect(self.update_progress)
        self.thread.result.connect(self.show_result)
        self.thread.finished.connect(self.finished)
        self.thread.start()

    def update_progress(self, index, name):
        self.progress.setValue(index)
        self.status.setText(f"İşleniyor · {name}")

    def show_result(self, outputs, errors):
        self.status.setText(
            f"{len(outputs)} dosya kaydedildi." + (f" {len(errors)} işlem tamamlanamadı." if errors else "")
        )
        self.reveal.setVisible(bool(outputs))
        if outputs:
            self.completed.emit(outputs, "merge" if self.merge else "convert")
            self._toast(f"{len(outputs)} dosya başarıyla kaydedildi.", "success")
        if errors:
            self._toast(errors[0][:240], "error")

    def finished(self):
        self.thread.deleteLater()
        self.thread = None
        self.list.setEnabled(True)
        self.tools.setEnabled(True)
        self.selection_bar.setEnabled(True)
        self.progress.hide()

    def open_folder(self):
        if self.last_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_folder)))
