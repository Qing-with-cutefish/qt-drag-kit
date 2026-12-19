# -*- coding: utf-8 -*-
"""Thumbnail generation: CAD screenshot capture + auto crop + atomic write + unified lookup.

Flow:
  copy model to a temporary working copy -> open the copy in a visible CAD instance
  -> isometric view + zoom-to-fit -> capture the client area
  -> crop to square (margin) -> 512x512 -> templates/<id>/thumbnail.png (ASCII temp + atomic replace)
  -> does not write any index/library, does not bump version/updatedAt, does not export.
  `sw_thumb_capture.ps1` is used by `_capture_with_sw` (same directory, or override with env `SW_CAPTURE_PS1`),
  or tests can inject `capture_fn`.
"""
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

TEMPLATE_DIRNAME = "templates"
META_NAME = "meta.json"
THUMB_NAME = "thumbnail.png"
THUMB_NAMES = ("thumbnail.png", "thumbnail.jpg")
FALLBACK_NAMES = ("preview.png", "preview.jpg")  # legacy compatibility
THUMB_SIZE = 512          # source/output square size
MARGIN = 0.06             # 留边 5–8%
THUMB_CAPTURE_PS1 = "sw_thumb_capture.ps1"
DEFAULT_TIMEOUT = 90
AUTO_MARGIN = 0.12        # 自动裁（SW 截图）模型留边：模型占 ~80%
FALLBACK_SIDE_RATIO = 0.62
SW_ACTIVE_REASON = "An active SolidWorks window was detected; import aborted. Close SolidWorks and retry."
SW_CHECK_REASON = "Could not detect SolidWorks state; import aborted. Please retry later."


def find_thumb(template_dir):
    """Return the thumbnail path (thumbnail.png/jpg first, legacy preview.png/jpg fallback); None if absent."""
    if not template_dir:
        return None
    d = Path(template_dir)
    for n in THUMB_NAMES + FALLBACK_NAMES:
        p = d / n
        if p.is_file():
            return str(p)
    return None


def thumb_path(library_root, template_id):
    tdir = Path(str(library_root)).resolve() / TEMPLATE_DIRNAME / str(template_id)
    return find_thumb(tdir)


def has_thumb(library_root, template_id):
    return thumb_path(library_root, template_id) is not None


def active_sw_windows(timeout=8):
    """返回当前"活动的" SW 主窗口列表 [{pid, title}]；隐藏后台实例（MainWindowHandle=0）不算。

    #29：可见或最小化的 SW 主窗口（MainWindowHandle 非 0）才算；检测失败抛 RuntimeError（调用方中断更安全）。
    """
    ps = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='Stop'; "
        "$w=@(Get-Process SLDWORKS -ErrorAction SilentlyContinue | "
        "Where-Object { $_.MainWindowHandle -ne 0 } | "
        "ForEach-Object { @{ pid = [int]$_.Id; title = [string]$_.MainWindowTitle } }); "
        "if ($w.Count -eq 0) { '[]' } else { $w | ConvertTo-Json -Compress }"
    )
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=max(3, int(timeout)),
            encoding="utf-8", errors="replace",
        )
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"SW 状态检测失败：{type(exc).__name__}") from exc
    if cp.returncode != 0:
        tail = (cp.stderr or cp.stdout or "").strip().splitlines()[-1:] or ["SW 状态检测失败"]
        raise RuntimeError(str(tail[0])[:160])
    txt = (cp.stdout or "").strip()
    if not txt:
        return []
    import json as _json
    try:
        data = _json.loads(txt)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("SW 状态检测输出无法解析") from exc
    if isinstance(data, dict):
        data = [data]
    out = []
    for x in data or []:
        if isinstance(x, dict):
            out.append({"pid": int(x.get("pid") or x.get("Id") or 0), "title": str(x.get("title") or x.get("MainWindowTitle") or "")})
    return out


