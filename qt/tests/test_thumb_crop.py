# -*- coding: utf-8 -*-
"""Public smoke tests for thumbnail lookup and auto-crop (no CAD required)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QColor, QImage, QPainter

import tank_thumb as tt


def make_fake_screenshot(path):
    img = QImage(900, 700, QImage.Format.Format_RGB32)
    img.fill(QColor(244, 244, 244))
    p = QPainter(img)
    p.fillRect(0, 0, 900, 70, QColor(238, 240, 243))
    p.fillRect(0, 70, 180, 630, QColor(248, 249, 250))
    p.fillRect(700, 70, 200, 630, QColor(248, 249, 250))
    for x, y in ((40, 110), (110, 110), (40, 180), (750, 120), (800, 200)):
        p.fillRect(x, y, 22, 22, QColor(248, 241, 199))
    p.fillRect(420, 190, 280, 360, QColor(248, 241, 199))
    p.fillRect(430, 380, 180, 200, QColor(60, 70, 80))
    p.end()
    assert img.save(str(path), "PNG")


class ThumbTests(unittest.TestCase):
    def test_auto_crop_ignores_panel_noise(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "shot.png"
            dst = Path(td) / "out.png"
            make_fake_screenshot(src)
            res = tt.crop_model_square(src, dst, size=128)
            self.assertTrue(res.get("ok"), res)
            self.assertEqual(res.get("crop_mode"), "auto")
            out = QImage(str(dst))
            self.assertEqual((out.width(), out.height()), (128, 128))
            bb = res.get("bbox") or {}
            self.assertGreaterEqual(bb.get("x0", 0), 400)
            self.assertLessEqual(bb.get("x1", 0), 720)

    def test_thumbnail_lookup_and_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tdir = root / "templates" / "t1"
            tdir.mkdir(parents=True)
            self.assertIsNone(tt.thumb_path(root, "t1"))
            (tdir / "preview.png").write_bytes(b"x")
            self.assertTrue(tt.thumb_path(root, "t1").endswith("preview.png"))
            (tdir / "thumbnail.png").write_bytes(b"y")
            self.assertTrue(tt.thumb_path(root, "t1").endswith("thumbnail.png"))
            self.assertEqual(tt.TEMPLATE_DIRNAME, "templates")
            self.assertEqual(tt.META_NAME, "meta.json")
            self.assertEqual(tt.THUMB_NAME, "thumbnail.png")


if __name__ == "__main__":
    unittest.main()
