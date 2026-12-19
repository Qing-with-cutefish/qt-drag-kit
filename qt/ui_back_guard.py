# -*- coding: utf-8 -*-
"""顶栏返回按钮二次确认（与常见二次确认交互一致）。

用法：
    guard = ArmedBack(btn_back_lib, page, on_confirm=self._on_back_lib)
    guard.disarm()   # 切页/进入拖动态/需要复位时调用

行为：
    · 第一下：按钮变黄（armed=true）+ 文案「再点一次」，不发回调；
    · 第二下：恢复普通态并调用 on_confirm；
    · 点按钮以外的页面/应用任意位置：自动复位（全局 MouseButtonPress 过滤器）；
    · 不改变按钮几何/字号（armed 只换颜色/文案，避免顶栏压标题）；
    · 调用方可选择不接入本组件；返回/关闭类直接动作也不接入。
"""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication

from ui_common import repolish

ARMED_TEXT = "再点一次"


class ArmedBack(QObject):
    def __init__(self, button, page, on_confirm=None, normal_text=None, armed_text=ARMED_TEXT, parent=None):
        super().__init__(parent if parent is not None else page)
        self.button = button
        self.page = page
        self.on_confirm = on_confirm
        self.normal_text = str(normal_text if normal_text is not None else (button.text() if button is not None else ""))
        self.armed_text = str(armed_text or ARMED_TEXT)
        self._armed = False
        self._app_filter = False
        if button is not None:
            button.clicked.connect(self._on_clicked)
        try:
            if page is not None:
                page.destroyed.connect(lambda *_: self.disarm())
        except Exception:
            pass

    def is_armed(self):
        return bool(self._armed)

    def _install_app_filter(self):
        app = QApplication.instance()
        if app is not None and not self._app_filter:
            app.installEventFilter(self)
            self._app_filter = True

    def _remove_app_filter(self):
        app = QApplication.instance()
        if app is not None and self._app_filter:
            try:
                app.removeEventFilter(self)
            except Exception:
                pass
            self._app_filter = False

    def arm(self):
        if self._armed or self.button is None:
            return
        self._armed = True
        self.button.setText(self.armed_text)
        self.button.setProperty("armed", True)
        repolish(self.button)
        self._install_app_filter()

    def disarm(self):
        was = self._armed
        self._armed = False
        self._remove_app_filter()
        if self.button is not None:
            try:
                self.button.setText(self.normal_text)
                self.button.setProperty("armed", False)
                repolish(self.button)
            except Exception:
                pass
        return was

    def _on_clicked(self):
        if self._armed:
            self.disarm()
            if callable(self.on_confirm):
                self.on_confirm()
            return
        self.arm()

    def eventFilter(self, obj, event):
        try:
            if self._armed and event.type() == QEvent.Type.MouseButtonPress:
                w = obj
                target = None
                try:
                    target = event.position().toPoint() if hasattr(event, "position") else None
                except Exception:
                    target = None
                # 点击按钮自身/其子控件不 disarm（第二次点击交给 clicked）
                if self.button is not None and (w is self.button or (hasattr(self.button, "isAncestorOf") and self.button.isAncestorOf(w))):
                    return False
                self.disarm()
        except Exception:
            pass
        return False
