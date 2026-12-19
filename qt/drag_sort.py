# -*- coding: utf-8 -*-
"""通用拖动排序覆盖层（不依赖具体业务）。

宿主提供 QTreeWidget 和主条目行；本模块只负责：
  进入/退出拖动态、⋮⋮ handle 命中、按住拖动、原行隐藏为空槽、
  鼠标越过相邻行 rect 边界逐项换位、浮动行顶边对齐行槽并夹紧视口、
  自动滚动、列表外松手回退、Esc 忽略、浮动/占位 overlay 生命周期。

宿主保留：行构建/样式、互斥块计算、按钮禁用/恢复、落位提交（on_reorder(target_index)）。
属性：mode / active / key / item / target_index / gap / floating（兼容宿主 _drag_* 别名）。
"""
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem

try:
    from shiboken6 import isValid as _qt_is_valid
except Exception:  # noqa: BLE001
    def _qt_is_valid(_obj):
        return True

import row_tune as _ROW_TUNE

ROW_H = _ROW_TUNE.DEFAULT_ROW_H
FONT_PT = _ROW_TUNE.DEFAULT_FONT_PT
HANDLE_WIDTH = 34
ROW_SPACING_RATIO = 0.25


def pitch_for(row_height, spacing_ratio=ROW_SPACING_RATIO):
    """拖动态槽高 = 行高 + round(行高*1/4)（48 → 60）。"""
    h = int(row_height)
    return h + max(1, int(round(h * float(spacing_ratio))))

# 占位行配色：浅蓝灰底 + 虚线边；左边框隐藏
PLACEHOLDER_BG = "#D9E7F8"
PLACEHOLDER_BORDER = "#6E88A8"
GAP_STYLE = (
    "QFrame#drag_gap { background: " + PLACEHOLDER_BG + "; "
    "border: 1px dashed " + PLACEHOLDER_BORDER + "; border-radius: 4px; }"
)
FLOAT_STYLE = (
    "QFrame#drag_floating { background: rgba(255,255,255,248); "
    "border: 1px solid #94A3B8; border-radius: 6px; }"
)
AUTO_SCROLL_MS = 30
AUTO_SCROLL_PX = 8


