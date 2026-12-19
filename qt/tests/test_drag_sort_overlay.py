# -*- coding: utf-8 -*-
"""Public smoke tests for DragSort: mask/real swap/drop/cancel restore."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtWidgets import QApplication, QTreeWidget, QTreeWidgetItem

from drag_sort import DragSort

APP = QApplication.instance() or QApplication([])


def make_tree():
    tree = QTreeWidget()
    tree.setHeaderLabels(["Name", "Type", "State"])
    tree.resize(640, 420)
    for name in ("A", "B", "C", "D"):
        item = QTreeWidgetItem([name, "type", "ok"])
        item.setSizeHint(0, QSize(0, 48))
        tree.addTopLevelItem(item)
    tree.show()
    APP.processEvents()
    return tree


def names(tree):
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]


class DragSortTests(unittest.TestCase):
    def test_swap_drop_clears_mask_and_calls_callback(self):
        tree = make_tree()
        seen = []
        drag = DragSort(tree, row_height=48, font_pt=16,
                        key_of=lambda it: it.text(0), on_reorder=seen.append)
        self.assertEqual(drag.pitch, 60)
        drag.enter()
        APP.processEvents()
        vp = tree.viewport()
        first = tree.topLevelItem(0)
        pos = QPoint(10, tree.visualItemRect(first).center().y())
        self.assertTrue(drag.start("A", vp.mapToGlobal(pos)))
        APP.processEvents()
        self.assertFalse(first.isHidden())
        self.assertTrue(first.data(0, Qt.ItemDataRole.UserRole + 4))
        self.assertEqual(names(tree), ["A", "B", "C", "D"])
        second = tree.topLevelItem(1)
        r = tree.visualItemRect(second)
        drag.move_global(vp.mapToGlobal(QPoint(20, r.top() + 1)))
        APP.processEvents()
        self.assertEqual(names(tree), ["B", "A", "C", "D"])
        drag.finish(vp.mapToGlobal(QPoint(20, r.top() + 1)))
        APP.processEvents()
        self.assertEqual(seen, [1])
        self.assertFalse(first.data(0, Qt.ItemDataRole.UserRole + 4))
        self.assertFalse(drag.floating.isVisible())
        drag.exit()
        tree.close()

    def test_outside_release_restores_order_and_row(self):
        tree = make_tree()
        drag = DragSort(tree, row_height=48, font_pt=16, key_of=lambda it: it.text(0))
        drag.enter()
        APP.processEvents()
        vp = tree.viewport()
        first = tree.topLevelItem(0)
        pos = QPoint(10, tree.visualItemRect(first).center().y())
        self.assertTrue(drag.start("A", vp.mapToGlobal(pos)))
        second = tree.topLevelItem(1)
        r = tree.visualItemRect(second)
        drag.move_global(vp.mapToGlobal(QPoint(20, r.top() + 1)))
        APP.processEvents()
        self.assertEqual(names(tree), ["B", "A", "C", "D"])
        drag.finish(vp.mapToGlobal(QPoint(-50, -50)))
        APP.processEvents()
        self.assertEqual(names(tree), ["A", "B", "C", "D"])
        self.assertFalse(first.isHidden())
        self.assertFalse(first.data(0, Qt.ItemDataRole.UserRole + 4))
        drag.exit()
        tree.close()


if __name__ == "__main__":
    unittest.main()
