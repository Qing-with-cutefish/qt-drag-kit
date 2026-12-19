# -*- coding: utf-8 -*-
"""通用「流动感」进度条（可复用；零第三方依赖）。

为什么
----
原生 QProgressBar 木纹/方块感重；本组件保持 QProgressBar 接口（value/setValue/minimum/maximum），
但自绘成加粗圆角条 + 蓝色渐变 + 循环向前流动的高亮光带（"一股一股往前涌"）。

提供
----
FlowProgressBar(QProgressBar)
    - 默认高 14px（可 setFixedHeight 覆盖）；隐藏数字文本；
    - 轨道浅灰圆角；填充蓝色渐变（青蓝→蓝→靛蓝）；
    - 两条高亮光带按相位循环从左向右流动（QTimer 28ms，显示时自动启动、隐藏时停）；
    - 保留 QProgressBar 全部数值接口：setRange/minimum/maximum/setValue/value 等。
    - setActive(bool)：暂停/恢复流动动画（如完成后想静止可调）；setFlowSpeed(px/帧 概念由 phase step 控制) 可选。
用法
----
    from flow_progress import FlowProgressBar
    bar = FlowProgressBar(parent)
    bar.setFixedHeight(14)
    bar.setRange(0, 100)
    bar.setValue(25)

约定
----
- 只画视觉；进度值/阶段推进由调用方控制。
- 颜色/高度可在 paintEvent 常量或通过 setFixedHeight 调整；后续可扩展主题参数。
"""

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QProgressBar

__all__ = ["FlowProgressBar"]

DEFAULT_HEIGHT = 14
FLOW_INTERVAL_MS = 28
FLOW_STEP = 0.032          # 每帧相位步进（约 1.1s 走完一轮）
BAND_WIDTH_RATIO = 3.2     # 光带宽度 = 高度 * 比例
BAND_COUNT = 2             # 同屏光带数（错开半个周期 → 一股接一股）


class FlowProgressBar(QProgressBar):
    """加粗圆角 + 蓝色渐变 + 循环流动光带的进度条（QProgressBar 接口兼容）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextVisible(False)
        self.setFixedHeight(DEFAULT_HEIGHT)
        self.setMinimumHeight(DEFAULT_HEIGHT)
        self.setMaximumHeight(DEFAULT_HEIGHT)
        self._phase = 0.0
        self._active = True
        self._timer = QTimer(self)
        self._timer.setInterval(FLOW_INTERVAL_MS)
        self._timer.timeout.connect(self._tick)
        self._sync_timer()

    # ---- 接口 ----
    def setActive(self, active):
        """暂停/恢复流动动画（默认显示时自动运行）。"""
        self._active = bool(active)
        self._sync_timer()
        self.update()

    def isActive(self):
        return bool(self._active)

    # ---- 动画 ----
    def _sync_timer(self):
        """仅当「启用 + 可见」时跑流动动画；其余情况停表（省 CPU）。"""
        if self._active and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _tick(self):
        self._phase = (self._phase + FLOW_STEP) % 1.0
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def setValue(self, value):
        super().setValue(value)
        self._sync_timer()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect())
        h = r.height()
        rad = h / 2.0

        # 轨道（浅灰圆角）
        track = QPainterPath()
        track.addRoundedRect(r, rad, rad)
        painter.fillPath(track, QColor("#E2E8F0"))

        # 进度比例
        mn, mx = self.minimum(), self.maximum()
        val = self.value()
        if mx <= mn:
            frac = 0.0
        else:
            frac = max(0.0, min(1.0, float(val - mn) / float(mx - mn)))
        if frac > 0.0:
            fw = max(h, float(r.width()) * frac)
            fw = min(fw, float(r.width()))
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0.0, 0.0, fw, h), rad, rad)
            painter.save()
            painter.setClipPath(clip)
            # 填充：青蓝 → 蓝 → 靛蓝 渐变
            grad = QLinearGradient(0.0, 0.0, fw, h)
            grad.setColorAt(0.0, QColor("#38BDF8"))
            grad.setColorAt(0.45, QColor("#3B82F6"))
            grad.setColorAt(1.0, QColor("#6366F1"))
            painter.fillRect(QRectF(0.0, 0.0, fw, h), grad)
            # 流动光带：循环从左向右"涌"
            band_w = max(34.0, h * BAND_WIDTH_RATIO)
            span = fw + band_w
            for i in range(BAND_COUNT):
                off = (i / float(BAND_COUNT))
                x = ((self._phase + off) % 1.0) * span - band_w
                g2 = QLinearGradient(x, 0.0, x + band_w, 0.0)
                g2.setColorAt(0.0, QColor(255, 255, 255, 0))
                g2.setColorAt(0.45, QColor(255, 255, 255, 105))
                g2.setColorAt(0.55, QColor(255, 255, 255, 140))
                g2.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.fillRect(QRectF(x, 0.0, band_w, h), g2)
            # 顶部高光（玻璃感）
            painter.fillRect(QRectF(0.0, 0.0, fw, max(1.5, h * 0.34)), QColor(255, 255, 255, 46))
            painter.restore()

        # 轨道描边（柔和边界）
        painter.setPen(QPen(QColor(203, 213, 225), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        painter.end()