def _sw_state(active_check=None):
    """统一活动 SW 检查：返回 (windows, error)。支持 list / dict(windows|items|pids|ok) / 异常。"""
    try:
        r = active_sw_windows() if active_check is None else active_check()
    except Exception as exc:  # noqa: BLE001
        return None, {"ok": False, "error": "E-THUMB-SWCHECK", "reason": SW_CHECK_REASON,
                      "detail": f"{type(exc).__name__}: {exc}"[:160]}
    if isinstance(r, dict):
        if r.get("ok") is False or r.get("error"):
            return None, {"ok": False, "error": "E-THUMB-SWCHECK", "reason": SW_CHECK_REASON,
                          "detail": str(r.get("reason") or r.get("error") or "")[:160]}
        if isinstance(r.get("windows"), list):
            return r.get("windows") or [], None
        if isinstance(r.get("items"), list):
            return r.get("items") or [], None
        if isinstance(r.get("pids"), list):
            return [{"pid": int(p), "title": ""} for p in r.get("pids") or []], None
        return [], None
    if r is None:
        return [], None
    if isinstance(r, (list, tuple, set)):
        return list(r), None
    return [], None


def _qimage():
    from PySide6.QtGui import QImage  # 延迟导入：无 Qt 环境也能用路径函数
    return QImage


