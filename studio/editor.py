"""Figma tarzı tuval, yüzen araç çubuğu ve gerçek metin/görsel/çizim düzenleme stüdyosu."""
import html as html_lib
import math
from pathlib import Path

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QBrush, QColor, QDesktopServices, QFont, QIcon, QImage,
                           QKeySequence, QPainter, QPen, QPixmap, QPolygonF,
                           QShortcut, QTextCharFormat)
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFrame, QGraphicsDropShadowEffect, QGraphicsLineItem,
                               QGraphicsObject, QGraphicsPolygonItem, QGraphicsScene,
                               QGraphicsView, QHBoxLayout, QInputDialog, QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPushButton, QScrollArea, QSpinBox, QSplitter,
                               QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

from .design import (button, default_downloads_dir, label, refresh_widget_icons,
                     svg_icon, tool_button, unique_numbered_path)
from .files import dropped_paths
from .i18n import tr
from .pdfmodel import FONT_FAMILIES, PdfModel, detect_font_style
from .theme import get_palette_tokens


def raster(page, scale):
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
    image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
    return QPixmap.fromImage(image.copy())


def _constrain_draw_point(origin, current, mode):
    dx = current.x() - origin.x()
    dy = current.y() - origin.y()
    if mode in ("line", "arrow"):
        if abs(dx) >= abs(dy):
            return QPointF(current.x(), origin.y())
        return QPointF(origin.x(), current.y())
    if mode == "rect":
        side = max(abs(dx), abs(dy))
        sx = 1.0 if dx >= 0 else -1.0
        sy = 1.0 if dy >= 0 else -1.0
        return QPointF(origin.x() + sx * side, origin.y() + sy * side)
    return current


class ImagePlacementItem(QGraphicsObject):
    """Sayfa üzerinde sürüklenebilir ve köşelerden orantılı boyutlandırılabilir canlı görsel çerçevesi."""
    confirmed = Signal()
    rect_changed = Signal(QRectF)

    def __init__(self, image_path, initial_rect, page_bounds):
        super().__init__()
        self.image_path = str(image_path)
        self.pixmap = QPixmap(self.image_path)
        self.page_bounds = QRectF(page_bounds)
        self._rect = QRectF(initial_rect).normalized()
        self._aspect = max(0.05, self._rect.width() / max(1.0, self._rect.height()))
        self._drag_mode = None
        self._drag_start = QPointF()
        self._orig_rect = QRectF(self._rect)
        self.setZValue(40)
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.LeftButton)

    def scene_rect(self):
        return QRectF(self._rect)

    def set_rect(self, rect):
        r = QRectF(rect).normalized().intersected(self.page_bounds)
        if r.width() >= 16 and r.height() >= 16:
            self.prepareGeometryChange()
            self._rect = r
            self.update()
            self.rect_changed.emit(QRectF(self._rect))

    def _handles(self):
        r = self._rect
        return {
            "tl": r.topLeft(),
            "tr": r.topRight(),
            "bl": r.bottomLeft(),
            "br": r.bottomRight(),
        }

    def _hit_handle(self, pos):
        tol = max(8.0, min(14.0, min(self._rect.width(), self._rect.height()) * 0.22))
        for key, pt in self._handles().items():
            if abs(pos.x() - pt.x()) <= tol and abs(pos.y() - pt.y()) <= tol:
                return key
        return None

    def boundingRect(self):
        return self._rect.adjusted(-10, -10, 10, 10)

    def paint(self, painter, option, widget=None):
        painter.save()
        if not self.pixmap.isNull():
            painter.drawPixmap(self._rect.toRect(), self.pixmap)
        pen = QPen(QColor("#3B82F6"), 1.8)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(59, 130, 246, 22)))
        painter.drawRect(self._rect)

        handle_pen = QPen(QColor("#0F121A"), 1.2)
        handle_pen.setCosmetic(True)
        painter.setPen(handle_pen)
        painter.setBrush(QBrush(QColor("#3B82F6")))
        hs = max(5.0, min(8.0, min(self._rect.width(), self._rect.height()) * 0.12))
        for pt in self._handles().values():
            painter.drawRect(QRectF(pt.x() - hs * 0.5, pt.y() - hs * 0.5, hs, hs))
        painter.restore()

    def hoverMoveEvent(self, event):
        handle = self._hit_handle(event.pos())
        if handle in ("tl", "br"):
            self.setCursor(Qt.SizeFDiagCursor)
        elif handle in ("tr", "bl"):
            self.setCursor(Qt.SizeBDiagCursor)
        else:
            self.setCursor(Qt.SizeAllCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.pos()
            self._drag_mode = self._hit_handle(pos) or "move"
            self._drag_start = pos
            self._orig_rect = QRectF(self._rect)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_mode is None:
            return
        pos = event.pos()
        self.prepareGeometryChange()
        if self._drag_mode == "move":
            delta = pos - self._drag_start
            nx = max(self.page_bounds.left(), min(self.page_bounds.right() - self._orig_rect.width(), self._orig_rect.left() + delta.x()))
            ny = max(self.page_bounds.top(), min(self.page_bounds.bottom() - self._orig_rect.height(), self._orig_rect.top() + delta.y()))
            self._rect = QRectF(nx, ny, self._orig_rect.width(), self._orig_rect.height())
        else:
            anchors = {
                "tl": self._orig_rect.bottomRight(),
                "tr": self._orig_rect.bottomLeft(),
                "bl": self._orig_rect.topRight(),
                "br": self._orig_rect.topLeft(),
            }
            anchor = anchors[self._drag_mode]
            sx = -1.0 if self._drag_mode in ("tl", "bl") else 1.0
            sy = -1.0 if self._drag_mode in ("tl", "tr") else 1.0
            raw_w = max(16.0, (pos.x() - anchor.x()) * sx)
            raw_h = max(16.0, (pos.y() - anchor.y()) * sy)
            if raw_w / self._aspect >= raw_h:
                w = raw_w
                h = w / self._aspect
            else:
                h = raw_h
                w = h * self._aspect
            max_w = (anchor.x() - self.page_bounds.left()) if sx < 0 else (self.page_bounds.right() - anchor.x())
            max_h = (anchor.y() - self.page_bounds.top()) if sy < 0 else (self.page_bounds.bottom() - anchor.y())
            if w > max_w:
                w = max(16.0, max_w)
                h = w / self._aspect
            if h > max_h:
                h = max(16.0, max_h)
                w = h * self._aspect
            x = anchor.x() - w if sx < 0 else anchor.x()
            y = anchor.y() - h if sy < 0 else anchor.y()
            self._rect = QRectF(x, y, w, h).normalized()
        self.update()
        self.rect_changed.emit(QRectF(self._rect))
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_mode is not None:
            self._drag_mode = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.confirmed.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class DrawPropertyBar(QFrame):
    """Çizim araçları ve canlı görsel yerleştirme için ince tema uyumlu özellik şeridi."""
    confirm_image = Signal()
    cancel_image = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("drawPropBar")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 140))
        self.setGraphicsEffect(shadow)

        self.stroke_color = "#3B82F6"
        self.fill_color = "#1E293B"

        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 6, 12, 6)
        outer.setSpacing(8)

        self.draw_widgets = []
        self.image_widgets = []

        self.color_btn = QPushButton(tr("prop_color"))
        self.color_btn.setObjectName("swatchBtn")
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.color_btn.clicked.connect(self._pick_stroke)
        outer.addWidget(self.color_btn)
        self.draw_widgets.append(self.color_btn)

        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 10)
        self.width_spin.setValue(2)
        self.width_spin.setSuffix(" pt")
        self.width_spin.setFixedWidth(74)
        outer.addWidget(self.width_spin)
        self.draw_widgets.append(self.width_spin)

        self.dashed_btn = QPushButton(tr("prop_solid"))
        self.dashed_btn.setObjectName("swatchBtn")
        self.dashed_btn.setCheckable(True)
        self.dashed_btn.setCursor(Qt.PointingHandCursor)
        self.dashed_btn.toggled.connect(self._sync_dash_text)
        outer.addWidget(self.dashed_btn)
        self.draw_widgets.append(self.dashed_btn)

        self.transparent_cb = QCheckBox(tr("prop_transparent"))
        self.transparent_cb.setChecked(True)
        self.transparent_cb.toggled.connect(self._sync_fill_enabled)
        outer.addWidget(self.transparent_cb)

        self.fill_btn = QPushButton(tr("prop_fill"))
        self.fill_btn.setObjectName("swatchBtn")
        self.fill_btn.setCursor(Qt.PointingHandCursor)
        self.fill_btn.clicked.connect(self._pick_fill)
        outer.addWidget(self.fill_btn)

        self.img_hint = label(tr("img_place_hint"), "hint")
        outer.addWidget(self.img_hint)
        self.image_widgets.append(self.img_hint)

        self.confirm_btn = button(tr("place_btn"), self.confirm_image.emit, "primary", icon_name="check")
        self.confirm_btn.setFixedHeight(28)
        outer.addWidget(self.confirm_btn)
        self.image_widgets.append(self.confirm_btn)

        self.cancel_btn = button(tr("cancel_btn"), self.cancel_image.emit, icon_name="close")
        self.cancel_btn.setFixedHeight(28)
        outer.addWidget(self.cancel_btn)
        self.image_widgets.append(self.cancel_btn)

        self._refresh_swatches()
        self._sync_fill_enabled(True)
        self.retranslate_ui()

    def _sync_dash_text(self, checked):
        self.dashed_btn.setText(tr("prop_dashed") if checked else tr("prop_solid"))

    def retranslate_ui(self):
        self.color_btn.setText(tr("prop_color"))
        self.color_btn.setToolTip(tr("prop_color_tip"))
        self.width_spin.setToolTip(tr("prop_width_tip"))
        self.width_spin.setAccessibleName(tr("prop_width_acc"))
        self._sync_dash_text(self.dashed_btn.isChecked())
        self.dashed_btn.setToolTip(tr("prop_dash_tip"))
        self.transparent_cb.setText(tr("prop_transparent"))
        self.transparent_cb.setToolTip(tr("prop_transparent_tip"))
        self.fill_btn.setText(tr("prop_fill"))
        self.fill_btn.setToolTip(tr("prop_fill_tip"))
        self.img_hint.setText(tr("img_place_hint"))
        self.confirm_btn.setText(tr("place_btn"))
        self.cancel_btn.setText(tr("cancel_btn"))

    def apply_theme(self, theme_name=None):
        refresh_widget_icons(self, theme_name)
        self._refresh_swatches()

    def _refresh_swatches(self):
        for btn, hex_color in ((self.color_btn, self.stroke_color), (self.fill_btn, self.fill_color)):
            pm = QPixmap(14, 14)
            pm.fill(QColor(hex_color))
            btn.setIcon(QIcon(pm))

    def _sync_fill_enabled(self, transparent):
        self.fill_btn.setEnabled(not transparent)

    def _pick_stroke(self):
        c = QColorDialog.getColor(QColor(self.stroke_color), self, tr("pick_stroke_color"))
        if c.isValid():
            self.stroke_color = c.name()
            self._refresh_swatches()

    def _pick_fill(self):
        c = QColorDialog.getColor(QColor(self.fill_color), self, tr("pick_fill_color"))
        if c.isValid():
            self.fill_color = c.name()
            self.transparent_cb.setChecked(False)
            self._refresh_swatches()

    def set_stroke_color(self, hex_color):
        self.stroke_color = hex_color
        self._refresh_swatches()

    def set_fill_color(self, hex_color):
        if hex_color is None:
            self.transparent_cb.setChecked(True)
        else:
            self.fill_color = hex_color
            self.transparent_cb.setChecked(False)
        self._refresh_swatches()

    def current_fill(self):
        return None if self.transparent_cb.isChecked() else self.fill_color

    def configure(self, mode):
        is_draw = mode in ("line", "rect", "arrow")
        is_img = mode == "image_place"
        for w in self.draw_widgets:
            w.setVisible(is_draw)
        self.transparent_cb.setVisible(mode == "rect")
        self.fill_btn.setVisible(mode == "rect")
        for w in self.image_widgets:
            w.setVisible(is_img)
        self.setVisible(is_draw or is_img)
        self.adjustSize()


