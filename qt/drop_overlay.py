# -*- coding: utf-8 -*-
"""通用「文件拖入」遮罩组件（现代风格；可复用）。

用途
----
任何页面/窗口需要「把文件拖进窗口 → 出现整页拖放提示 → 松手回调」时直接复用本模块：
拖入时在宿主控件上盖一层半透明遮罩（虚线圆角框 + 上传箭头 + 标题/副标题），
拖离或松手后自动隐藏；不拦截鼠标事件、不改变宿主原有布局，也不做文件类型/业务校验。

快速接入
--------
    from drop_overlay import DropOverlayHost

    # 1) 创建宿主：page 可以是任意 QWidget（整页/整窗口/单块面板）
    self.drop_host = DropOverlayHost(
        self.page,
        on_files=self._on_drop_files,          # 回调：本地文件路径列表（按拖入顺序）
        title="松开鼠标，放入模型文件",
        subtitle="支持拖入文件 · 只读处理，不改原文件",
    )
    self.drop_overlay = self.drop_host.overlay  # 需要手动控制时用

    # 2) 回调里自行校验/提示（本模块不做类型判断）
    def _on_drop_files(self, paths):
        for p in paths:
            if p:
                self._set_file_path(p)
                return

接口
----
DropOverlay(parent=None, title=DEFAULT_TITLE, subtitle=DEFAULT_SUB)
    遮罩控件本身（QWidget 子类；WA_TransparentForMouseEvents；默认隐藏）。
    - set_texts(title, subtitle)   改文案（立即重绘）
    - show_overlay() / hide_overlay()
    - 属性 title / subtitle

DropOverlayHost(target, on_files=None, *, title=DEFAULT_TITLE, subtitle=DEFAULT_SUB,
                disable_child_drops=True, parent=None)
    把 target 变成「整块拖放接收区」并自动挂遮罩（事件过滤器装在 target 上）。
    - 自动处理 DragEnter / DragMove / DragLeave / Drop / Resize；
      Drop 时把本地文件路径列表交给 on_files(paths)；文本/图片等非本地 URL 忽略。
    - overlay 属性 → DropOverlay 实例（set_texts / 手动 show/hide）。
    - show_overlay() / hide_overlay() 手动控制遮罩。
    - target.acceptDrops() 会被置 True；disable_child_drops=True 时先关闭 target 及所有子控件
      自身的 acceptDrops（避免 QLineEdit 等把拖放抢走，保证「拖到窗口任意位置」都生效）。
    - 安全：target 关闭/销毁期间 Qt 仍可能派发事件；内部已吞掉 C++ 对象已删的 RuntimeError。

约定
----
- 遮罩只负责「提示 + 事件转发」；文件过滤、错误提示、状态样式由宿主回调/宿主 QSS 负责。
- 图标目前固定为「上传箭头」；换图标改 DropOverlay.paintEvent 或在此扩展 icon 参数。
- 文案默认中文（DEFAULT_TITLE / DEFAULT_SUB）；调用方可按场景传入。
"""

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

DEFAULT_TITLE = "松开鼠标，放入文件"
DEFAULT_SUB = "支持拖入文件 · 只读处理，不改原文件"

__all__ = ["DropOverlay", "DropOverlayHost", "DEFAULT_TITLE", "DEFAULT_SUB"]


class DropOverlay(QWidget):
    """拖入文件时的整页遮罩：深色半透明 + 上传图标 + 标题/副标题（现代风格）。"""

    def __init__(self, parent=None, title=DEFAULT_TITLE, subtitle=DEFAULT_SUB):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.title = str(title or DEFAULT_TITLE)
        self.subtitle = str(subtitle or DEFAULT_SUB)
        self.hide()

    # ---- 接口 ----
    def set_texts(self, title=None, subtitle=None):
        """改标题/副标题（只传一个也可以）；立即重绘。"""
        if title is not None:
            self.title = str(title)
        if subtitle is not None:
            self.subtitle = str(subtitle)
        self.update()

    def show_overlay(self):
        """显示遮罩（自动贴合父控件）；宿主一般由 DropOverlayHost 自动调用。"""
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

    def hide_overlay(self):
        """隐藏遮罩。"""
        self.hide()

    # ---- 绘制 ----
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.rect()
        painter.fillRect(r, QColor(15, 23, 42, 172))
        cx = r.center().x()
        cy = r.center().y() - 40
        # 虚线圆角框 + 向上箭头 + 托盘
        box = QRectF(cx - 62, cy - 82, 124, 104)
        pen = QPen(QColor(255, 255, 255, 230), 2.4, Qt.PenStyle.DashLine)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(QColor(255, 255, 255, 28))
        painter.drawRoundedRect(box, 18, 18)
        pen = QPen(QColor(255, 255, 255, 245), 5.0, Qt.PenStyle.SolidLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        ax = float(cx)
        ay = float(cy - 28)
        painter.drawLine(QPointF(ax, ay + 28), QPointF(ax, ay - 22))
        painter.drawLine(QPointF(ax, ay - 22), QPointF(ax - 16, ay - 6))
        painter.drawLine(QPointF(ax, ay - 22), QPointF(ax + 16, ay - 6))
        painter.drawLine(QPointF(ax - 27, ay + 33), QPointF(ax + 27, ay + 33))
        # 标题
        font = QFont("Microsoft YaHei UI")
        font.setPointSize(17)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QRectF(r.x(), cy + 44, r.width(), 42),
                         int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), self.title)
        # 副标题
        font2 = QFont("Microsoft YaHei UI")
        font2.setPointSize(10)
        painter.setFont(font2)
        painter.setPen(QColor(226, 232, 240))
        painter.drawText(QRectF(r.x(), cy + 90, r.width(), 24),
                         int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), self.subtitle)
        painter.end()


class DropOverlayHost(QObject):
    """整块拖放接收 + 遮罩联动：把任意 target QWidget 变成「拖入即显示遮罩、松手即回调」的拖放区。"""

    def __init__(self, target, on_files=None, *, title=DEFAULT_TITLE, subtitle=DEFAULT_SUB,
                 disable_child_drops=True, parent=None):
        super().__init__(parent if parent is not None else target)
        self.target = target
        self.on_files = on_files
        self.overlay = DropOverlay(target, title=title, subtitle=subtitle)
        self.overlay.setGeometry(target.rect())
        self.overlay.hide()
        if disable_child_drops:
            for w in [target] + target.findChildren(QWidget):
                try:
                    w.setAcceptDrops(False)
                except Exception:  # noqa: BLE001
                    pass
        target.setAcceptDrops(True)
        target.installEventFilter(self)

    # ---- 接口 ----
    def show_overlay(self):
        self.overlay.show_overlay()

    def hide_overlay(self):
        self.overlay.hide_overlay()

    # ---- 事件 ----
    def eventFilter(self, obj, event):
        # 宿主关闭/销毁时 Qt 仍可能派发事件；C++ 对象已删时静默忽略，避免 teardown 报错。
        try:
            return self._handle_event(obj, event)
        except RuntimeError:
            return False

    def _handle_event(self, obj, event):
        if obj is not self.target:
            return False
        et = event.type()
        if et == QEvent.Type.Resize:
            self.overlay.setGeometry(self.target.rect())
        elif et in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
                self.show_overlay()
                return True
        elif et == QEvent.Type.DragLeave:
            self.hide_overlay()
            return True
        elif et == QEvent.Type.Drop:
            self.hide_overlay()
            if event.mimeData().hasUrls():
                paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
                event.acceptProposedAction()
                if paths and self.on_files is not None:
                    self.on_files(paths)
                return True
            return True
        return False
