# -*- coding: utf-8 -*-
"""Qt 公共小件（跨页面/组件复用，只做通用事，不含业务）。

- load_ui(path)                 加载 .ui（QUiLoader），失败直接报错
- repolish(widget)              动态属性（selected/state…）变了以后让 QSS 重新生效
- ClickFilter                   通用点击过滤器：左键松开 → clicked(item_id) 信号
- make_clickable(widget, id, f) 给任意 QWidget 挂点击：写 item_id、装过滤器、手型光标、子 QLabel 鼠标穿透
"""
from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication, QLabel

# 悬停提示统一白底黑字（部分机器/深色下默认黑底、字看不见）；加载任何界面前装到 QApplication 上
TOOLTIP_QSS = (
    "QToolTip { background-color: #FFFFFF; color: #1F2937; border: 1px solid #CBD5E1; padding: 4px 8px; }"
)

# 统一弹窗/提示样式辅助（可复用）
DIALOG_QSS = """
QMessageBox { background-color: #FFFFFF; }
QMessageBox QLabel { color: #1F2937; font-family: "Microsoft YaHei"; font-size: 10pt; background: transparent; }
QMessageBox QPushButton { min-width: 80px; padding: 6px 18px; border-radius: 6px; border: 1px solid #D1D5DB; background-color: #FFFFFF; color: #1F2937; font-family: "Microsoft YaHei"; font-size: 10pt; }
QMessageBox QPushButton:hover { background-color: #F3F4F6; border-color: #9CA3AF; }
QMessageBox QPushButton:pressed { background-color: #E5E7EB; }
QMessageBox QPushButton:default { background-color: #2563EB; border-color: #2563EB; color: #FFFFFF; }
QMessageBox QPushButton:default:hover { background-color: #1D4ED8; border-color: #1D4ED8; }
QMessageBox QPushButton#btnDanger { border: 1px solid #DC2626; color: #DC2626; background-color: #FFFFFF; }
QMessageBox QPushButton#btnDanger:hover { background-color: #FEE2E2; border-color: #B91C1C; color: #B91C1C; }
QMessageBox QPushButton#btnDanger:pressed { background-color: #FECACA; }
QMessageBox QPushButton#btnDanger:default { background-color: #DC2626; border-color: #DC2626; color: #FFFFFF; }
"""


def ensure_tooltip_style():
    """给 QApplication 装 QToolTip 样式（幂等；load_ui / main 都会调）。"""
    app = QApplication.instance()
    if app is None or getattr(app, "_tooltip_style_ready", False):
        return
    app.setStyleSheet((app.styleSheet() + "\n" + TOOLTIP_QSS).strip())
    app._tooltip_style_ready = True


def ensure_dialog_style():
    """给 QApplication 装 QMessageBox/btnDanger 现代化样式（幂等；load_ui / main 都会调）。"""
    app = QApplication.instance()
    if app is None or getattr(app, "_dialog_style_ready", False):
        return
    app.setStyleSheet((app.styleSheet() + "\n" + DIALOG_QSS).strip())
    app._dialog_style_ready = True


def load_ui(path):
    """加载 .ui 文件；失败抛 RuntimeError（带路径）。"""
    ensure_tooltip_style()
    ensure_dialog_style()
    loader = QUiLoader()
    widget = loader.load(str(path))
    if widget is None:
        raise RuntimeError(f"加载 UI 失败：{path}")
    return widget


def repolish(widget):
    """动态属性变了以后，让该控件的 QSS 重新求值（否则 [selected="true"] 不生效）。"""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ClickFilter(QObject):
    """把 QWidget 的左键释放事件转成 clicked(item_id) 信号。

    被点控件需先用 make_clickable() 写上动态属性 item_id（或 setProperty("item_id", id)）。
    多个可点击卡片共用这一份，不再各写一遍。
    """

    clicked = Signal(str)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            item_id = watched.property("item_id")
            if item_id:
                self.clicked.emit(str(item_id))
                return True
        return super().eventFilter(watched, event)


def make_clickable(widget, item_id, click_filter):
    """把 widget 变成可点项：item_id + 事件过滤器 + 手型光标 + 子 QLabel 鼠标穿透（点文字=点卡片）。"""
    widget.setProperty("item_id", item_id)
    widget.installEventFilter(click_filter)
    widget.setCursor(Qt.PointingHandCursor)
    for label in widget.findChildren(QLabel):
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
