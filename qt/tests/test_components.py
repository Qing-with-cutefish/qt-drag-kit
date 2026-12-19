# -*- coding: utf-8 -*-
"""Public smoke tests for FlowProgressBar, DropOverlay, dialogs and ArmedBack."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from drop_overlay import DropOverlay
from flow_progress import FlowProgressBar
from ui_back_guard import ArmedBack
from ui_dialog import ConfirmDialog, MessageDialog

APP = QApplication.instance() or QApplication([])


class ComponentTests(unittest.TestCase):
    def test_flow_progress_value(self):
        bar = FlowProgressBar()
        bar.setRange(0, 100)
        bar.setValue(45)
        self.assertEqual(bar.value(), 45)
        bar.setActive(False)
        bar.deleteLater()

    def test_drop_overlay_show_hide(self):
        page = QWidget()
        page.resize(400, 300)
        overlay = DropOverlay(page, title="Drop files", subtitle="read only")
        page.show()
        overlay.show_overlay()
        APP.processEvents()
        self.assertTrue(overlay.isVisible())
        overlay.hide_overlay()
        self.assertFalse(overlay.isVisible())
        page.close()

    def test_dialogs_construct(self):
        page = QWidget()
        d1 = ConfirmDialog(page, "Confirm", "Proceed?", confirm_text="OK", cancel_text="Cancel")
        self.assertEqual(d1.windowTitle(), "Confirm")
        d1.close()
        d2 = MessageDialog(page, "Message", "Done", buttons=[("OK", "primary")])
        self.assertTrue(d2.windowTitle())
        d2.close()
        page.close()

    def test_armed_back_two_click(self):
        page = QWidget()
        page.resize(300, 100)
        btn = QPushButton("Back", page)
        btn.move(10, 10)
        seen = []
        guard = ArmedBack(btn, page, on_confirm=lambda: seen.append(True))
        page.show()
        APP.processEvents()
        QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
        APP.processEvents()
        self.assertTrue(guard.is_armed())
        QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
        APP.processEvents()
        self.assertEqual(seen, [True])
        page.close()


if __name__ == "__main__":
    unittest.main()