class Canvas(QGraphicsView):
    clicked = Signal(QPointF)
    double_clicked = Signal(QPointF)
    hovered = Signal(QPointF)
    region_selected = Signal(QRectF)
    shape_drawn = Signal(QPointF, QPointF)
    resized = Signal()

    def __init__(self, scene):
        super().__init__(scene)
        self.setMouseTracking(True)
        self.interaction_mode = "select"
        self.drag_color = QColor("#22D3EE")
        self.draw_style_provider = None
        self._origin = None
        self._rubber = None

    @property
    def drag_mode(self):
        return self.interaction_mode == "region"

    @drag_mode.setter
    def drag_mode(self, value):
        self.interaction_mode = "region" if value else "select"

    def _clear_rubber(self):
        if self._rubber is not None:
            self.scene().removeItem(self._rubber)
            self._rubber = None

    def _draw_style(self):
        if self.draw_style_provider is not None:
            return self.draw_style_provider()
        return {"color": "#3B82F6", "width": 2, "dashed": False, "fill": None}

    def _update_preview(self, p1, p2):
        self._clear_rubber()
        mode = self.interaction_mode
        if mode == "region":
            pen = QPen(self.drag_color, 1.5, Qt.DashLine)
            pen.setCosmetic(True)
            fill = QColor(self.drag_color)
            fill.setAlpha(45)
            self._rubber = self.scene().addRect(QRectF(p1, p2).normalized(), pen, QBrush(fill))
            self._rubber.setZValue(50)
            return

        style = self._draw_style()
        color = QColor(style["color"])
        pen = QPen(color, style["width"], Qt.DashLine if style["dashed"] else Qt.SolidLine)
        pen.setCapStyle(Qt.RoundCap)
        if mode == "rect":
            fill = QBrush(QColor(style["fill"])) if style["fill"] else QBrush(Qt.NoBrush)
            self._rubber = self.scene().addRect(QRectF(p1, p2).normalized(), pen, fill)
        elif mode == "line":
            self._rubber = self.scene().addLine(p1.x(), p1.y(), p2.x(), p2.y(), pen)
        elif mode == "arrow":
            dx = p2.x() - p1.x()
            dy = p2.y() - p1.y()
            length = math.hypot(dx, dy)
            group = self.scene().addRect(QRectF(0, 0, 0, 0), QPen(Qt.NoPen))
            line = QGraphicsLineItem(p1.x(), p1.y(), p2.x(), p2.y(), group)
            line.setPen(pen)
            if length >= 6.0:
                ux, uy = dx / length, dy / length
                head_len = min(length * 0.45, max(10.0, style["width"] * 4.5))
                hw = head_len * 0.45
                bx, by = p2.x() - ux * head_len, p2.y() - uy * head_len
                poly = QPolygonF([
                    p2,
                    QPointF(bx - uy * hw, by + ux * hw),
                    QPointF(bx + uy * hw, by - ux * hw),
                ])
                head = QGraphicsPolygonItem(poly, group)
                head.setPen(QPen(color, 0.5))
                head.setBrush(QBrush(color))
            self._rubber = group
        if self._rubber is not None:
            self._rubber.setZValue(50)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if isinstance(item, ImagePlacementItem):
                super().mousePressEvent(event)
                return
            scene_pt = self.mapToScene(pos)
            if self.interaction_mode in ("region", "line", "rect", "arrow"):
                self._origin = scene_pt
                self._update_preview(scene_pt, scene_pt)
                event.accept()
                return
            self.clicked.emit(scene_pt)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if isinstance(item, ImagePlacementItem):
                super().mouseDoubleClickEvent(event)
                return
            if self.interaction_mode == "select":
                self.double_clicked.emit(self.mapToScene(pos))
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        scene_pt = self.mapToScene(pos)
        if self._origin is not None and self.interaction_mode in ("region", "line", "rect", "arrow"):
            target = scene_pt
            if event.modifiers() & Qt.ShiftModifier:
                target = _constrain_draw_point(self._origin, scene_pt, self.interaction_mode)
            self._update_preview(self._origin, target)
            event.accept()
            return
        if self.interaction_mode == "select":
            self.hovered.emit(scene_pt)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._origin is not None:
            end = self.mapToScene(event.position().toPoint())
            if event.modifiers() & Qt.ShiftModifier:
                end = _constrain_draw_point(self._origin, end, self.interaction_mode)
            start = self._origin
            self._origin = None
            self._clear_rubber()
            if self.interaction_mode == "region":
                rect = QRectF(start, end).normalized()
                if rect.width() >= 4 and rect.height() >= 4:
                    self.region_selected.emit(rect)
            elif self.interaction_mode in ("line", "rect", "arrow"):
                if math.hypot(end.x() - start.x(), end.y() - start.y()) >= 4:
                    self.shape_drawn.emit(start, end)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self.hovered.emit(QPointF(-1, -1))
        super().leaveEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class FloatingToolbar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("floatingPill")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.setGraphicsEffect(shadow)

        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(8, 5, 8, 5)
        self.row.setSpacing(2)

    def add_divider(self):
        line = QFrame()
        line.setObjectName("pillDivider")
        self.row.addWidget(line)


