# -*- coding: utf-8 -*-
"""DragSort 最小示例（合成数据；不含业务/公司内容）。

运行：python drag_sort_demo.py
依赖：PySide6；演示数据全部为自造「示例条目」。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMainWindow, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from drag_sort import DragSort

ROW_H = 48
FONT_PT = 16


class Demo(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DragSort 通用拖动排序示例（合成数据）")
        root = QWidget(self)
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        self.btn = QPushButton("进入拖动")
        lay.addWidget(self.btn)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["名称", "类型", "状态"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 160)
        lay.addWidget(self.tree)
        self.rows = [
            ("示例条目 A", "类型 1", "✓"),
            ("示例条目 B", "类型 2", "✓"),
            ("示例条目 C", "类型 1", "—"),
            ("示例条目 D", "类型 3", "✓"),
            ("示例条目 E", "类型 2", "—"),
        ]
        self.drag = DragSort(
            self.tree, row_height=ROW_H, font_pt=FONT_PT, key_of=lambda it: it.text(0),
            on_reorder=self._on_reorder,
        )
        self.drag.drag_mode_changed.connect(lambda _on: self._rebuild())
        self.btn.clicked.connect(self.drag.toggle)
        self._rebuild()

    def _rebuild(self):
        drag_mode = bool(getattr(self.drag, "mode", False))
        if drag_mode:
            for it in self._all_items():
                self.drag.cancel()
                break
        self.tree.clear()
        font = QFont("Microsoft YaHei UI")
        font.setPointSize(FONT_PT)
        for name, typ, state in self.rows:
            item = QTreeWidgetItem([("::  " + name) if drag_mode else name, typ, state])
            item.setFont(0, font)
            item.setSizeHint(0, QSize(0, self.drag.pitch if drag_mode else ROW_H))
            for c in range(3):
                item.setFont(c, font)
            if drag_mode:
                item.setData(0, Qt.ItemDataRole.UserRole + 3, True)
                item.setData(0, Qt.ItemDataRole.UserRole + 5, ROW_H)
            self.tree.addTopLevelItem(item)
        self.btn.setText("退出拖动" if drag_mode else "进入拖动")

    def _all_items(self):
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def _on_reorder(self, target):
        order = [it.text(0).replace("::  ", "") for it in self._all_items()]
        names = [r[0] for r in self.rows]
        visible = [n for n in names if n in order]
        moved = [n for n in order if n in names]
        if visible:
            rest = [r for r in self.rows if r[0] not in visible]
            self.rows = [r for n in moved for r in self.rows if r[0] == n] + rest
        print("reorder target=", target, "order=", order)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Demo()
    w.resize(900, 520)
    w.show()
    sys.exit(app.exec())

