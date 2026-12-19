# -*- coding: utf-8 -*-
"""通用弹窗外壳（Frameless · 现代风格；可复用，零第三方依赖）。

为什么
----
系统标题栏弹窗（QMessageBox / 原生 QDialog）视觉偏旧；本模块统一成：
**无边框圆角白色卡片 + 自绘标题栏（标题 + ×）+ 柔和阴影 + 居中 + 标题栏可拖动**。
所有 App 弹窗（确认/提示/进度等）都用这一套；不引入第三方 UI 库。

提供
----
SHELL_QSS
    外壳样式（弹窗自己 setStyleSheet 使用，无需全局装配）。
FramelessDialog(parent=None, title="", closable=True, min_width=360)
    无边框弹窗基类（QDialog 子类）。
    - body_layout: QVBoxLayout，往里放自己的内容
    - add_widget(w): 追加内容控件
    - set_title(text) / set_closable(bool)
    - 标题栏可拖动；Esc=关闭/取消；居中于父窗口；圆形阴影。
ConfirmDialog(parent, title, text, confirm_text="确定", cancel_text="取消", danger=False)
    确认弹窗（危险操作如删除：danger=True → 确认按钮红色、默认按钮=取消）。
    - ask() -> bool（True=点了确认；Esc/关闭/取消=False）
    - confirm_btn / cancel_btn 属性（危险确认按钮 objectName="btnDanger"）
MessageDialog(parent, title, text, buttons=[("确定", "primary")])
    消息/提示弹窗（可多按钮，如「再试一次」「取消」）。
    - ask() -> 被点按钮的文本；关闭/Esc → None
    - 按钮样式：primary（蓝）/ secondary（白）/ danger（红）

快速接入
--------
    from ui_dialog import ConfirmDialog, MessageDialog

    dlg = ConfirmDialog(self.page, "删除条目？", "确定删除…\\n删除后不可恢复。",
                        confirm_text="删除", danger=True)
    if dlg.ask():
        do_delete()

    MessageDialog(self.page, "操作结果", "已完成：/path/to/output",
                  buttons=[("确定", "primary")]).ask()

    # 自定义内容：继承 / 直接用 body_layout
    d = FramelessDialog(self.page, "标题")
    d.body_layout.addWidget(my_widget)
    d.exec()

约定
----
- 文案/业务由调用方决定；本模块不做校验。
- 需要键盘焦点/默认按钮：ConfirmDialog 危险操作默认=取消，非危险默认=确认。
- 与 ui_common.DIALOG_QSS（旧 QMessageBox 样式）互不冲突；新代码优先使用本模块。
"""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

__all__ = ["SHELL_QSS", "FramelessDialog", "ConfirmDialog", "MessageDialog", "block_escape"]

SHELL_QSS = """
QDialog { background: transparent; }
QFrame#dlgCard { background-color: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px; }
QWidget#dlgTitleBar { background: transparent; }
QLabel#dlgTitle { color: #0F172A; font-family: "Microsoft YaHei UI"; font-size: 11pt; font-weight: 700; background: transparent; }
QPushButton#dlgClose { background: transparent; border: none; color: #64748B; font-family: "Microsoft YaHei UI"; font-size: 15pt; font-weight: 400; border-radius: 6px; }
QPushButton#dlgClose:hover { background-color: #F1F5F9; color: #0F172A; }
QPushButton#dlgClose:pressed { background-color: #E2E8F0; }
QLabel#dlgText { color: #334155; font-family: "Microsoft YaHei UI"; font-size: 10pt; background: transparent; }
QLabel#dlgIconWarn { background-color: #FEF3C7; color: #B45309; border-radius: 18px; font-family: "Microsoft YaHei UI"; font-size: 15pt; font-weight: 700; }
QLabel#dlgIconDanger { background-color: #FEE2E2; color: #B91C1C; border-radius: 18px; font-family: "Microsoft YaHei UI"; font-size: 15pt; font-weight: 700; }
QLabel#dlgIconInfo { background-color: #DBEAFE; color: #1D4ED8; border-radius: 18px; font-family: "Microsoft YaHei UI"; font-size: 15pt; font-weight: 700; }
QPushButton#dlgPrimary { background-color: #2563EB; border: 1px solid #2563EB; color: #FFFFFF; border-radius: 7px; padding: 7px 18px; font-family: "Microsoft YaHei UI"; font-size: 10pt; font-weight: 600; min-width: 76px; }
QPushButton#dlgPrimary:hover { background-color: #1D4ED8; border-color: #1D4ED8; }
QPushButton#dlgPrimary:pressed { background-color: #1E40AF; }
QPushButton#dlgPrimary:disabled { background-color: #93C5FD; border-color: #93C5FD; color: #FFFFFF; }
QPushButton#dlgSecondary { background-color: #FFFFFF; border: 1px solid #CBD5E1; color: #1F2937; border-radius: 7px; padding: 7px 18px; font-family: "Microsoft YaHei UI"; font-size: 10pt; min-width: 76px; }
QPushButton#dlgSecondary:hover { background-color: #F8FAFC; border-color: #94A3B8; }
QPushButton#dlgSecondary:pressed { background-color: #F1F5F9; }
QPushButton#dlgSecondary:default { border: 1.5px solid #60A5FA; background-color: #EFF6FF; color: #1D4ED8; font-weight: 600; }
QPushButton#btnDanger { background-color: #FFFFFF; border: 1px solid #FCA5A5; color: #DC2626; border-radius: 7px; padding: 7px 18px; font-family: "Microsoft YaHei UI"; font-size: 10pt; font-weight: 600; min-width: 76px; }
QPushButton#btnDanger:hover { background-color: #FEF2F2; border-color: #EF4444; color: #B91C1C; }
QPushButton#btnDanger:pressed { background-color: #FEE2E2; }
QPushButton#btnDanger:default { background-color: #DC2626; border-color: #DC2626; color: #FFFFFF; }
"""


