# -*- coding: utf-8 -*-
"""可选：从 Designer 示例行读取列表行高/字号（不 import Qt）。

在 Designer 中编辑 `ui/row_tune.ui` 的示例行 `lbl_row_sample`；
修改它的①字体大小(pt) ②高度(geometry height, px)，保存后由宿主轮询/重启生效。
（读取 .ui 的明文 XML；不依赖 JSON 配置文件。）
本模块只读 .ui + 兜底；不 import Qt。
"""
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
TUNE_UI_PATH = PROJECT_DIR / "ui" / "row_tune.ui"

DEFAULT_ROW_H = 48
DEFAULT_FONT_PT = 16
ROW_H_RANGE = (36, 96)
FONT_PT_RANGE = (14, 40)


def _clamp_int(value, default, lo, hi):
    try:
        v = int(round(float(value)))
    except Exception:  # noqa: BLE001
        return default
    return max(lo, min(hi, v))


def _read_ui(path):
    """从 .ui 解析示例行 lbl_row_sample：font/pointsize + geometry/height。返回 (row_h, font_pt, ok)。"""
    tree = ET.parse(str(path))
    root = tree.getroot()
    for w in root.iter("widget"):
        if w.attrib.get("name") != "lbl_row_sample":
            continue
        row_h = None
        font_pt = None
        for prop in w.findall("property"):
            nm = prop.attrib.get("name")
            if nm == "geometry":
                rect = prop.find("rect")
                if rect is not None:
                    h = rect.find("height")
                    if h is not None and h.text:
                        row_h = _clamp_int(h.text, DEFAULT_ROW_H, *ROW_H_RANGE)
            elif nm == "font":
                f = prop.find("font")
                if f is not None:
                    ps = f.find("pointsize")
                    if ps is not None and ps.text:
                        font_pt = _clamp_int(ps.text, DEFAULT_FONT_PT, *FONT_PT_RANGE)
                    else:
                        px = f.find("pixelsize")
                        if px is not None and px.text:
                            # 像素→pt 近似（96dpi：pt = px*0.75）
                            font_pt = _clamp_int(int(round(float(px.text) * 0.75)), DEFAULT_FONT_PT, *FONT_PT_RANGE)
        return (row_h if row_h is not None else DEFAULT_ROW_H,
                font_pt if font_pt is not None else DEFAULT_FONT_PT,
                True)
    return DEFAULT_ROW_H, DEFAULT_FONT_PT, False


def read_tuning(path=None):
    """读手调 .ui；缺失/坏 XML/缺属性/超范围 → 兜底默认（不抛异常、不崩）。"""
    p = Path(path) if path is not None else TUNE_UI_PATH
    try:
        rh, fp, ok = _read_ui(p)
        return {"row_height": rh, "font_pt": fp, "ok": bool(ok), "path": str(p)}
    except Exception:  # noqa: BLE001
        return {"row_height": DEFAULT_ROW_H, "font_pt": DEFAULT_FONT_PT, "ok": False, "path": str(p)}


def tuning_mtime(path=None):
    """手调 .ui 的 mtime（热加载判重）；缺失 → None。"""
    p = Path(path) if path is not None else TUNE_UI_PATH
    try:
        return p.stat().st_mtime_ns
    except Exception:  # noqa: BLE001
        return None


__all__ = ["TUNE_UI_PATH", "DEFAULT_ROW_H", "DEFAULT_FONT_PT", "ROW_H_RANGE", "FONT_PT_RANGE",
           "read_tuning", "tuning_mtime"]