class DragSort(QObject):
    drag_mode_changed = Signal(bool)

    def __init__(self, tree, row_height=ROW_H, font_pt=FONT_PT, handle_width=HANDLE_WIDTH,
                 key_of=None, floating_text=None, on_reorder=None, parent=None,
                 spacing_ratio=ROW_SPACING_RATIO):
        super().__init__(parent if parent is not None else tree)
        self.tree = tree
        self.row_height = int(row_height)
        self.font_pt = int(font_pt)
        self.handle_width = int(handle_width)
        self.spacing_ratio = float(spacing_ratio)
        self.key_of = key_of
        self.floating_text = floating_text
        self.on_reorder = on_reorder
        self.mode = False
        self.active = False
        self.key = None
        self.item = None
        self.target_index = 0
        self.gap = None
        self.floating = None
        self._viewport = tree.viewport() if tree is not None else None
        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(AUTO_SCROLL_MS)
        self._auto_timer.timeout.connect(self._tick)
        self._last_global = QPoint()
        self._grab_dx = 0
        self._grab_dy = 0
        self._placeholder = None
        self._orig_items = []
        self._float_labels = []
        if tree is not None:
            try:
                tree.installEventFilter(self)
            except Exception:
                pass
        if self._viewport is not None:
            try:
                self._viewport.installEventFilter(self)
            except Exception:
                pass

    @property
    def pitch(self):
        return pitch_for(self.row_height, self.spacing_ratio)

    def _inner_rect(self, item):
        """去掉拖动态行距后的可视行矩形（48 高居中于 60 槽）。"""
        try:
            r = self.tree.visualItemRect(item)
        except Exception:
            return QRect()
        pad = max(0, (r.height() - self.row_height) // 2)
        return QRect(r.x(), r.top() + pad, r.width(), min(self.row_height, r.height()))

    # ---------------- helpers ----------------
    def _key_for_item(self, item):
        if item is None:
            return None
        if callable(self.key_of):
            try:
                return self.key_of(item)
            except Exception:
                return None
        return str(item.text(0) or "")

    def _find_item_by_key(self, key):
        if self.tree is None:
            return None
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it is None:
                continue
            if self._key_for_item(it) == key:
                return it
        return None

    def _visible_items(self):
        if self.tree is None:
            return []
        return [
            self.tree.topLevelItem(i)
            for i in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(i) is not None and not self.tree.topLevelItem(i).isHidden()
        ]

    def _ensure_overlays(self):
        vp = self._viewport
        if vp is None:
            return
        if self.gap is None:
            gap = QFrame(vp)
            gap.setObjectName("drag_gap")
            gap.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            gap.setStyleSheet(GAP_STYLE)
            gap.hide()
            self.gap = gap
        if self.floating is None:
            fl = QFrame(vp)
            fl.setObjectName("drag_floating")
            fl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            fl.setStyleSheet(FLOAT_STYLE)
            lay = QHBoxLayout(fl)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            self._float_labels = []
            for c in range(max(1, int(self.tree.columnCount()))):
                lb = QLabel("", fl)
                lb.setObjectName(f"drag_float_col_{c}")
                lb.setStyleSheet("color: #1F2937; background: transparent; padding: 0 4px;")
                lb.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                lay.addWidget(lb)
                self._float_labels.append(lb)
            eff = QGraphicsDropShadowEffect(fl)
            eff.setBlurRadius(18)
            eff.setOffset(0, 4)
            eff.setColor(QColor(15, 23, 42, 90))
            fl.setGraphicsEffect(eff)
            ff = QFont("Microsoft YaHei UI")
            ff.setPointSize(self.font_pt)
            fl.setFont(ff)
            fl.hide()
            self.floating = fl

    def hide_overlays(self):
        for w in (self.gap, self.floating):
            if w is not None:
                w.hide()

    # ---------------- placeholder item / floating row ----------------
    def _create_placeholder(self, index):
        if self.tree is None:
            return
        cols = max(1, int(self.tree.columnCount()))
        ph = QTreeWidgetItem([""] * cols)
        ph.setFirstColumnSpanned(True)
        ph.setFlags(Qt.ItemFlag.ItemIsEnabled)
        ph.setData(0, Qt.ItemDataRole.UserRole + 4, True)
        ph.setData(0, Qt.ItemDataRole.UserRole + 5, int(self.row_height))
        ph.setSizeHint(0, QSize(0, int(self.pitch)))
        idx = max(0, min(int(index), self.tree.topLevelItemCount()))
        self.tree.insertTopLevelItem(idx, ph)
        self._placeholder = ph
        try:
            self.tree.doItemsLayout()
            if self._viewport is not None:
                self._viewport.update()
        except Exception:
            pass

    def _remove_placeholder(self):
        ph = getattr(self, "_placeholder", None)
        if ph is not None and self.tree is not None:
            try:
                idx = self.tree.indexOfTopLevelItem(ph)
                if idx >= 0:
                    self.tree.takeTopLevelItem(idx)
            except Exception:
                pass
        self._placeholder = None

    def _restore_orig_order(self):
        if self.tree is None:
            return
        self._remove_placeholder()
        while self.tree.topLevelItemCount() > 0:
            self.tree.takeTopLevelItem(0)
        for it in self._orig_items:
            try:
                self.tree.addTopLevelItem(it)
                it.setHidden(False)
                it.setData(0, Qt.ItemDataRole.UserRole + 4, False)
            except Exception:
                pass
        self._orig_items = []
        try:
            self.tree.doItemsLayout()
            self._viewport.update()
        except Exception:
            pass

    def _placeholder_index(self):
        ph = getattr(self, "_placeholder", None)
        if ph is None:
            return 0
        try:
            return self._visible_items().index(ph)
        except Exception:
            return 0

    def _set_floating_item(self, item):
        cols = max(1, int(self.tree.columnCount()))
        while len(self._float_labels) < cols:
            lb = QLabel("", self.floating)
            lb.setObjectName(f"drag_float_col_{len(self._float_labels)}")
            lb.setStyleSheet("color: #1F2937; background: transparent; padding: 0 6px;")
            self.floating.layout().addWidget(lb)
            self._float_labels.append(lb)
        ff = QFont("Microsoft YaHei UI")
        ff.setPointSize(int(self.font_pt))
        for c, lb in enumerate(self._float_labels):
            try:
                lb.setText(item.text(c) if c < cols else "")
                lb.setFont(ff)
                lb.setFixedHeight(max(24, int(self.row_height) - 2))
                lb.setFixedWidth(max(20, int(self.tree.columnWidth(c))))
            except Exception:
                lb.setText("")
        try:
            self.floating.setFixedHeight(max(24, int(self.row_height)))
            # 内缩 24px：浮动行比整行窄一点（中心对正鼠标），让背后的白色占位行露出边来
            self.floating.setFixedWidth(max(120, int(self._viewport.width()) - 24))
        except Exception:
            pass

    # ---------------- mode ----------------
    def toggle(self):
        if self.mode:
            self.exit()
        else:
            self.enter()

    def enter(self):
        if self.mode:
            return
        self.mode = True
        self.active = False
        self.drag_mode_changed.emit(True)

    def exit(self):
        if not self.mode:
            return
        self.cancel()
        self.mode = False
        self.hide_overlays()
        self.drag_mode_changed.emit(False)

    # ---------------- drag ----------------
    def start(self, key, global_pos=None):
        if not self.mode:
            return False
        item = self._find_item_by_key(key)
        if item is None:
            return False
        self.active = True
        self.key = key
        self.item = item
        self._ensure_overlays()
        vp = self._viewport
        if vp is None:
            return False
        before = self._visible_items()
        old_visible = next(
            (i for i, it in enumerate(before) if self._key_for_item(it) == key),
            len(before),
        )
        self._orig_items = [
            self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(i) is not None
        ]
        # #23：原行一直在树里；不隐藏、不新增占位 item，只打白遮标记（Role+4/5）。
        item.setHidden(False)
        item.setData(0, Qt.ItemDataRole.UserRole + 4, True)
        item.setData(0, Qt.ItemDataRole.UserRole + 5, int(self.row_height))
        self._placeholder = None
        self.target_index = old_visible
        inner = self._inner_rect(item)
        self._set_floating_item(item)
        self.floating.setFixedHeight(max(24, self.row_height))
        self.floating.show()
        self.floating.raise_()
        try:
            vp.grabMouse()
        except Exception:
            pass
        self._update_gap_to_placeholder()
        if global_pos is not None:
            pos = vp.mapFromGlobal(global_pos)
        else:
            pos = QPoint(inner.center().x(), inner.top() + self.row_height // 2)
        self._place_floating(pos, vp)
        self.floating.raise_()
        if global_pos is not None:
            self.move_global(global_pos)
        self._auto_timer.start()
        return True

    def _place_floating(self, pos, vp):
        """浮动行：中心对正鼠标（x/y 都居中），夹在视口内；宽=视口宽-24（露出背后白占位边）。"""
        if self.floating is None or vp is None:
            return
        w = max(120, int(vp.width()) - 24)
        h = max(24, int(self.row_height))
        x = max(0, min(int(vp.width()) - w, int(pos.x()) - w // 2))
        y = max(0, min(int(vp.height()) - h, int(pos.y()) - h // 2))
        self.floating.setFixedWidth(w)
        self.floating.setFixedHeight(h)
        self.floating.setGeometry(x, y, w, h)

    def _update_gap_to_placeholder(self):
        vp = self._viewport
        item = self.item
        if vp is None or self.gap is None or item is None:
            return
        r = self._inner_rect(item)
        self.gap.setGeometry(0, max(0, r.top()), vp.width(), self.row_height)
        self.gap.setFixedHeight(self.row_height)
        self.gap.show()
        self.gap.raise_()
        # 19:1x 实机发现：白占位 gap 会盖住浮动行 → 浮动行必须在最上层（z-order）
        if self.floating is not None and self.floating.isVisible():
            self.floating.raise_()

    def _swap_dragged(self, down=True):
        item = self.item
        if item is None or self.tree is None:
            return
        idx = self.tree.indexOfTopLevelItem(item)
        if idx < 0:
            return
        vis = self._visible_items()
        try:
            p = vis.index(item)
        except Exception:
            return
        if down and p >= len(vis) - 1:
            return
        if (not down) and p <= 0:
            return
        self.tree.takeTopLevelItem(idx)
        self.tree.insertTopLevelItem(idx + (1 if down else -1), item)
        try:
            self.tree.doItemsLayout()
            self._viewport.update()
        except Exception:
            pass

    def move_global(self, global_pos):
        if not self.active or self._viewport is None or self.gap is None or self.floating is None:
            return
        self._last_global = global_pos
        vp = self._viewport
        pos = vp.mapFromGlobal(global_pos)
        item = self.item
        if item is None:
            return
        # 被拖行（白遮）与相邻行真实换位：向下越过下一行可视上边框、向上越过上一行可视下边框
        for _ in range(64):
            vis = self._visible_items()
            try:
                p = vis.index(item)
            except Exception:
                break
            moved = False
            if p + 1 < len(vis):
                nr = self._inner_rect(vis[p + 1])
                if pos.y() > nr.top():
                    self._swap_dragged(down=True)
                    moved = True
            if not moved and p > 0:
                pr = self._inner_rect(vis[p - 1])
                if pos.y() < pr.bottom():
                    self._swap_dragged(down=False)
                    moved = True
            if not moved:
                break
        vis = self._visible_items()
        try:
            self.target_index = vis.index(item)
        except Exception:
            self.target_index = 0
        self._update_gap_to_placeholder()
        self._place_floating(pos, vp)
        self.floating.raise_()
        sb = self.tree.verticalScrollBar()
        if pos.y() < 24 and sb.value() > sb.minimum():
            sb.setValue(max(sb.minimum(), sb.value() - AUTO_SCROLL_PX))
        elif pos.y() > vp.height() - 24 and sb.value() < sb.maximum():
            sb.setValue(min(sb.maximum(), sb.value() + AUTO_SCROLL_PX))

    def _tick(self):
        if self.active:
            self.move_global(self._last_global)

    def finish(self, global_pos):
        if not self.active or self._viewport is None:
            return
        vp = self._viewport
        pos = vp.mapFromGlobal(global_pos)
        if not vp.rect().contains(pos):
            self.cancel()
            return
        self.move_global(global_pos)
        target = self.target_index
        self._end_active(show_item=False)
        if callable(self.on_reorder):
            self.on_reorder(target)

    def _clear_mask(self, item=None):
        for it in ([item] if item is not None else []) + list(getattr(self, "_orig_items", [])):
            if it is None:
                continue
            try:
                it.setData(0, Qt.ItemDataRole.UserRole + 4, False)
            except Exception:
                pass

    def _end_active(self, show_item=False):
        self.active = False
        self._auto_timer.stop()
        try:
            if self._viewport is not None:
                self._viewport.releaseMouse()
        except Exception:
            pass
        self.hide_overlays()
        self._clear_mask(self.item)
        self._remove_placeholder()

    def cancel(self):
        if self.active:
            self._end_active(show_item=False)
        self._restore_orig_order()

    # ---------------- events ----------------
    def eventFilter(self, obj, event):
        try:
            if not _qt_is_valid(self) or self.tree is None or not _qt_is_valid(self.tree) or not _qt_is_valid(obj):
                return False
            et = event.type()
            if obj is self._viewport and self.mode:
                if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                    pos = event.position().toPoint()
                    item = self.tree.itemAt(pos)
                    if item is not None:
                        rect = self.tree.visualItemRect(item)
                        if rect.contains(pos) and pos.x() <= self.handle_width:
                            key = self._key_for_item(item)
                            if key is not None:
                                self.start(key, obj.mapToGlobal(pos))
                                return True
                elif et == QEvent.Type.MouseMove and self.active:
                    self.move_global(obj.mapToGlobal(event.position().toPoint()))
                    return True
                elif et == QEvent.Type.MouseButtonRelease and self.active:
                    self.finish(obj.mapToGlobal(event.position().toPoint()))
                    return True
            if et == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and self.active:
                return True  # 拖动中 Esc 忽略
        except Exception:
            pass
        return False
