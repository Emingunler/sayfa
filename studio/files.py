"""Evrensel Dosya Dönüştürücü ve PDF Birleştir & Sırala ekranları."""
from pathlib import Path
import shutil

from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog,
                               QFrame, QHBoxLayout, QListWidget, QListWidgetItem,
                               QMenu, QMessageBox, QProgressBar, QSizePolicy,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from converters.registry import detect_category, targets_for
from .design import (button, default_downloads_dir, label, page_layout,
                     refresh_widget_icons, svg_icon, unique_numbered_path)
from .i18n import tr
from .theme import get_palette_tokens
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
        self.downloads_dir = default_downloads_dir()
        self.last_outputs = []
        self._inputs_dirty = False
        self._pending_mode = None
        self.setAcceptDrops(True)

        title = tr("nav_merge") if merge else tr("nav_convert")
        subtitle = tr("merge_subtitle") if merge else tr("convert_subtitle")
        layout = page_layout(self, title, subtitle)

        self.selection_bar = QWidget()
        selection = QHBoxLayout(self.selection_bar)
        selection.setContentsMargins(0, 0, 0, 0)
        selection.setSpacing(8)
        self.select_button = QToolButton()
        self.select_button.setText(tr("select_all"))
        self.select_button.setCursor(Qt.PointingHandCursor)
        self.select_button.setPopupMode(QToolButton.MenuButtonPopup)
        menu = QMenu(self.select_button)
        self.invert_action = menu.addAction(tr("invert_selection"), lambda: self.mark_rows("invert"))
        self.clear_marks_action = menu.addAction(tr("clear_marks"), lambda: self.mark_rows("none"))
        self.select_button.setMenu(menu)
        self.select_button.clicked.connect(lambda: self.mark_rows("toggle"))
        selection.addWidget(self.select_button)
        self.remove_button = button(tr("remove_selected"), self.remove, icon_name="trash")
        selection.addWidget(self.remove_button)
        self.clear_all_button = button(tr("clear_all"), self.clear_files, icon_name="close")
        selection.addWidget(self.clear_all_button)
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
        self.empty_picture = label("")
        self.empty_picture.setAlignment(Qt.AlignCenter)
        self.empty_picture.setPixmap(svg_icon("merge" if merge else "upload", "#818CF8", 40).pixmap(40, 40))
        middle.addWidget(self.empty_picture)
        self.empty_title = label(tr("drop_merge_title") if merge else tr("drop_convert_title"), "heading")
        middle.addWidget(self.empty_title)
        self.empty_hint = label(tr("drop_multi_hint"), "hint")
        middle.addWidget(self.empty_hint)
        self.empty_pick_btn = button(tr("choose_files"), self.choose, "primary", icon_name="plus")
        middle.addWidget(self.empty_pick_btn, 0, Qt.AlignHCenter)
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
        self.add_btn = button(tr("add_files"), self.choose, icon_name="plus")
        row.addWidget(self.add_btn)
        self.up_btn = None
        self.down_btn = None
        if merge:
            self.up_btn = button(tr("move_up"), lambda: self.move(-1), icon_name="arrow_up")
            self.down_btn = button(tr("move_down"), lambda: self.move(1), icon_name="arrow_down")
            row.addWidget(self.up_btn)
            row.addWidget(self.down_btn)
        row.addStretch()
        self.start = button(tr("create_pdf") if merge else tr("convert_btn"), self.begin, "primary", icon_name="check")
        row.addWidget(self.start)
        layout.addWidget(self.tools)
        self.tools.hide()

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.status = label("", "hint", True)
        bottom.addWidget(self.status, 1)
        self.download_button = button(tr("download_btn"), self.download_outputs, "primary", icon_name="download")
        self.download_button.setEnabled(False)
        bottom.addWidget(self.download_button)
        self.save_as_button = button(tr("save_as"), self.save_outputs_as, icon_name="save")
        self.save_as_button.setEnabled(False)
        bottom.addWidget(self.save_as_button)
        self.reveal = button(tr("open_folder_btn"), self.open_folder, icon_name="folder")
        self.reveal.hide()
        bottom.addWidget(self.reveal)
        layout.addLayout(bottom)

    def retranslate_ui(self):
        self._page_title_label.setText(tr("nav_merge") if self.merge else tr("nav_convert"))
        self._page_subtitle_label.setText(tr("merge_subtitle") if self.merge else tr("convert_subtitle"))
        self.select_button.setText(tr("select_all"))
        self.invert_action.setText(tr("invert_selection"))
        self.clear_marks_action.setText(tr("clear_marks"))
        self.remove_button.setText(tr("remove_selected"))
        self.clear_all_button.setText(tr("clear_all"))
        self.empty_title.setText(tr("drop_merge_title") if self.merge else tr("drop_convert_title"))
        self.empty_hint.setText(tr("drop_multi_hint"))
        self.empty_pick_btn.setText(tr("choose_files"))
        self.add_btn.setText(tr("add_files"))
        if self.up_btn is not None:
            self.up_btn.setText(tr("move_up"))
        if self.down_btn is not None:
            self.down_btn.setText(tr("move_down"))
        self.start.setText(tr("create_pdf") if self.merge else tr("convert_btn"))
        self.download_button.setText(tr("download_btn"))
        self.save_as_button.setText(tr("save_as"))
        self.reveal.setText(tr("open_folder_btn"))

        for index in range(self.list.count()):
            item = self.list.item(index)
            path = Path(item.data(Qt.UserRole))
            row_w = self.list.itemWidget(item)
            if row_w is not None:
                box = row_w.findChild(QCheckBox)
                if box is not None:
                    box.setAccessibleName(tr("mark_file_accessible", name=path.name))
                combo = row_w.findChild(QComboBox)
                if combo is not None:
                    combo.setAccessibleName(tr("format_file_accessible", name=path.name))
                    for ci in range(combo.count()):
                        fmt = combo.itemData(ci)
                        combo.setItemText(ci, self._format_label(fmt))
        self.sync_marks()

    def apply_theme(self, theme_name=None):
        refresh_widget_icons(self, theme_name)
        tokens = get_palette_tokens(theme_name)
        self.empty_picture.setPixmap(svg_icon("merge" if self.merge else "upload", tokens["accent"], 40).pixmap(40, 40))

    @staticmethod
    def _format_label(fmt):
        if fmt == "compress":
            return tr("fmt_compress")
        if fmt == "split":
            return tr("fmt_split")
        return fmt.upper()

    def _set_drag(self, active):
        if self.empty_card.property("dragActive") != active:
            self.empty_card.setProperty("dragActive", active)
            self.empty_card.style().unpolish(self.empty_card)
            self.empty_card.style().polish(self.empty_card)

    def _toast(self, message, level="info"):
        if self.notify:
            self.notify(message, level)
        elif level in ("warning", "error"):
            QMessageBox.warning(self, tr("nav_merge") if self.merge else tr("nav_convert"), message)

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
        filters = tr("files_filter_merge") if self.merge else tr("all_files_filter")
        paths, _ = QFileDialog.getOpenFileNames(self, tr("choose_files"), "", filters)
        self.add_files(paths)

    def add_files(self, paths):
        if self.thread is not None:
            return
        errors = []
        tokens = get_palette_tokens()
        for value in paths:
            path = Path(value)
            try:
                if not path.is_file():
                    raise ValueError(tr("err_not_found", name=path.name))
                category, ext = detect_category(path.name)
                if self.merge and category not in ("PDF", "Görsel"):
                    raise ValueError(tr("err_merge_type", name=path.name))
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
            check.setAccessibleName(tr("mark_file_accessible", name=path.name))
            check.toggled.connect(self.sync_marks)
            row.addWidget(check)

            symbol = label("")
            symbol.setPixmap(svg_icon("file", tokens["icon_muted"], 18).pixmap(18, 18))
            row.addWidget(symbol)

            name = label(path.name)
            name.setToolTip(str(path))
            name.setMinimumWidth(20)
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            row.addWidget(name, 1)

            if not self.merge:
                row.addWidget(label(ext.upper(), "kbd"))
                formats = QComboBox()
                formats.setAccessibleName(tr("format_file_accessible", name=path.name))
                for fmt in targets_for(path.name):
                    formats.addItem(self._format_label(fmt), fmt)
                formats.currentIndexChanged.connect(lambda i, f=formats, it=item: self._on_format_changed(f, it, i))
                item.setData(Qt.UserRole + 1, formats.currentData())
                row.addWidget(formats)
            self.list.setItemWidget(item, widget)
            self._inputs_dirty = True
        self.sync_count()
        if errors:
            self._toast(" | ".join(errors[:2]), "warning")

    def _on_format_changed(self, combo, item, index):
        item.setData(Qt.UserRole + 1, combo.itemData(index))
        self._inputs_dirty = True

    def _sync_export_buttons(self):
        ready = self.thread is None and (self.list.count() > 0 or bool(self.last_outputs))
        self.download_button.setEnabled(ready)
        self.save_as_button.setEnabled(ready)

    def sync_count(self):
        count = self.list.count()
        self.stack.setCurrentIndex(int(count > 0))
        self.tools.setVisible(count > 0)
        self.selection_bar.setVisible(count > 0)
        self.sync_marks()
        self._sync_export_buttons()

    def checks(self):
        for index in range(self.list.count()):
            row = self.list.itemWidget(self.list.item(index))
            yield row.findChild(QCheckBox)

    def sync_marks(self):
        count = self.list.count()
        checked = sum(box.isChecked() for box in self.checks())
        self.remove_button.setEnabled(checked > 0)
        if checked:
            self.status.setText(tr("status_files_checked", count=count, checked=checked))
        elif count:
            self.status.setText(tr("status_files", count=count))
        else:
            self.status.setText("")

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
        if marked:
            self._inputs_dirty = True
        self.sync_count()

    def clear_files(self):
        if self.thread:
            return
        self.list.clear()
        self.last_outputs = []
        self._inputs_dirty = True
        self.reveal.hide()
        self.sync_count()

    def move(self, step):
        index = self.list.currentRow()
        target = index + step
        if index >= 0 and 0 <= target < self.list.count():
            root = self.list.rootIndex()
            self.list.model().moveRow(root, index, root, target + int(step > 0))
            self.list.setCurrentRow(target)
            self._inputs_dirty = True

    def _start_jobs(self, jobs, folder, mode="save_as"):
        self._pending_mode = mode
        self.last_folder = Path(folder)
        self.last_outputs = []
        self.reveal.hide()
        self.list.setEnabled(False)
        self.tools.setEnabled(False)
        self.selection_bar.setEnabled(False)
        self.download_button.setEnabled(False)
        self.save_as_button.setEnabled(False)
        self.progress.setRange(0, 0 if len(jobs) == 1 else len(jobs))
        self.progress.show()
        self.thread = JobThread(jobs, self)
        self.thread.progress.connect(self.update_progress)
        self.thread.result.connect(self.show_result)
        self.thread.finished.connect(self.finished)
        self.thread.start()

    def begin(self):
        items = [self.list.item(i) for i in range(self.list.count())]
        if not items or self.thread:
            return
        if self.merge:
            value, _ = QFileDialog.getSaveFileName(self, tr("dialog_save_merged"), tr("default_merged_name"), "PDF (*.pdf)")
            if not value:
                return
            source_paths = [it.data(Qt.UserRole) for it in items]
            jobs = [dict(action="assemble", sources=source_paths, destination=value)]
            folder = Path(value).parent
        else:
            value = QFileDialog.getExistingDirectory(self, tr("dialog_output_dir"), str(self.last_folder or ""))
            if not value:
                return
            jobs = [
                dict(action="convert", sources=[it.data(Qt.UserRole)], target=it.data(Qt.UserRole + 1), destination=value)
                for it in items
            ]
            folder = Path(value)
        self._start_jobs(jobs, folder, mode="save_as")

    def update_progress(self, index, name):
        self.progress.setValue(index)
        self.status.setText(tr("status_processing", name=name))

    def show_result(self, outputs, errors):
        self.last_outputs = [str(Path(p)) for p in outputs if Path(p).is_file()]
        self._inputs_dirty = False
        mode = self._pending_mode
        self._pending_mode = None
        if mode == "download" and self.last_outputs and not errors:
            if len(self.last_outputs) == 1:
                msg = tr("saved_to_downloads", name=Path(self.last_outputs[0]).name)
            else:
                msg = tr("saved_multi_to_downloads", count=len(self.last_outputs))
            self.status.setText(msg)
            self._toast(msg, "success")
        else:
            msg = tr("status_saved", count=len(outputs))
            if errors:
                msg += tr("status_failed_suffix", errors=len(errors))
            self.status.setText(msg)
            if outputs:
                self._toast(tr("toast_saved_multi", count=len(outputs)), "success")
            if errors:
                self._toast(errors[0][:240], "error")
        self.reveal.setVisible(bool(self.last_outputs))
        if outputs:
            self.completed.emit(outputs, "merge" if self.merge else "convert")
        self._sync_export_buttons()

    def download_outputs(self):
        if self.thread is not None:
            return []
        valid = [Path(p) for p in self.last_outputs if Path(p).is_file()]
        if valid and not self._inputs_dirty:
            saved = []
            for src in valid:
                dest = unique_numbered_path(self.downloads_dir, src.name)
                shutil.copy2(src, dest)
                saved.append(str(dest))
            self.last_folder = self.downloads_dir
            self.reveal.show()
            if len(saved) == 1:
                msg = tr("saved_to_downloads", name=Path(saved[0]).name)
            else:
                msg = tr("saved_multi_to_downloads", count=len(saved))
            self.status.setText(msg)
            self._toast(msg, "success")
            return saved
        if self.list.count() > 0:
            items = [self.list.item(i) for i in range(self.list.count())]
            dl_dir = Path(self.downloads_dir)
            dl_dir.mkdir(parents=True, exist_ok=True)
            if self.merge:
                dest = unique_numbered_path(dl_dir, tr("default_merged_name"))
                jobs = [dict(action="assemble", sources=[it.data(Qt.UserRole) for it in items], destination=str(dest))]
            else:
                jobs = [
                    dict(action="convert", sources=[it.data(Qt.UserRole)], target=it.data(Qt.UserRole + 1), destination=str(dl_dir))
                    for it in items
                ]
            self._start_jobs(jobs, dl_dir, mode="download")
        return []

    def save_outputs_as(self):
        if self.thread is not None:
            return []
        valid = [Path(p) for p in self.last_outputs if Path(p).is_file()]
        if valid and not self._inputs_dirty:
            saved = []
            if len(valid) == 1:
                src = valid[0]
                ext = src.suffix.lstrip(".").upper()
                filt = f"{ext} (*{src.suffix});;{tr('all_files_filter')}" if src.suffix else tr("all_files_filter")
                target, _ = QFileDialog.getSaveFileName(self, tr("dialog_save_file"), src.name, filt)
                if not target:
                    return []
                dest = Path(target)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                saved.append(str(dest))
                self.last_folder = dest.parent
                msg = tr("saved_to_path", name=dest.name)
            else:
                folder = QFileDialog.getExistingDirectory(self, tr("dialog_output_dir"), str(self.last_folder or ""))
                if not folder:
                    return []
                dest_dir = Path(folder)
                for src in valid:
                    dest = unique_numbered_path(dest_dir, src.name)
                    shutil.copy2(src, dest)
                    saved.append(str(dest))
                self.last_folder = dest_dir
                msg = tr("toast_saved_multi", count=len(saved))
            self.reveal.show()
            self.status.setText(msg)
            self._toast(msg, "success")
            return saved
        if self.list.count() > 0:
            self.begin()
        return []

    def finished(self):
        self.thread.deleteLater()
        self.thread = None
        self.list.setEnabled(True)
        self.tools.setEnabled(True)
        self.selection_bar.setEnabled(True)
        self.progress.hide()
        self._sync_export_buttons()

    def open_folder(self):
        if self.last_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_folder)))
