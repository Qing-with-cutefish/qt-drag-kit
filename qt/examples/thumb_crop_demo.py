# -*- coding: utf-8 -*-
"""Thumbnail auto-crop minimal demo (no CAD; synthetic screenshot -> largest connected component -> 512x512).

Real flow: see ../qt/tank_thumb.py and ../qt/sw_thumb_capture.ps1.
This demo only shows auto-crop: synthesize a screenshot with toolbar/panel noise (cream model block + small icons),
then call detect_model_bbox / crop_model_square; model is cropped to 512x512 and panel icons are ignored.
运行：python thumb_crop_demo.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import tank_thumb as tt  # noqa: E402


def make_fake_sw_screenshot(path, w=900, h=700):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(244, 244, 244))
    p = QPainter(img)
    # 顶部工具栏 + 左右面板底色
    p.fillRect(0, 0, w, 70, QColor(238, 240, 243))
    p.fillRect(0, 70, 180, h - 70, QColor(248, 249, 250))
    p.fillRect(w - 200, 70, 200, h - 70, QColor(248, 249, 250))
    # 面板里的小奶油色图标（噪点；应被最大连通块策略忽略）
    for (x, y) in ((40, 110), (110, 110), (40, 180), (w - 150, 120), (w - 100, 200), (760, 90)):
        p.fillRect(x, y, 22, 22, QColor(248, 241, 199))
    # 模型：奶油色大块（带一块深色缺口模拟棱线/孔）
    p.fillRect(420, 190, 280, 360, QColor(248, 241, 199))
    p.fillRect(430, 380, 180, 200, QColor(60, 70, 80))
    p.end()
    assert img.save(str(path), "PNG")


def main():
    app = QApplication(sys.argv)  # noqa: F841  QImage 绘制需要 QGuiApplication
    out_dir = HERE / "_out"
    out_dir.mkdir(exist_ok=True)
    raw = out_dir / "fake_sw_screenshot.png"
    dst = out_dir / "thumb_demo_512.png"
    make_fake_sw_screenshot(raw)
    r = tt.crop_model_square(raw, dst, size=512)
    print("crop:", {k: r.get(k) for k in ("ok", "crop_mode", "crop", "bbox", "x0", "y0", "src")})
    if not r.get("ok"):
        print("FAILED:", r)
        return 1
    q = QImage(str(dst))
    print("output:", dst, q.width(), "x", q.height())
    # 自检：模型 bbox 应落在大块范围内（不含面板小图标），输出为 512×512
    bb = r.get("bbox") or {}
    ok = (q.width(), q.height()) == (512, 512) and r.get("crop_mode") == "auto"
    ok = ok and 400 <= bb.get("x0", 0) <= 440 and 690 <= bb.get("x1", 0) <= 720
    print("DEMO", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