def crop_square_resize(src_path, dst_path, size=THUMB_SIZE, margin=MARGIN):
    """把截屏 PNG 裁正方（居中；可选留边）并缩放为 size×size 写 PNG（临时 ASCII→原子替换）。

    GDI+/中文路径注意：调用方先把截屏存 ASCII 临时路径；本函数写 <dst>.tmp 再 os.replace。
    """
    QImage = _qimage()
    from PySide6.QtCore import Qt
    img = QImage(str(src_path))
    if img.isNull():
        return {"ok": False, "error": "E-THUMB-CAPTURE", "reason": "截屏图无法读取（可能被遮蔽/黑屏）"}
    w, h = img.width(), img.height()
    side = min(w, h)
    if side <= 0:
        return {"ok": False, "error": "E-THUMB-CAPTURE", "reason": "截屏尺寸无效"}
    # 居中正方；margin 为额外留边比例（裁得略小→模型周围留白；不放大源图）
    m = max(0.0, min(0.15, float(margin or 0.0)))
    cut = max(1, int(round(side * (1.0 - 2.0 * m))))
    x0 = (w - cut) // 2
    y0 = (h - cut) // 2
    sq = img.copy(x0, y0, cut, cut)
    out = sq.scaled(int(size), int(size), Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
    dst = Path(str(dst_path))
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    try:
        if not out.save(str(tmp), "PNG"):
            return {"ok": False, "error": "E-THUMB-WRITE", "reason": "thumbnail PNG write failed"}
        os.replace(str(tmp), str(dst))
    except Exception as exc:  # noqa: BLE001
        try:
            tmp.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass
        return {"ok": False, "error": "E-THUMB-WRITE", "reason": f"thumbnail write failed：{type(exc).__name__}"}
    return {"ok": True, "path": str(dst), "size": int(size), "src": (w, h), "crop": cut}


def detect_model_bbox(img):
    """在 SW 窗口截图里找模型（奶油色最大连通块）bbox：缩小到 ≤480 宽后按颜色+最大连通域筛选。

    Machine/layout independence: window sizes and panel widths vary;
    不能靠固定"中央区域"裁剪；改为整窗找奶油色**最大连通块**（模型是一大块；任务窗格/工具栏图标只是小噪点），
    再按面积/尺寸校验。返回 {"x0","y0","x1","y1","count","mode":"auto"}（原图坐标）或 None（→中心兜底）。
    """
    from PySide6.QtCore import Qt
    w, h = img.width(), img.height()
    if w < 200 or h < 150:
        return None
    sw = 480
    sh = max(1, int(round(h * sw / float(w))))
    small = img.scaled(sw, sh, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    # 只排除最外侧边框（标题栏/底栏）；左右任务窗格交给"最大连通块"区分
    xa, xb = int(0.12 * sw), int(0.95 * sw)
    ya, yb = int(0.12 * sh), int(0.97 * sh)
    if xb <= xa or yb <= ya:
        return None
    mask = bytearray(sw * sh)
    for y in range(ya, yb):
        row = y * sw
        for x in range(xa, xb):
            c = small.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            # SW 默认零件外观奶油色（实测 248,241,199）：高亮黄、低蓝
            if r > 200 and g > 190 and (r - b) > 25 and (g - b) > 20 and b < 215:
                mask[row + x] = 1
    # 最大连通块（4 邻域；迭代 BFS，避免递归深度）
    seen = bytearray(sw * sh)
    best = None  # (count, minx, miny, maxx, maxy)
    for y in range(ya, yb):
        for x in range(xa, xb):
            i0 = y * sw + x
            if not mask[i0] or seen[i0]:
                continue
            stack = [i0]
            seen[i0] = 1
            cnt = 0
            minx = maxx = x
            miny = maxy = y
            while stack:
                cur = stack.pop()
                cy, cx = divmod(cur, sw)
                cnt += 1
                if cx < minx:
                    minx = cx
                elif cx > maxx:
                    maxx = cx
                if cy < miny:
                    miny = cy
                elif cy > maxy:
                    maxy = cy
                if cx > xa and mask[cur - 1] and not seen[cur - 1]:
                    seen[cur - 1] = 1
                    stack.append(cur - 1)
                if cx < xb - 1 and mask[cur + 1] and not seen[cur + 1]:
                    seen[cur + 1] = 1
                    stack.append(cur + 1)
                if cy > ya and mask[cur - sw] and not seen[cur - sw]:
                    seen[cur - sw] = 1
                    stack.append(cur - sw)
                if cy < yb - 1 and mask[cur + sw] and not seen[cur + sw]:
                    seen[cur + sw] = 1
                    stack.append(cur + sw)
            if best is None or cnt > best[0]:
                best = (cnt, minx, miny, maxx, maxy)
    if best is None:
        return None
    n, minx, miny, maxx, maxy = best
    # 校验：够大（不是图标噪点）、不过大（不是整片背景误判）、尺寸合理
    if n < 0.008 * sw * sh:
        return None
    bw = (maxx - minx + 1) / float(sw)
    bh = (maxy - miny + 1) / float(sh)
    if bw < 0.06 or bw > 0.85 or bh < 0.06 or bh > 0.92:
        return None
    if (maxx - minx + 1) * (maxy - miny + 1) > 0.66 * sw * sh:
        return None
    sx = w / float(sw)
    sy = h / float(sh)
    return {
        "x0": int(round(minx * sx)), "y0": int(round(miny * sy)),
        "x1": int(round((maxx + 1) * sx)), "y1": int(round((maxy + 1) * sy)),
        "count": n, "mode": "auto",
    }


def crop_model_square(src_path, dst_path, size=THUMB_SIZE, margin=AUTO_MARGIN, allow_fallback=False):
    """SW 截图→模型自动居中裁方（识别奶油色模型 bbox）→ size×size 原子写。

    A fake/placeholder model may fail to open and produce a logo/blank window;
    therefore **no center fallback by default**: no model detected -> E-THUMB-NO-MODEL (no write, existing image kept);
    allow_fallback=True 仅用于特殊场景（测试/兼容）。
    """
    QImage = _qimage()
    from PySide6.QtCore import Qt
    img = QImage(str(src_path))
    if img.isNull():
        return {"ok": False, "error": "E-THUMB-CAPTURE", "reason": "截屏图无法读取（可能被遮蔽/黑屏）"}
    w, h = img.width(), img.height()
    if w <= 0 or h <= 0:
        return {"ok": False, "error": "E-THUMB-CAPTURE", "reason": "截屏尺寸无效"}
    bbox = detect_model_bbox(img)
    mode = "auto"
    if bbox:
        bw = bbox["x1"] - bbox["x0"]
        bh = bbox["y1"] - bbox["y0"]
        cx = (bbox["x0"] + bbox["x1"]) // 2
        cy = (bbox["y0"] + bbox["y1"]) // 2
        side = int(round(max(bw, bh) * (1.0 + 2.0 * float(margin or 0.0))))
        side = max(64, min(side, w, h))
        x0 = max(0, min(cx - side // 2, w - side))
        y0 = max(0, min(cy - side // 2, h - side))
    elif allow_fallback:
        mode = "fallback"
        side = max(64, min(int(round(h * FALLBACK_SIDE_RATIO)), w, h))
        cx = int(round(w * 0.48))
        cy = int(round(h * 0.53))
        x0 = max(0, min(cx - side // 2, w - side))
        y0 = max(0, min(cy - side // 2, h - side))
    else:
        return {"ok": False, "error": "E-THUMB-NO-MODEL",
                "reason": "No model detected in the screenshot (model may be unopenable, a placeholder, or still loading); thumbnail not written, existing image kept"}
    sq = img.copy(x0, y0, side, side)
    out = sq.scaled(int(size), int(size), Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
    dst = Path(str(dst_path))
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    try:
        if not out.save(str(tmp), "PNG"):
            return {"ok": False, "error": "E-THUMB-WRITE", "reason": "thumbnail PNG write failed"}
        os.replace(str(tmp), str(dst))
    except Exception as exc:  # noqa: BLE001
        try:
            tmp.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass
        return {"ok": False, "error": "E-THUMB-WRITE", "reason": f"thumbnail write failed：{type(exc).__name__}"}
    return {"ok": True, "path": str(dst), "size": int(size), "src": (w, h), "crop": side,
            "crop_mode": mode, "bbox": bbox, "x0": x0, "y0": y0}


def _capture_with_sw(model_copy, out_png, timeout=DEFAULT_TIMEOUT, library_root=None, thumb_size=THUMB_SIZE):
    """Capture entry: call `sw_thumb_capture.ps1` (same directory / env SW_CAPTURE_PS1) using the UI route (visible CAD instance + PrintWindow first).

    Set env SW_CAPTURE_PS1 to override the script path; the script writes a plain PNG to out_png;
    最后一行 JSON {ok,method,...} 或 {ok:false,code,reason}。
    """
    here = Path(__file__).resolve().parent.parent
    script = os.environ.get("SW_CAPTURE_PS1") or str(Path(__file__).resolve().parent / THUMB_CAPTURE_PS1)
    if not Path(script).is_file():
        return {"ok": False, "error": "E-THUMB-NOTREADY", "reason": "SW capture script is not ready"}
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script,
             "-ModelCopy", str(model_copy), "-OutPng", str(out_png), "-TimeoutSec", str(int(timeout))],
            capture_output=True, text=True, timeout=max(5, int(timeout) + 15), encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "E-THUMB-TIMEOUT", "reason": "SW 截屏超时"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "E-THUMB-CAPTURE", "reason": f"SW 截屏启动失败：{type(exc).__name__}"}
    info = {}
    for line in reversed((cp.stdout or "").strip().splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                import json as _json
                info = _json.loads(s)
            except Exception:  # noqa: BLE001
                info = {}
            break
    ok_png = Path(out_png).is_file() and Path(out_png).stat().st_size > 0
    if cp.returncode != 0 or not ok_png or not info.get("ok"):
        code = str(info.get("code") or "E-THUMB-CAPTURE")
        reason = str(info.get("reason") or "")
        if code == "E-THUMB-SW-ACTIVE":
            return {"ok": False, "error": "E-THUMB-SW-ACTIVE", "reason": SW_ACTIVE_REASON,
                    "active_windows": info.get("windows") or []}
        if not reason:
            tail = (cp.stderr or cp.stdout or "").strip().splitlines()[-1:] or ["未知错误"]
            reason = str(tail[0])[:160]
        return {"ok": False, "error": code, "reason": "SW 截屏失败：" + reason[:200],
                "method": info.get("method")}
    return {"ok": True, "path": str(out_png), "method": info.get("method") or "",
            "meta": info}


def capture_template_thumbnail(library_root, template_id, *, size=THUMB_SIZE, margin=MARGIN,
                               capture_fn=None, timeout=DEFAULT_TIMEOUT, work_root=None, cancel=None,
                               active_check=None):
    """Capture a thumbnail: copy the model -> capture (SW/CAD) -> square crop/resize -> templates/<id>/thumbnail.png.

    不改原模型/正本；不写库/索引；不升版、不改 updatedAt、不算同内容；不导出 4 件；失败不半写。
    """
    root = Path(str(library_root)).resolve()
    tid = str(template_id or "").strip()
    if not tid:
        return {"ok": False, "error": "E-THUMB-NOTFOUND", "reason": "template ID is empty"}
    tdir = root / TEMPLATE_DIRNAME / tid
    if not tdir.is_dir():
        return {"ok": False, "error": "E-THUMB-NOTFOUND", "reason": "template directory not found"}
    try:
        import json as _json
        doc = _json.loads((tdir / META_NAME).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "E-THUMB-NOTFOUND", "reason": "meta.json missing or corrupt"}
    model_name = str(doc.get("modelFile") or "model.SLDPRT")
    src_model = tdir / model_name
    if not src_model.is_file():
        return {"ok": False, "error": "E-THUMB-NOTFOUND", "reason": f"模型文件缺失：{model_name}"}
    # #29：启动前实检活动 SW 窗口（有→中断，不启动/不复制/不改任何东西；隐藏后台实例不算）
    sw_wins, sw_err = _sw_state(active_check)
    if sw_err:
        return sw_err
    if sw_wins:
        return {"ok": False, "error": "E-THUMB-SW-ACTIVE", "reason": SW_ACTIVE_REASON,
                "active_windows": sw_wins}
    # 临时工作副本（不改正本/原模型；失败/成功都清理）
    base = Path(str(work_root)) if work_root else (Path(tempfile.gettempdir()) / "qt_drag_kit_thumb")
    try:
        base.mkdir(parents=True, exist_ok=True)
        wdir = Path(tempfile.mkdtemp(prefix=f"thumb_{tid[:20]}_", dir=str(base)))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "E-THUMB-WRITE", "reason": f"临时目录创建失败：{type(exc).__name__}"}
    raw_png = wdir / "capture.png"
    model_copy = wdir / model_name
    target = tdir / THUMB_NAME
    try:
        shutil.copy2(src_model, model_copy)
        if cancel is not None and cancel():
            return {"ok": False, "error": "E-THUMB-CANCELLED", "reason": "已取消"}
        fn = capture_fn or _capture_with_sw
        try:
            cap = fn(model_copy, raw_png, timeout) if capture_fn is not None else fn(model_copy, raw_png, timeout, library_root=root, thumb_size=size)
        except TypeError:
            cap = fn(model_copy, raw_png, timeout)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": "E-THUMB-CAPTURE", "reason": f"截屏异常：{type(exc).__name__}"}
        if not isinstance(cap, dict) or not cap.get("ok"):
            cap = cap if isinstance(cap, dict) else {"error": "E-THUMB-CAPTURE", "reason": "截屏失败"}
            return {"ok": False, "error": cap.get("error") or "E-THUMB-CAPTURE", "reason": cap.get("reason") or "截屏失败"}
        if cancel is not None and cancel():
            return {"ok": False, "error": "E-THUMB-CANCELLED", "reason": "已取消"}
        res = crop_model_square(raw_png, target, size=size, margin=(AUTO_MARGIN if margin == MARGIN else margin))
        if not res.get("ok"):
            return res
        return {"ok": True, "action": "import_thumbnail", "template_id": tid, "thumb_name": THUMB_NAME,
                "thumb_path": str(target), "size": int(size), "source": "screenshot",
                "crop_mode": res.get("crop_mode"), "bbox": res.get("bbox"),
                "version_changed": False, "updated_at_changed": False, "library_written": False,
                "content_same_changed": False}
    finally:
        try:
            shutil.rmtree(wdir, ignore_errors=True)
        except Exception:  # noqa: BLE001
            pass


__all__ = ["THUMB_NAME", "THUMB_NAMES", "FALLBACK_NAMES", "THUMB_SIZE", "MARGIN", "AUTO_MARGIN",
           "SW_ACTIVE_REASON", "SW_CHECK_REASON", "find_thumb", "thumb_path", "has_thumb",
           "active_sw_windows", "crop_square_resize", "detect_model_bbox",
           "crop_model_square", "capture_template_thumbnail"]