class FramelessDialog(QDialog):
    """无边框圆角弹窗基类：自绘标题栏（标题+×）、阴影、可拖动、居中、Esc 关闭。

    子类/调用方把内容放进 `self.body_layout`（或 `add_widget`）。
    """

    def __init__(self, parent=None, title="", closable=True, min_width=360):
        super().__init__(parent)
        self.setObjectName("appDialog")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setStyleSheet(SHELL_QSS)
        self.setWindowTitle(str(title or ""))
        self._closable = bool(closable)
        self._drag_offset = None
        self._centered = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(0)
        self._card = QFrame(self)
        self._card.setObjectName("dlgCard")
        outer.addWidget(self._card)
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(15, 23, 42, 80))
        self._card.setGraphicsEffect(shadow)

        card_lay = QVBoxLayout(self._card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        self._title_bar = QWidget(self._card)
        self._title_bar.setObjectName("dlgTitleBar")
        self._title_bar.setFixedHeight(48)
        tb = QHBoxLayout(self._title_bar)
        tb.setContentsMargins(22, 10, 12, 0)
        tb.setSpacing(8)
        self._title_label = QLabel(str(title or ""), self._title_bar)
        self._title_label.setObjectName("dlgTitle")
        tb.addWidget(self._title_label)
        tb.addStretch(1)
        self._close_btn = QPushButton("×", self._title_bar)
        self._close_btn.setObjectName("dlgClose")
        self._close_btn.setFixedSize(30, 30)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setToolTip("关闭")
        self._close_btn.setVisible(self._closable)
        self._close_btn.clicked.connect(self.reject)
        tb.addWidget(self._close_btn, 0, Qt.AlignmentFlag.AlignTop)
        card_lay.addWidget(self._title_bar)

        self.body = QWidget(self._card)
        self.body.setObjectName("dlgBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(22, 2, 22, 20)
        self.body_layout.setSpacing(12)
        card_lay.addWidget(self.body)
        self.setMinimumWidth(int(min_width))

        self._title_bar.installEventFilter(self)
        self._title_label.installEventFilter(self)

    # ---- 接口 ----
    def set_title(self, text):
        self.setWindowTitle(str(text or ""))
        self._title_label.setText(str(text or ""))

    def set_closable(self, closable):
        self._closable = bool(closable)
        self._close_btn.setVisible(self._closable)

    def add_widget(self, widget):
        self.body_layout.addWidget(widget)
        return widget

    def add_buttons_row(self, *buttons, align_right=True):
        """追加一行按钮（传入 QPushButton）；返回该行 QHBoxLayout。"""
        row = QHBoxLayout()
        row.setSpacing(8)
        if align_right:
            row.addStretch(1)
        for b in buttons:
            row.addWidget(b)
        self.body_layout.addLayout(row)
        return row

    # ---- 交互 ----
    def eventFilter(self, obj, event):
        if obj in (self._title_bar, self._title_label):
            et = event.type()
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return True
            if et == QEvent.Type.MouseMove and self._drag_offset is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    self.move(event.globalPosition().toPoint() - self._drag_offset)
                    return True
            if et == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
                return True
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._centered:
            self._centered = True
            self.adjustSize()
            par = self.parentWidget()
            if par is not None:
                win = par.window()
                geo = win.frameGeometry()
                self.move(geo.center().x() - self.width() // 2,
                          geo.center().y() - self.height() // 2)

    def keyPressEvent(self, event):
        # 全局禁用 ESC：不关闭/取消弹窗；只能用按钮/×关闭。
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            return
        super().keyPressEvent(event)


def _make_button(text, style="secondary"):
    """按样式造按钮：primary=蓝 / danger=红 / 其它=白。"""
    b = QPushButton(str(text))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setAutoDefault(False)
    if style == "primary":
        b.setObjectName("dlgPrimary")
    elif style == "danger":
        b.setObjectName("btnDanger")
    else:
        b.setObjectName("dlgSecondary")
    return b


class ConfirmDialog(FramelessDialog):
    """确认弹窗：图标 + 文案 + 取消/确认。

    危险操作（danger=True）→ 确认按钮=红色 btnDanger、默认按钮=取消；否则默认=确认。
    用法：
        ok = ConfirmDialog(page, "删除条目？", "…", confirm_text="删除", danger=True).ask()
    """

    def __init__(self, parent=None, title="确认", text="", confirm_text="确定",
                 cancel_text="取消", danger=False, icon="warn"):
        super().__init__(parent, title=title, closable=True, min_width=420)
        icon_kind = "danger" if danger else (icon or "warn")
        self._icon_label = QLabel("!" if icon_kind != "info" else "i", self.body)
        self._icon_label.setObjectName({"danger": "dlgIconDanger", "info": "dlgIconInfo"}.get(icon_kind, "dlgIconWarn"))
        self._icon_label.setFixedSize(36, 36)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._msg_label = QLabel(str(text or ""), self.body)
        self._msg_label.setObjectName("dlgText")
        self._msg_label.setWordWrap(True)
        self._msg_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._msg_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._msg_label, 1)
        self.body_layout.addLayout(row)

        self.cancel_btn = _make_button(cancel_text, "secondary")
        self.cancel_btn.clicked.connect(self.reject)
        self.confirm_btn = _make_button(confirm_text, "danger" if danger else "primary")
        self.confirm_btn.clicked.connect(self.accept)
        self.add_buttons_row(self.cancel_btn, self.confirm_btn)
        if danger:
            self.cancel_btn.setDefault(True)
            self.cancel_btn.setAutoDefault(True)
            self.confirm_btn.setAutoDefault(False)
        else:
            self.confirm_btn.setDefault(True)
            self.confirm_btn.setAutoDefault(True)
        self._confirmed = False

    def accept(self):
        self._confirmed = True
        super().accept()

    def ask(self):
        """执行弹窗；True=点了确认，False=取消/Esc/关闭。"""
        self._confirmed = False
        self.exec()
        return bool(self._confirmed)


class MessageDialog(FramelessDialog):
    """消息/提示弹窗：图标 + 文案 + 可配按钮列表。

    buttons=[(text, style), ...]；style: primary / secondary / danger。
    用法：
        clicked = MessageDialog(page, "导入文件", "导入失败：…", buttons=[("再试一次", "primary")]).ask()
    """

    def __init__(self, parent=None, title="提示", text="", buttons=None,
                 icon="info", closable=True):
        super().__init__(parent, title=title, closable=closable, min_width=420)
        self._icon_label = QLabel("i" if icon == "info" else "!", self.body)
        self._icon_label.setObjectName("dlgIconInfo" if icon == "info" else "dlgIconWarn")
        self._icon_label.setFixedSize(36, 36)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._msg_label = QLabel(str(text or ""), self.body)
        self._msg_label.setObjectName("dlgText")
        self._msg_label.setWordWrap(True)
        self._msg_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._msg_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self._msg_label, 1)
        self.body_layout.addLayout(row)

        self.buttons = {}
        specs = list(buttons or [("确定", "primary")])
        btns = []
        self._clicked = None
        for text_, style in specs:
            b = _make_button(text_, style)
            b.clicked.connect(lambda _=False, key=str(text_): self._on_button(key))
            self.buttons[str(text_)] = b
            btns.append(b)
        self.add_buttons_row(*btns)
        # 默认按钮：优先 primary；再次级第一个
        default_btn = None
        for text_, style in specs:
            if style == "primary":
                default_btn = self.buttons[str(text_)]
                break
        if default_btn is None and btns:
            default_btn = btns[0]
        if default_btn is not None:
            default_btn.setDefault(True)
            default_btn.setAutoDefault(True)

    def _on_button(self, key):
        self._clicked = key
        self.accept()

    def ask(self):
        """执行弹窗；返回被点按钮的文本；关闭/Esc → None。"""
        self._clicked = None
        self.exec()
        return self._clicked


class _EscBlocker(QObject):
    """事件过滤器：吞掉 Esc 键（旧式 QDialog/自定义窗口用；全局禁用 ESC）。"""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        return False


def block_escape(widget):
    """全局禁用 ESC：给任意 QDialog/QWidget 装 Esc 拦截器（不再关闭/回退）。

    本模块的 FramelessDialog 已内置（ConfirmDialog/MessageDialog/AddCategoryDialog 均继承）；
    仅当别处还有旧式 QDialog 时才需要显式调用本函数。返回拦截器（挂在 widget 上防回收）。
    """
    blocker = _EscBlocker(widget)
    widget.installEventFilter(blocker)
    try:
        widget._esc_blocker = blocker
    except Exception:  # noqa: BLE001
        pass
    return blocker