class Editor(QWidget):
    saved = Signal(str)

    def __init__(self, notify=None):
        super().__init__()
        self.setObjectName("surface")
        self.notify = notify
        self.model = None
        self.index = 0
        self.selected = self.anchor = self.placement = None
        self.selected_block = None
        self.selected_object = None
        self._size_manual_lock = False
        self._font_family_manual_lock = False
        self._rich_mode = False
        self.outline = None
        self.hover_outline = None
        self.image_placer = None
        self.zoom = 1.0
        self.tool = "select"
        self.spans = []
        self.page_images = []
        self.page_drawings = []
        self.current_pixmap = QPixmap()
        self.downloads_dir = default_downloads_dir()
        self.last_saved_dir = None
        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.editor_title_lbl = label(tr("editor_title"), "title")
        top.addWidget(self.editor_title_lbl)
        self.doc_badge = label("", "badge")
        self.doc_badge.hide()
        top.addWidget(self.doc_badge)
        top.addStretch()
        self.open_button = button(tr("open_pdf"), self.choose, icon_name="folder")
        self.close_button = button(tr("close_pdf"), self.close_document, icon_name="close")
        self.download_button = button(tr("download_btn"), self.quick_download, "primary", icon_name="download")
        self.save_button = button(tr("save_as"), self.save, icon_name="save")
        top.addWidget(self.open_button)
        top.addWidget(self.close_button)
        top.addWidget(self.download_button)
        top.addWidget(self.save_button)
        layout.addLayout(top)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        empty = QFrame()
        empty.setObjectName("dropCard")
        center = QVBoxLayout(empty)
        center.setAlignment(Qt.AlignCenter)
        center.setSpacing(14)
        self.empty_icon = label("")
        self.empty_icon.setAlignment(Qt.AlignCenter)
        self.empty_icon.setPixmap(svg_icon("edit", "#818CF8", 40).pixmap(40, 40))
        center.addWidget(self.empty_icon)
        self.empty_title_lbl = label(tr("editor_drop_title"), "heading")
        center.addWidget(self.empty_title_lbl)
        self.empty_hint_lbl = label(tr("editor_drop_hint"), "hint", True)
        center.addWidget(self.empty_hint_lbl, 0, Qt.AlignHCenter)
        self.empty_open_btn = button(tr("open_pdf"), self.choose, "primary", icon_name="folder")
        center.addWidget(self.empty_open_btn, 0, Qt.AlignHCenter)
        self.stack.addWidget(empty)

        split = QSplitter()
        self.stack.addWidget(split)
        split.setChildrenCollapsible(False)

        left_panel = QFrame()
        left_panel.setObjectName("panel")
        left_panel.setMinimumWidth(122)
        left_panel.setMaximumWidth(210)
        left_box = QVBoxLayout(left_panel)
        left_box.setContentsMargins(8, 10, 8, 8)
        left_box.setSpacing(8)
        self.pages_lbl = label(tr("pages"), "hint")
        left_box.addWidget(self.pages_lbl)

        self.thumbs = QListWidget()
        self.thumbs.setMinimumWidth(96)
        self.thumbs.setIconSize(QSize(78, 94))
        self.thumbs.setSpacing(4)
        self.thumbs.currentRowChanged.connect(self.change_page)
        self.thumbs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self.thumb_menu)
        self.thumb_timer = QTimer(self)
        self.thumb_timer.setSingleShot(True)
        self.thumb_timer.timeout.connect(self.next_thumb)
        self.thumbs.verticalScrollBar().valueChanged.connect(lambda: self.thumb_timer.start(15))
        left_box.addWidget(self.thumbs, 1)

        page_bar = QHBoxLayout()
        page_bar.setSpacing(4)
        self.rotate_btn = tool_button("rotate", tr("rotate_90"), lambda: self.page_action("rotate"))
        self.page_up_btn = tool_button("arrow_up", tr("page_up"), lambda: self.page_action("up"))
        self.page_down_btn = tool_button("arrow_down", tr("page_down"), lambda: self.page_action("down"))
        self.page_del_btn = tool_button("trash", tr("page_delete"), lambda: self.page_action("delete"))
        page_bar.addWidget(self.rotate_btn)
        page_bar.addWidget(self.page_up_btn)
        page_bar.addWidget(self.page_down_btn)
        page_bar.addWidget(self.page_del_btn)
        left_box.addLayout(page_bar)
        split.addWidget(left_panel)

        self.scene = QGraphicsScene(self)
        self.view = Canvas(self.scene)
        self.view.setObjectName("pdfCanvas")
        self.view.setMinimumWidth(220)
        self.view.setRenderHint(QPainter.SmoothPixmapTransform)
        self.view.draw_style_provider = self._current_draw_style
        self.view.clicked.connect(self.click_canvas)
        self.view.double_clicked.connect(self.double_click_canvas)
        self.view.hovered.connect(self.on_canvas_hover)
        self.view.region_selected.connect(self.apply_region)
        self.view.shape_drawn.connect(self.apply_shape)
        self.view.resized.connect(self.on_canvas_resized)
        split.addWidget(self.view)

        self.draw_bar = DrawPropertyBar(self.view.viewport())
        self.draw_bar.confirm_image.connect(self.confirm_image_placement)
        self.draw_bar.cancel_image.connect(self.cancel_image_placement)
        self.draw_bar.hide()

        self.floating = FloatingToolbar(self.view.viewport())
        self.tool_buttons = {}
        self._tool_specs = [
            ("select", "cursor", "tool_select"),
            ("edit_text", "text_edit", "tool_edit_text"),
            ("text", "text_add", "tool_text"),
            ("image", "image", "tool_image"),
            ("line", "line", "tool_line"),
            ("rect", "rect", "tool_rect"),
            ("arrow", "arrow_draw", "tool_arrow"),
            ("clean_region", "clean_region", "tool_clean_region"),
            ("whiteout", "eraser", "tool_whiteout"),
            ("highlight", "highlight", "tool_highlight"),
        ]
        for key, ico, tip_key in self._tool_specs:
            btn = tool_button(ico, tr(tip_key), lambda checked=False, k=key: self.activate_tool(k), checkable=True)
            btn.setFixedSize(29, 29)
            self.floating.row.addWidget(btn)
            self.tool_buttons[key] = btn

        self.floating.add_divider()
        self.delete_obj_btn = tool_button("trash", tr("delete_selected"), self.delete_selected)
        self.delete_obj_btn.setFixedSize(29, 29)
        self.delete_obj_btn.setEnabled(False)
        self.floating.row.addWidget(self.delete_obj_btn)

        self.floating.add_divider()
        self.undo = tool_button("undo", tr("undo"), lambda: self.history(False))
        self.redo = tool_button("redo", tr("redo"), lambda: self.history(True))
        self.undo.setFixedSize(29, 29)
        self.redo.setFixedSize(29, 29)
        self.floating.row.addWidget(self.undo)
        self.floating.row.addWidget(self.redo)
        self.floating.add_divider()
        self.zoom_out_btn = tool_button("zoom_out", tr("zoom_out"), lambda: self.magnify(1 / 1.25))
        self.zoom_out_btn.setFixedSize(28, 28)
        self.floating.row.addWidget(self.zoom_out_btn)
        self.zoom_button = QPushButton("%100")
        self.zoom_button.setObjectName("pillTool")
        self.zoom_button.setCursor(Qt.PointingHandCursor)
        self.zoom_button.setToolTip(tr("zoom_fit"))
        self.zoom_button.setFixedHeight(28)
        self.zoom_button.clicked.connect(lambda: self.magnify(0))
        self.floating.row.addWidget(self.zoom_button)
        self.zoom_in_btn = tool_button("zoom_in", tr("zoom_in"), lambda: self.magnify(1.25))
        self.zoom_in_btn.setFixedSize(28, 28)
        self.floating.row.addWidget(self.zoom_in_btn)
        self.floating.hide()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(220)
        scroll.setMaximumWidth(290)
        panel = QFrame()
        panel.setObjectName("panel")
        scroll.setWidget(panel)
        props = QVBoxLayout(panel)
        props.setContentsMargins(14, 14, 14, 14)
        props.setSpacing(9)
        self.text_props_lbl = label(tr("text_props"), "heading")
        props.addWidget(self.text_props_lbl)
        self.text = QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setAccessibleName(tr("text_content_acc"))
        self.text.setPlaceholderText(tr("text_placeholder"))
        self.text.setFixedHeight(92)
        props.addWidget(self.text)

        font_row = QHBoxLayout()
        font_row.setSpacing(6)
        self.font_family = QComboBox()
        self.font_family.addItems(list(FONT_FAMILIES))
        self.font_family.setAccessibleName(tr("font_family_acc"))
        self.font_family.currentIndexChanged.connect(self._on_font_family_edited)
        font_row.addWidget(self.font_family, 1)

        self.bold_btn = QPushButton("B")
        self.bold_btn.setObjectName("swatchBtn")
        self.bold_btn.setCheckable(True)
        self.bold_btn.setFixedSize(32, 30)
        self.bold_btn.setCursor(Qt.PointingHandCursor)
        self.bold_btn.setToolTip(tr("bold_tip"))
        self.bold_btn.setAccessibleName(tr("bold_tip"))
        self.bold_btn.setStyleSheet("font-weight: 700;")
        self.bold_btn.toggled.connect(self._on_rich_bold_toggled)
        font_row.addWidget(self.bold_btn)

        self.italic_btn = QPushButton("I")
        self.italic_btn.setObjectName("swatchBtn")
        self.italic_btn.setCheckable(True)
        self.italic_btn.setFixedSize(32, 30)
        self.italic_btn.setCursor(Qt.PointingHandCursor)
        self.italic_btn.setToolTip(tr("italic_tip"))
        self.italic_btn.setAccessibleName(tr("italic_tip"))
        self.italic_btn.setStyleSheet("font-style: italic;")
        self.italic_btn.toggled.connect(self._on_rich_italic_toggled)
        font_row.addWidget(self.italic_btn)
        props.addLayout(font_row)

        style = QHBoxLayout()
        style.setSpacing(8)
        self.size = QDoubleSpinBox()
        self.size.setRange(0.5, 999)
        self.size.setDecimals(1)
        self.size.setSuffix(" pt")
        self.size.setValue(12)
        self.size.setAccessibleName(tr("font_size_acc"))
        self.size.valueChanged.connect(self._on_size_edited)
        style.addWidget(self.size, 1)
        self.ink = button(tr("prop_color"), self.pick_color)
        style.addWidget(self.ink)
        props.addLayout(style)

        self.auto_fit_cb = QCheckBox(tr("auto_fit"))
        self.auto_fit_cb.setChecked(True)
        self.auto_fit_cb.setToolTip(tr("auto_fit_tip"))
        props.addWidget(self.auto_fit_cb)

        self.edit_block_button = button(tr("edit_full_block"), self.enter_block_edit_mode, icon_name="text_edit")
        self.edit_block_button.setToolTip(tr("edit_full_block_tip"))
        self.apply_button = button(tr("apply_text"), self.apply, "primary", icon_name="check")
        self.delete_button = button(tr("delete_text"), lambda: self.apply(delete=True), "danger", icon_name="trash")
        props.addWidget(self.edit_block_button)
        props.addWidget(self.apply_button)
        props.addWidget(self.delete_button)

        props.addSpacing(10)
        self.page_actions_lbl = label(tr("page_actions"), "heading")
        props.addWidget(self.page_actions_lbl)
        self.watermark_btn = button(tr("add_watermark"), self.watermark, icon_name="watermark")
        props.addWidget(self.watermark_btn)
        props.addStretch()
        split.addWidget(scroll)
        split.setStretchFactor(1, 1)
        split.setSizes([135, 650, 245])

        self.foot = QWidget()
        foot = QHBoxLayout(self.foot)
        foot.setContentsMargins(2, 0, 2, 0)
        self.status = label("", "hint", True)
        foot.addWidget(self.status, 1)
        self.open_folder_button = button(tr("open_folder_btn"), self.open_last_folder, icon_name="folder")
        self.open_folder_button.hide()
        foot.addWidget(self.open_folder_button)
        layout.addWidget(self.foot)

        self._setup_shortcuts()

        self.foot.hide()
        self.close_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self.set_tool("select")
        self.clear_selection()

    def retranslate_ui(self):
        self.editor_title_lbl.setText(tr("editor_title"))
        self.open_button.setText(tr("open_pdf"))
        self.close_button.setText(tr("close_pdf"))
        self.download_button.setText(tr("download_btn"))
        self.save_button.setText(tr("save_as"))
        self.open_folder_button.setText(tr("open_folder_btn"))
        self.empty_title_lbl.setText(tr("editor_drop_title"))
        self.empty_hint_lbl.setText(tr("editor_drop_hint"))
        self.empty_open_btn.setText(tr("open_pdf"))
        self.pages_lbl.setText(tr("pages"))
        self.rotate_btn.setToolTip(tr("rotate_90"))
        self.rotate_btn.setAccessibleName(tr("rotate_90"))
        self.page_up_btn.setToolTip(tr("page_up"))
        self.page_up_btn.setAccessibleName(tr("page_up"))
        self.page_down_btn.setToolTip(tr("page_down"))
        self.page_down_btn.setAccessibleName(tr("page_down"))
        self.page_del_btn.setToolTip(tr("page_delete"))
        self.page_del_btn.setAccessibleName(tr("page_delete"))
        for key, _ico, tip_key in self._tool_specs:
            btn = self.tool_buttons[key]
            btn.setToolTip(tr(tip_key))
            btn.setAccessibleName(tr(tip_key))
        self.delete_obj_btn.setToolTip(tr("delete_selected"))
        self.delete_obj_btn.setAccessibleName(tr("delete_selected"))
        self.undo.setToolTip(tr("undo"))
        self.undo.setAccessibleName(tr("undo"))
        self.redo.setToolTip(tr("redo"))
        self.redo.setAccessibleName(tr("redo"))
        self.zoom_out_btn.setToolTip(tr("zoom_out"))
        self.zoom_out_btn.setAccessibleName(tr("zoom_out"))
        self.zoom_button.setToolTip(tr("zoom_fit"))
        self.zoom_in_btn.setToolTip(tr("zoom_in"))
        self.zoom_in_btn.setAccessibleName(tr("zoom_in"))
        self.text_props_lbl.setText(tr("text_props"))
        self.text.setAccessibleName(tr("text_content_acc"))
        self.text.setPlaceholderText(tr("text_placeholder"))
        self.font_family.setAccessibleName(tr("font_family_acc"))
        self.bold_btn.setToolTip(tr("bold_tip"))
        self.bold_btn.setAccessibleName(tr("bold_tip"))
        self.italic_btn.setToolTip(tr("italic_tip"))
        self.italic_btn.setAccessibleName(tr("italic_tip"))
        self.size.setAccessibleName(tr("font_size_acc"))
        self.auto_fit_cb.setText(tr("auto_fit"))
        self.auto_fit_cb.setToolTip(tr("auto_fit_tip"))
        self.ink.setText(tr("prop_color"))
        self.edit_block_button.setText(tr("edit_full_block"))
        self.edit_block_button.setToolTip(tr("edit_full_block_tip"))
        self.apply_button.setText(tr("apply_text"))
        self.delete_button.setText(tr("delete_text"))
        self.page_actions_lbl.setText(tr("page_actions"))
        self.watermark_btn.setText(tr("add_watermark"))
        self.draw_bar.retranslate_ui()
        for n in range(self.thumbs.count()):
            self.thumbs.item(n).setToolTip(tr("page_n", n=n + 1))
        if self.model is not None:
            self.update_footer()

    def apply_theme(self, theme_name=None):
        refresh_widget_icons(self, theme_name)
        tokens = get_palette_tokens(theme_name)
        self.empty_icon.setPixmap(svg_icon("edit", tokens["accent"], 40).pixmap(40, 40))
        self.draw_bar.apply_theme(theme_name)

    def _setup_shortcuts(self):
        self.undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.undo_shortcut.activated.connect(self._shortcut_undo)
        self.redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"), self)
        self.redo_shortcut.activated.connect(self._shortcut_redo)
        self.redo_alt_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        self.redo_alt_shortcut.activated.connect(self._shortcut_redo)
        self.delete_shortcut = QShortcut(QKeySequence(Qt.Key_Delete), self)
        self.delete_shortcut.activated.connect(self._shortcut_delete)
        self.confirm_shortcut = QShortcut(QKeySequence(Qt.Key_Return), self)
        self.confirm_shortcut.activated.connect(self._shortcut_confirm)
        self.confirm_enter_shortcut = QShortcut(QKeySequence(Qt.Key_Enter), self)
        self.confirm_enter_shortcut.activated.connect(self._shortcut_confirm)
        self.escape_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.escape_shortcut.activated.connect(self._shortcut_escape)

    def _text_input_focused(self):
        fw = self.focusWidget()
        return isinstance(fw, (QTextEdit, QLineEdit, QDoubleSpinBox, QSpinBox))

    def _shortcut_undo(self):
        if self.model and not self._text_input_focused() and self.model.position > 0:
            self.history(False)

    def _shortcut_redo(self):
        if self.model and not self._text_input_focused() and self.model.position < len(self.model.versions) - 1:
            self.history(True)

    def _shortcut_delete(self):
        if self.model and not self._text_input_focused():
            self.delete_selected()

    def _shortcut_confirm(self):
        if self.image_placer is not None and not self._text_input_focused():
            self.confirm_image_placement()

    def _shortcut_escape(self):
        if self.image_placer is not None:
            self.cancel_image_placement()
        elif self.model:
            self.clear_selection()
            self.set_tool("select")

    def _current_draw_style(self):
        return {
            "color": self.draw_bar.stroke_color,
            "width": self.draw_bar.width_spin.value(),
            "dashed": self.draw_bar.dashed_btn.isChecked(),
            "fill": self.draw_bar.current_fill(),
        }

    def _toast(self, message, level="info"):
        if self.notify:
            self.notify(message, level)
        elif level in ("warning", "error"):
            QMessageBox.warning(self, tr("editor_title"), message)

    def alert(self, exc):
        self._toast(str(exc), "error")

    def position_floating(self):
        if not self.floating.isVisible():
            self.draw_bar.hide()
            return
        self.floating.adjustSize()
        vp = self.view.viewport()
        fw = self.floating.sizeHint().width()
        fh = self.floating.sizeHint().height()
        x = max(8, (vp.width() - fw) // 2)
        y = max(8, vp.height() - fh - 16)
        self.floating.setGeometry(x, y, fw, fh)
        self.floating.raise_()

        if self.draw_bar.isVisible():
            self.draw_bar.adjustSize()
            bw = self.draw_bar.sizeHint().width()
            bh = self.draw_bar.sizeHint().height()
            bx = max(8, (vp.width() - bw) // 2)
            by = max(8, y - bh - 8)
            self.draw_bar.setGeometry(bx, by, bw, bh)
            self.draw_bar.raise_()

    def on_canvas_resized(self):
        self.fit()
        self.position_floating()

    def set_tool(self, tool):
        self.tool = tool
        for key, btn in self.tool_buttons.items():
            btn.setChecked(key == tool)
        if tool in ("whiteout", "highlight", "clean_region"):
            self.view.interaction_mode = "region"
            if tool == "whiteout":
                self.view.drag_color = QColor("#F8FAFC")
            elif tool == "clean_region":
                self.view.drag_color = QColor("#3B82F6")
            else:
                self.view.drag_color = QColor("#FACC15")
        elif tool in ("line", "rect", "arrow"):
            self.view.interaction_mode = tool
        else:
            self.view.interaction_mode = "select"

        if tool in ("text", "signature", "whiteout", "highlight", "clean_region", "line", "rect", "arrow"):
            self.view.setCursor(Qt.CrossCursor)
        else:
            self.view.unsetCursor()

        if self.image_placer is not None:
            self.draw_bar.configure("image_place")
        elif self.model and tool in ("line", "rect", "arrow"):
            self.draw_bar.configure(tool)
        else:
            self.draw_bar.configure("none")
        self.position_floating()

    def activate_tool(self, tool):
        if not self.model:
            self.set_tool("select")
            return
        if self.pending() and not self.apply():
            self.set_tool(self.tool)
            return
        if self.image_placer is not None:
            self.cancel_image_placement()
        if tool == "image":
            self.choose_image()
            return
        if tool == "signature":
            self.choose_signature()
            return
        self.placement = ("text", None) if tool == "text" else None
        if tool in ("text", "whiteout", "highlight", "clean_region", "line", "rect", "arrow"):
            self.clear_selection()
        self.set_tool(tool)
        hint_key = f"hint_{tool}"
        text = tr(hint_key)
        if text != hint_key:
            self.status.setText(text)

    def thumb_menu(self, pos):
        if not self.model or self.thumbs.itemAt(pos) is None:
            return
        menu = QMenu(self)
        menu.addAction(tr("rotate_90"), lambda: self.page_action("rotate"))
        menu.addAction(tr("menu_up"), lambda: self.page_action("up"))
        menu.addAction(tr("menu_down"), lambda: self.page_action("down"))
        menu.addSeparator()
        menu.addAction(tr("page_delete"), lambda: self.page_action("delete"))
        menu.exec(self.thumbs.mapToGlobal(pos))

    def dragEnterEvent(self, event):
        if any(path.lower().endswith(".pdf") for path in dropped_paths(event)):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for path in dropped_paths(event):
            if path.lower().endswith(".pdf"):
                self.load(path)
                event.acceptProposedAction()
                break

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("dialog_choose_pdf") if tr("dialog_choose_pdf") != "dialog_choose_pdf" else tr("open_pdf"), "", "PDF (*.pdf)")
        if path:
            self.load(path)

    def can_leave(self):
        if self.model and (self.model.dirty or self.pending()):
            choice = QMessageBox.question(
                self,
                tr("unsaved_title"),
                tr("unsaved_prompt"),
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Save,
            )
            return choice == QMessageBox.Discard or (choice == QMessageBox.Save and self.save())
        return True

    def load(self, path):
        if not self.can_leave():
            return
        try:
            model = PdfModel(path)
        except Exception as exc:
            self.alert(exc)
            return
        if self.model:
            self.model.close()
        self.model = model
        self.stack.setCurrentIndex(1)
        self.foot.show()
        self.floating.show()
        self.open_folder_button.hide()
        self.close_button.setEnabled(True)
        self.download_button.setEnabled(True)
        self.save_button.setEnabled(True)
        self.doc_badge.show()
        self.zoom = 1.0
        self.set_tool("select")
        self.refresh(0)
        QTimer.singleShot(0, self.position_floating)

    def close_document(self):
        if not self.model:
            return True
        if not self.can_leave():
            return False
        self.thumb_timer.stop()
        self.model.close()
        self.model = None
        self.index = 0
        self.zoom = 1.0
        self.spans = []
        self.page_images = []
        self.page_drawings = []
        self.placement = None
        self.image_placer = None
        self.outline = None
        self.hover_outline = None
        self.set_tool("select")
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        self.thumbs.blockSignals(False)
        self.current_pixmap = QPixmap()
        self.scene.clear()
        self.scene.setSceneRect(QRectF())
        self.view.resetTransform()
        self.clear_selection()
        self.status.clear()
        self.doc_badge.clear()
        self.doc_badge.hide()
        self.undo.setEnabled(False)
        self.redo.setEnabled(False)
        self.draw_bar.hide()
        self.floating.hide()
        self.foot.hide()
        self.open_folder_button.hide()
        self.last_saved_dir = None
        self.close_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self.stack.setCurrentIndex(0)
        return True

    def refresh(self, index):
        self.index = max(0, min(index, len(self.model.doc) - 1))
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        for n in range(len(self.model.doc)):
            item = QListWidgetItem(str(n + 1), self.thumbs)
            item.setSizeHint(QSize(84, 96))
            item.setToolTip(tr("page_n", n=n + 1))
        self.thumbs.setCurrentRow(self.index)
        self.thumbs.blockSignals(False)
        self.render()
        self.thumb_timer.start(0)

    def next_thumb(self):
        if not self.model or not self.isVisible():
            return
        first = max(0, self.thumbs.indexAt(self.thumbs.viewport().rect().topLeft()).row())
        first = max(
            first,
            self.thumbs.verticalScrollBar().value()
            if self.thumbs.verticalScrollMode() == self.thumbs.ScrollMode.ScrollPerItem else 0,
        )
        for i in range(first, min(self.thumbs.count(), first + self.thumbs.height() // 85 + 3)):
            item = self.thumbs.item(i)
            if item.icon().isNull():
                page = self.model.doc[i]
                item.setIcon(QIcon(raster(page, min(110 / page.rect.width, 140 / page.rect.height))))
                self.thumb_timer.start(5)
                break

    def showEvent(self, event):
        super().showEvent(event)
        self.thumb_timer.start(0)
        QTimer.singleShot(0, self.position_floating)

    def change_page(self, index):
        if self.model and index >= 0 and index != self.index:
            if self.pending() and not self.apply():
                self.thumbs.blockSignals(True)
                self.thumbs.setCurrentRow(self.index)
                self.thumbs.blockSignals(False)
                return
            self.index = index
            self.render()

    def render(self):
        page = self.model.doc[self.index]
        self.outline = None
        self.hover_outline = None
        self.image_placer = None
        self.current_pixmap = QPixmap()
        self.scene.clear()
        self.clear_selection()
        self.placement = ("text", None) if self.tool == "text" else None
        self.spans = self.model.text_spans(self.index)
        self.page_images = self.model.images(self.index)
        self.page_drawings = self.model.drawings(self.index)

        # Belge sayfası her temada gerçek beyaz kağıt renginde kalır
        paper = self.scene.addRect(QRectF(0, 0, page.rect.width, page.rect.height), QPen(Qt.NoPen), QBrush(Qt.white))
        paper.setZValue(-1)
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 165))
        paper.setGraphicsEffect(shadow)

        scale = min(3 * max(1.0, self.zoom), 4200 / max(page.rect.width, page.rect.height))
        pixmap = raster(page, scale)
        self.current_pixmap = pixmap
        layer = self.scene.addPixmap(pixmap)
        layer.setTransformationMode(Qt.SmoothTransformation)
        layer.setScale(page.rect.width / pixmap.width())
        self.scene.setSceneRect(-24, -24, page.rect.width + 48, page.rect.height + 64)
        self.fit()
        self.thumbs.item(self.index).setIcon(QIcon(raster(page, min(110 / page.rect.width, 140 / page.rect.height))))
        self.update_footer()
        self.set_tool(self.tool)
        self.scene.update()
        self.view.viewport().update()

    def fit(self):
        if self.model and self.scene.width() > 0:
            page = self.model.doc[self.index]
            self.view.resetTransform()
            rect = self.view.viewport().rect()
            scale = min((rect.width() - 48) / max(1.0, page.rect.width),
                        (rect.height() - 88) / max(1.0, page.rect.height))
            factor = max(0.05, scale) * self.zoom
            self.view.scale(factor, factor)
            self.zoom_button.setText(f"%{round(self.zoom * 100)}")

    def magnify(self, factor):
        if not self.model:
            return
        if self.pending() and not self.apply():
            return
        self.zoom = max(0.5, min(5.0, self.zoom * factor)) if factor else 1.0
        self.render()

    def update_footer(self):
        dirty = tr("dirty_suffix") if self.model.dirty else ""
        self.doc_badge.setText(f"{self.model.path.name}  ·  {self.index + 1}/{len(self.model.doc)}{dirty}")
        self.status.setText(tr("footer_status", name=self.model.path.name, current=self.index + 1, total=len(self.model.doc), dirty=dirty))
        self.undo.setEnabled(self.model.position > 0)
        self.redo.setEnabled(self.model.position < len(self.model.versions) - 1)

    def _clear_hover(self):
        if self.hover_outline is not None:
            self.scene.removeItem(self.hover_outline)
            self.hover_outline = None

    def _on_size_edited(self, value):
        self._size_manual_lock = True
        if self._rich_mode and self.text.textCursor().hasSelection():
            fmt = QTextCharFormat()
            fmt.setFontPointSize(float(value))
            self.text.textCursor().mergeCharFormat(fmt)

    def _set_size_programmatic(self, value):
        self.size.blockSignals(True)
        self.size.setValue(float(value))
        self.size.blockSignals(False)
        self._size_manual_lock = False

    def _on_font_family_edited(self, _index):
        self._font_family_manual_lock = True
        if self._rich_mode and self.text.textCursor().hasSelection():
            fmt = QTextCharFormat()
            fmt.setFontFamilies([self.font_family.currentText()])
            self.text.textCursor().mergeCharFormat(fmt)

    def _set_font_family_programmatic(self, family_name):
        self.font_family.blockSignals(True)
        if family_name and self.font_family.findText(family_name) < 0:
            self.font_family.addItem(family_name)
        if family_name:
            self.font_family.setCurrentText(family_name)
        self.font_family.blockSignals(False)
        self._font_family_manual_lock = False

    def _on_rich_bold_toggled(self, checked):
        if self._rich_mode and self.text.textCursor().hasSelection():
            fmt = QTextCharFormat()
            fmt.setFontWeight(QFont.Bold if checked else QFont.Normal)
            self.text.textCursor().mergeCharFormat(fmt)

    def _on_rich_italic_toggled(self, checked):
        if self._rich_mode and self.text.textCursor().hasSelection():
            fmt = QTextCharFormat()
            fmt.setFontItalic(bool(checked))
            self.text.textCursor().mergeCharFormat(fmt)

    def clear_selection(self):
        self._clear_hover()
        if self.outline is not None:
            self.scene.removeItem(self.outline)
            self.outline = None
        self.selected = self.anchor = self.selected_block = None
        self.selected_object = None
        self._rich_mode = False
        self._font_family_manual_lock = False
        self.text.setAcceptRichText(False)
        self.text.clear()
        self._set_font_family_programmatic("Segoe UI")
        self.bold_btn.blockSignals(True)
        self.italic_btn.blockSignals(True)
        self.bold_btn.setChecked(False)
        self.italic_btn.setChecked(False)
        self.bold_btn.blockSignals(False)
        self.italic_btn.blockSignals(False)
        self._set_size_programmatic(12)
        self.set_color("#202127")
        self.enable_form(False)
        self.original = self.form_values()

    def enable_form(self, enabled):
        for widget in (self.text, self.font_family, self.bold_btn, self.italic_btn, self.size, self.ink, self.auto_fit_cb, self.apply_button):
            widget.setEnabled(enabled)
        self.edit_block_button.setEnabled(self.selected is not None and not self._rich_mode)
        self.delete_button.setEnabled(self.selected is not None or self.selected_block is not None)
        self.delete_obj_btn.setEnabled(
            self.selected is not None or self.selected_block is not None or self.selected_object is not None
        )

    def form_values(self):
        return (
            self.text.toHtml() if self._rich_mode else self.text.toPlainText(),
            self.size.value(),
            self.color,
            self.font_family.currentText(),
            self.bold_btn.isChecked(),
            self.italic_btn.isChecked(),
        )

    def pending(self):
        return self.text.isEnabled() and self.original != self.form_values()

    def set_color(self, color):
        self.color = color
        swatch = QPixmap(16, 16)
        swatch.fill(QColor(color))
        self.ink.setIcon(QIcon(swatch))

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.color), self, tr("pick_text_color"))
        if color.isValid():
            self.set_color(color.name())
            if self._rich_mode and self.text.textCursor().hasSelection():
                fmt = QTextCharFormat()
                fmt.setForeground(QColor(color.name()))
                self.text.textCursor().mergeCharFormat(fmt)

    def _hit_object(self, pdf_point):
        img_hits = [img for img in self.page_images if pdf_point in fitz.Rect(img["bbox"])]
        if img_hits:
            return min(img_hits, key=lambda o: fitz.Rect(o["bbox"]).get_area())
        draw_hits = []
        for item in self.page_drawings:
            r = fitz.Rect(item["bbox"]).normalize()
            tol = max(4.0, item.get("width", 1.0) * 0.75)
            expanded = fitz.Rect(r.x0 - tol, r.y0 - tol, r.x1 + tol, r.y1 + tol)
            if pdf_point in expanded:
                draw_hits.append(item)
        if draw_hits:
            return min(draw_hits, key=lambda o: fitz.Rect(o["bbox"]).get_area())
        return None

    def _scene_box(self, pdf_bbox, pad=0.0):
        page = self.model.doc[self.index]
        box = (fitz.Rect(pdf_bbox) * page.rotation_matrix).normalize()
        return QRectF(box.x0 - pad, box.y0 - pad, max(4.0, box.width + pad * 2), max(4.0, box.height + pad * 2))

    def on_canvas_hover(self, scene_point):
        if not self.model or self.tool != "select" or self.image_placer is not None:
            self._clear_hover()
            return
        pos = fitz.Point(scene_point.x(), scene_point.y())
        page = self.model.doc[self.index]
        if pos not in page.rect:
            self._clear_hover()
            return
        pdf_pt = pos * page.derotation_matrix
        if any(pdf_pt in fitz.Rect(s["bbox"]) for s in self.spans):
            self._clear_hover()
            return
        hit = self._hit_object(pdf_pt)
        self._clear_hover()
        if hit is not None:
            pen = QPen(QColor("#3B82F6"), 1.5, Qt.DashLine)
            pen.setCosmetic(True)
            self.hover_outline = self.scene.addRect(
                self._scene_box(hit["bbox"], pad=2.0),
                pen,
                QBrush(QColor(59, 130, 246, 20)),
            )
            self.hover_outline.setZValue(30)

    def apply_region(self, scene_rect):
        if not self.model:
            return
        page = self.model.doc[self.index]
        page_rect = page.rect
        derot = page.derotation_matrix
        del page
        bounded = scene_rect.intersected(QRectF(0, 0, page_rect.width, page_rect.height))
        if bounded.width() < 2 or bounded.height() < 2:
            return
        pdf_rect = (fitz.Rect(bounded.left(), bounded.top(), bounded.right(), bounded.bottom())
                    * derot).normalize()
        try:
            if self.tool == "whiteout":
                self.model.whiteout(self.index, pdf_rect)
            elif self.tool == "highlight":
                self.model.highlight(self.index, pdf_rect)
            elif self.tool == "clean_region":
                self.model.clean_region(self.index, pdf_rect)
                self._toast(tr("toast_region_cleaned"), "success")
            self.render()
        except Exception as exc:
            self.alert(exc)

    def apply_shape(self, p1_scene, p2_scene):
        if not self.model:
            return
        page = self.model.doc[self.index]
        page_rect = QRectF(0, 0, page.rect.width, page.rect.height)
        derot = page.derotation_matrix
        del page
        x1 = max(page_rect.left(), min(page_rect.right(), p1_scene.x()))
        y1 = max(page_rect.top(), min(page_rect.bottom(), p1_scene.y()))
        x2 = max(page_rect.left(), min(page_rect.right(), p2_scene.x()))
        y2 = max(page_rect.top(), min(page_rect.bottom(), p2_scene.y()))
        pdf_p1 = fitz.Point(x1, y1) * derot
        pdf_p2 = fitz.Point(x2, y2) * derot
        style = self._current_draw_style()
        try:
            if self.tool == "line":
                self.model.draw_line(
                    self.index,
                    pdf_p1,
                    pdf_p2,
                    color=style["color"],
                    width=style["width"],
                    dashed=style["dashed"],
                )
                self._toast(tr("toast_line_added"), "success")
            elif self.tool == "arrow":
                self.model.draw_arrow(
                    self.index,
                    pdf_p1,
                    pdf_p2,
                    color=style["color"],
                    width=style["width"],
                    dashed=style["dashed"],
                )
                self._toast(tr("toast_arrow_added"), "success")
            elif self.tool == "rect":
                pdf_rect = fitz.Rect(pdf_p1, pdf_p2).normalize()
                self.model.draw_rect(
                    self.index,
                    pdf_rect,
                    color=style["color"],
                    width=style["width"],
                    dashed=style["dashed"],
                    fill_color=style["fill"],
                )
                self._toast(tr("toast_rect_added"), "success")
            self.render()
        except Exception as exc:
            self.alert(exc)

    def click_canvas(self, scene_point):
        if not self.model or self.image_placer is not None:
            return
        pos = fitz.Point(scene_point.x(), scene_point.y())
        page = self.model.doc[self.index]
        if pos not in page.rect:
            return
        if self.pending() and not self.apply():
            return
        page = self.model.doc[self.index]
        point = pos * page.derotation_matrix
        action, self.placement = self.placement, None
        self.clear_selection()
        if action and action[0] == "signature":
            try:
                self.model.signature(self.index, point, action[1])
                self.set_tool("select")
                self.render()
            except Exception as exc:
                self.alert(exc)
            return
        if action or self.tool == "text":
            self.anchor = point
            bounds = (page.rect * page.derotation_matrix).normalize()
            recommended = self.model.recommended_font_size(self.index)
            self._set_size_programmatic(recommended)
            right_margin = max(16.0, min(40.0, bounds.width * 0.04))
            rect_x1 = max(point.x + 60.0, bounds.x1 - right_margin)
            rect = fitz.Rect(point.x, point.y - recommended * 0.9, rect_x1, point.y + recommended * 0.5)
            self.set_tool("select")
            self.status.setText(tr("hint_new_text"))
            box = (rect * page.rotation_matrix).normalize()
            pen = QPen(QColor("#6366F1"), 1.5)
            pen.setCosmetic(True)
            self.outline = self.scene.addRect(
                QRectF(box.x0, box.y0, box.width, box.height),
                pen,
                QBrush(QColor(99, 102, 241, 32)),
            )
            self.enable_form(True)
            self.original = self.form_values()
            if action:
                self.text.setFocus()
            return

        hits = [item for item in self.spans if point in fitz.Rect(item["bbox"])]
        if hits:
            item = min(hits, key=lambda s: fitz.Rect(s["bbox"]).get_area())
            self.selected = item
            self.selected_block = None
            self._rich_mode = False
            self.text.setAcceptRichText(False)
            rect = fitz.Rect(item["bbox"])
            span_info = self.model.span_at(self.index, point, item) or {}
            self.text.setPlainText(item["text"].replace("\xa0", " "))
            ui_family = span_info.get("exact_family") or span_info.get("family", "Segoe UI")
            self._set_font_family_programmatic(ui_family)
            self.bold_btn.blockSignals(True)
            self.italic_btn.blockSignals(True)
            self.bold_btn.setChecked(bool(span_info.get("bold", False)))
            self.italic_btn.setChecked(bool(span_info.get("italic", False)))
            self.bold_btn.blockSignals(False)
            self.italic_btn.blockSignals(False)
            self._set_size_programmatic(span_info.get("size", item["size"]))
            self.set_color(span_info.get("color_hex", f"#{item['color'] & 0xffffff:06x}"))
            box = (rect * page.rotation_matrix).normalize()
            pen = QPen(QColor("#6366F1"), 1.5)
            pen.setCosmetic(True)
            self.outline = self.scene.addRect(
                QRectF(box.x0, box.y0, box.width, box.height),
                pen,
                QBrush(QColor(99, 102, 241, 32)),
            )
            self.enable_form(True)
            self.original = self.form_values()
            return

        if self.tool == "select":
            obj = self._hit_object(point)
            if obj is not None:
                self.selected_object = obj
                pen = QPen(QColor("#3B82F6"), 1.8, Qt.DashLine)
                pen.setCosmetic(True)
                self.outline = self.scene.addRect(
                    self._scene_box(obj["bbox"], pad=2.0),
                    pen,
                    QBrush(QColor(59, 130, 246, 32)),
                )
                self.outline.setZValue(35)
                self.delete_obj_btn.setEnabled(True)
                kind_label = tr("obj_photo") if obj["kind"] == "image" else tr("obj_drawing")
                self.status.setText(tr("obj_selected_status", kind=kind_label))
                return
        self.update_footer()

    def double_click_canvas(self, scene_point):
        if not self.model or self.image_placer is not None or self.tool not in ("select", "edit_text"):
            return
        pos = fitz.Point(scene_point.x(), scene_point.y())
        page = self.model.doc[self.index]
        if pos not in page.rect:
            return
        if self.pending() and not self.apply():
            return
        page = self.model.doc[self.index]
        point = pos * page.derotation_matrix
        del page
        hits = [item for item in self.spans if point in fitz.Rect(item["bbox"])]
        block = None
        if hits:
            item = min(hits, key=lambda s: fitz.Rect(s["bbox"]).get_area())
            block = self.model.block_for_span(self.index, item)
        if block is None:
            blk_hits = [b for b in self.model.text_blocks(self.index) if point in fitz.Rect(b["bbox"])]
            if blk_hits:
                block = min(blk_hits, key=lambda b: fitz.Rect(b["bbox"]).get_area())
        if block is not None:
            self.select_block_for_editing(block)

    def enter_block_edit_mode(self):
        if not self.model or self.selected is None:
            return
        block = self.model.block_for_span(self.index, self.selected)
        if block is not None:
            self.select_block_for_editing(block)

    def select_block_for_editing(self, block):
        self.clear_selection()
        self.selected_block = block
        self._rich_mode = True
        self.text.setAcceptRichText(True)

        paragraphs = []
        first_styled = None
        for line in block.get("lines", []):
            span_htmls = []
            for sp in line.get("spans", []):
                sp_text = sp.get("text", "").replace("\xa0", " ")
                if not sp_text:
                    continue
                style = detect_font_style(sp.get("font", ""), int(sp.get("flags", 0)))
                fam = style.get("exact_family") or style.get("family", "Segoe UI")
                color_hex = f"#{int(sp.get('color', 0)) & 0xffffff:06x}"
                pt_size = float(sp.get("size", 12.0))
                weight = 700 if style["bold"] else 400
                fstyle = "italic" if style["italic"] else "normal"
                if first_styled is None and sp_text.strip():
                    first_styled = (fam, style["bold"], style["italic"], pt_size, color_hex)
                span_htmls.append(
                    f"<span style=\"color:{color_hex}; font-size:{pt_size:.2f}pt; "
                    f"font-weight:{weight}; font-style:{fstyle}; font-family:'{html_lib.escape(fam)}';\">"
                    f"{html_lib.escape(sp_text)}</span>"
                )
            if span_htmls:
                paragraphs.append(f"<p style=\"margin:0;\">{''.join(span_htmls)}</p>")

        self.text.setHtml("".join(paragraphs))

        if first_styled is not None:
            fam, is_bold, is_italic, pt_size, color_hex = first_styled
            self._set_font_family_programmatic(fam)
            self.bold_btn.blockSignals(True)
            self.italic_btn.blockSignals(True)
            self.bold_btn.setChecked(is_bold)
            self.italic_btn.setChecked(is_italic)
            self.bold_btn.blockSignals(False)
            self.italic_btn.blockSignals(False)
            self._set_size_programmatic(pt_size)
            self.set_color(color_hex)

        page = self.model.doc[self.index]
        box = (fitz.Rect(block["bbox"]) * page.rotation_matrix).normalize()
        pen = QPen(QColor("#3B82F6"), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        self.outline = self.scene.addRect(
            QRectF(box.x0, box.y0, box.width, box.height),
            pen,
            QBrush(QColor(59, 130, 246, 28)),
        )
        self.enable_form(True)
        self.status.setText(tr("block_edit_status"))
        self.original = self.form_values()

    def _extract_rich_lines(self):
        doc = self.text.document()
        rich_lines = []
        blk = doc.begin()
        while blk.isValid():
            frags = []
            it = blk.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid() and frag.text():
                    fmt = frag.charFormat()
                    fg = fmt.foreground()
                    c = fg.color() if fg.style() != Qt.NoBrush else QColor("#000000")
                    color_hex = f"#{c.red():02x}{c.green():02x}{c.blue():02x}"
                    pt = fmt.fontPointSize()
                    if pt <= 0:
                        pt = fmt.font().pointSizeF()
                    if pt <= 0:
                        pt = self.size.value()
                    is_bold = fmt.fontWeight() >= QFont.DemiBold or fmt.font().bold()
                    is_italic = fmt.fontItalic() or fmt.font().italic()
                    families = fmt.fontFamilies() if hasattr(fmt, "fontFamilies") else []
                    fam = next((f for f in families if f), "") or fmt.font().family() or "Segoe UI"
                    frags.append({
                        "text": frag.text().replace("\xa0", " "),
                        "size": float(pt),
                        "color": color_hex,
                        "bold": bool(is_bold),
                        "italic": bool(is_italic),
                        "family": fam,
                    })
                it += 1
            rich_lines.append(frags)
            blk = blk.next()
        return rich_lines

    def delete_selected(self):
        if not self.model:
            return
        if self.selected is not None or self.selected_block is not None:
            self.apply(delete=True)
            return
        if self.selected_object is None:
            return
        obj = self.selected_object
        try:
            if obj["kind"] == "image":
                self.model.delete_image(self.index, obj["xref"], obj["bbox"])
                self._toast(tr("toast_image_removed"), "success")
            else:
                self.model.delete_drawing(self.index, obj["bbox"], obj.get("width", 1.0))
                self._toast(tr("toast_drawing_removed"), "success")
            self.render()
        except Exception as exc:
            self.alert(exc)

    def apply(self, checked=False, delete=False):
        if self.selected_block is not None:
            try:
                rich_lines = [] if delete else self._extract_rich_lines()
                self.model.change_rich_block(self.index, self.selected_block, rich_lines)
                self.render()
                return True
            except Exception as exc:
                self.alert(exc)
                return False
        if self.selected is None and self.anchor is None:
            return True
        try:
            use_auto_fit = self.auto_fit_cb.isChecked() and not self._size_manual_lock
            chosen_family = (
                self.font_family.currentText()
                if (self.selected is None or self._font_family_manual_lock)
                else None
            )
            self.model.change_text(
                self.index,
                self.selected,
                "" if delete else self.text.toPlainText(),
                self.size.value(),
                self.color,
                self.anchor,
                font_family=chosen_family,
                bold=self.bold_btn.isChecked(),
                italic=self.italic_btn.isChecked(),
                auto_fit=use_auto_fit,
            )
            self.render()
            return True
        except Exception as exc:
            self.alert(exc)
            return False

    def place(self, kind, path=None):
        if not self.model:
            return
        if self.pending() and not self.apply():
            return
        self.clear_selection()
        self.placement = (kind, path)
        self.set_tool("signature" if kind == "signature" else "text")
        self.status.setText(tr("hint_place_point"))

    def start_image_placement(self, path):
        if not self.model:
            return
        if self.pending() and not self.apply():
            return
        self.clear_selection()
        if self.image_placer is not None:
            self.scene.removeItem(self.image_placer)
            self.image_placer = None
        pm = QPixmap(str(path))
        if pm.isNull():
            self._toast(tr("toast_image_open_err"), "error")
            self.set_tool("select")
            return
        page = self.model.doc[self.index]
        page_bounds = QRectF(0, 0, page.rect.width, page.rect.height)
        del page
        max_w = min(page_bounds.width() * 0.45, max(96.0, float(pm.width())))
        aspect = pm.width() / max(1.0, pm.height())
        w = max(48.0, max_w)
        h = w / max(0.05, aspect)
        if h > page_bounds.height() * 0.45:
            h = page_bounds.height() * 0.45
            w = h * aspect
        x = max(8.0, (page_bounds.width() - w) * 0.5)
        y = max(8.0, (page_bounds.height() - h) * 0.5)
        initial = QRectF(x, y, w, h)
        placer = ImagePlacementItem(path, initial, page_bounds)
        placer.confirmed.connect(self.confirm_image_placement)
        self.scene.addItem(placer)
        self.image_placer = placer
        self.set_tool("image")
        self.status.setText(tr("hint_image_place"))

    def confirm_image_placement(self):
        if not self.model or self.image_placer is None:
            return False
        placer = self.image_placer
        scene_rect = placer.scene_rect()
        image_path = placer.image_path
        page = self.model.doc[self.index]
        derot = page.derotation_matrix
        del page
        pdf_rect = (
            fitz.Rect(scene_rect.left(), scene_rect.top(), scene_rect.right(), scene_rect.bottom())
            * derot
        ).normalize()
        try:
            self.model.insert_image(self.index, pdf_rect, image_path)
            self.image_placer = None
            self.set_tool("select")
            self.render()
            self._toast(tr("toast_image_added"), "success")
            return True
        except Exception as exc:
            self.alert(exc)
            return False

    def cancel_image_placement(self):
        if self.image_placer is not None:
            self.scene.removeItem(self.image_placer)
            self.image_placer = None
        self.set_tool("select")
        self.update_footer()

    def choose_image(self):
        if not self.model:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("dialog_choose_image"),
            "",
            tr("filter_images"),
        )
        if path:
            self.start_image_placement(path)
        else:
            self.set_tool("select")

    def choose_signature(self):
        if not self.model:
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("dialog_choose_sig"), "", "Görsel (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path:
            self.place("signature", path)
        else:
            self.set_tool("select")

    def watermark(self):
        if not self.model:
            return
        if self.pending() and not self.apply():
            return
        text, ok = QInputDialog.getText(self, tr("dialog_watermark_title"), tr("dialog_watermark_prompt"))
        if ok and text.strip():
            try:
                self.model.watermark(self.index, text.strip())
                self.render()
            except Exception as exc:
                self.alert(exc)

    def page_action(self, action):
        if not self.model:
            return
        if self.pending() and not self.apply():
            return
        doc = self.model.doc
        i = self.index
        try:
            if action == "delete" and len(doc) == 1:
                raise ValueError(tr("err_min_page"))
            if (action == "up" and i == 0) or (action == "down" and i == len(doc) - 1):
                return
            with self.model.edit("Sayfa düzenleme"):
                if action == "rotate":
                    page = doc[i]
                    page.set_rotation((page.rotation + 90) % 360)
                elif action == "delete":
                    doc.delete_page(i)
                elif action == "up":
                    doc.move_page(i, i - 1)
                    i -= 1
                elif action == "down":
                    doc.move_page(i, i + 2 if i + 2 < len(doc) else -1)
                    i += 1
            self.refresh(i)
        except Exception as exc:
            self.alert(exc)

    def history(self, redo):
        if not self.model:
            return
        try:
            self.model.restore(self.model.position + (1 if redo else -1))
            self.refresh(self.index)
        except Exception as exc:
            self.alert(exc)

    def open_last_folder(self):
        if self.last_saved_dir and Path(self.last_saved_dir).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_saved_dir)))

    def quick_download(self):
        if not self.model:
            return False
        if self.pending() and not self.apply():
            return False
        stem = self.model.path.stem
        for suffix in ("_duzenlenmis", "_edited"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        filename = f"{stem}{tr('download_pdf_suffix')}"
        dest = unique_numbered_path(self.downloads_dir, filename)
        try:
            self.model.save(dest)
            self.last_saved_dir = dest.parent
            self.update_footer()
            self.open_folder_button.show()
            msg = tr("saved_to_downloads", name=dest.name)
            self.status.setText(msg)
            self.saved.emit(str(self.model.path))
            self._toast(msg, "success")
            return dest
        except Exception as exc:
            self.alert(exc)
            return False

    def save(self):
        if not self.model:
            return False
        if self.pending() and not self.apply():
            return False
        name = self.model.path.with_name(self.model.path.stem + tr("edited_suffix"))
        path, _ = QFileDialog.getSaveFileName(self, tr("dialog_save_pdf"), str(name), "PDF (*.pdf)")
        if not path:
            return False
        try:
            self.model.save(path)
            self.last_saved_dir = Path(path).parent
            self.update_footer()
            self.open_folder_button.show()
            self.saved.emit(str(self.model.path))
            self._toast(tr("toast_pdf_saved", name=Path(path).name), "success")
            return True
        except Exception as exc:
            self.alert(exc)
            return False
