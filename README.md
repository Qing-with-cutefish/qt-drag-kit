# qt-drag-kit

> **PySide6 list drag-sort + reusable UI components + a legacy PowerShell ListDragSort + optional CAD screenshot thumbnail capture.**

`qt-drag-kit` is a small, dependency-light toolkit extracted from a real desktop application. It focuses on interactions that look simple to users but are fiddly to get right: **reordering rows by drag-and-drop**, **frameless dialogs**, **two-step back confirmation**, **animated progress**, **full-page drop overlays**, and an **optional screenshot-thumbnail helper** for 3D CAD models.

- **License:** MIT
- **Version:** v0.1.0
- **Author:** qt-drag-kit contributors
- **Runtime:** Python 3.10+ with PySide6 (Qt 6) on Windows / Linux / macOS; the legacy PowerShell component targets Windows PowerShell 5.1; the optional thumbnail capture targets Windows + SolidWorks.

---

## 1. Highlights

| Component | File | What it does |
|---|---|---|
| **DragSort** | `qt/drag_sort.py` | Drag-to-reorder overlay for `QTreeWidget` top-level rows: white placeholder, floating row copy, real row swapping, edge auto-scroll, restore on cancel. |
| Frameless dialogs | `qt/ui_dialog.py` | `FramelessDialog`, `ConfirmDialog`, `MessageDialog` — rounded white cards, self-drawn title/close/shadow/drag, safe defaults. |
| Two-step back | `qt/ui_back_guard.py` | `ArmedBack`: first click arms ("click again"), second click confirms; resets on outside click / page change. |
| Flow progress | `qt/flow_progress.py` | `FlowProgressBar`: `QProgressBar` subclass with moving highlight bands; still at 100%. |
| Drop overlay | `qt/drop_overlay.py` | `DropOverlay` / `DropOverlayHost`: full-page dark overlay, valid (green) / invalid (red) feedback. |
| Row tuning | `qt/row_tune.py` + `ui/row_tune.ui` | Optional Designer-editable row height / font size with hot reload and safe fallbacks. |
| Thumbnail capture (optional) | `qt/tank_thumb.py`, `qt/sw_thumb_capture.ps1` | Launch a visible CAD instance on a model copy, isometric view, `PrintWindow` capture (fallback: screen copy), auto-crop to 512×512, atomic write, cleanup. |
| Legacy PS | `powershell/ListDragSort.ps1` | Generalized WinForms drag-sort implementation. |
| Helpers | `qt/ui_common.py` | Load `.ui`, repolish, clickable-card filter. |
| Examples | `qt/examples/` | `drag_sort_demo.py`, `thumb_crop_demo.py` — synthetic data, runnable without any CAD software. |
| Tests | `qt/tests/` | 3 files / 8 tests (unittest): DragSort overlay/swap/restore, auto-crop + no-model failure, dialogs, progress, overlay, armed back. |
| Screenshots | `screenshots/` | Synthetic demo screenshots (no real models or business data). |

---

## 2. Repository layout

```
qt-drag-kit/
├─ qt/
│  ├─ drag_sort.py            DragSort overlay (main component)
│  ├─ row_tune.py             optional Designer row tuning
│  ├─ ui_common.py            .ui loading / repolish / click filter
│  ├─ ui_back_guard.py        ArmedBack two-step confirmation
│  ├─ ui_dialog.py            FramelessDialog / ConfirmDialog / MessageDialog
│  ├─ flow_progress.py        FlowProgressBar
│  ├─ drop_overlay.py         DropOverlay / DropOverlayHost
│  ├─ tank_thumb.py           optional thumbnail capture data layer + auto-crop
│  ├─ sw_thumb_capture.ps1    optional Windows/SolidWorks capture script
│  ├─ examples/
│  │  ├─ drag_sort_demo.py    synthetic DragSort demo
│  │  └─ thumb_crop_demo.py   synthetic auto-crop demo (no CAD needed)
│  └─ tests/                  public tests (unittest; test_drag_sort_overlay / test_components / test_thumb_crop)
├─ ui/row_tune.ui             optional Designer sample row
├─ powershell/
│  ├─ ListDragSort.ps1        legacy WinForms drag sort
│  └─ README.md
├─ screenshots/               synthetic demo screenshots
├─ README.md
├─ CHANGELOG.md
├─ LICENSE                    MIT
├─ requirements.txt
└─ .gitignore
```

---

## 3. Install & run

```bash
# 1) create a virtual environment (any Python 3.10+)
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

# 2) install dependency
pip install -r requirements.txt      # PySide6 >= 6.5

# 3) run the demos (synthetic data only)
python qt/examples/drag_sort_demo.py
python qt/examples/thumb_crop_demo.py

# 4) run public tests (from the repository root; standard library unittest only)
python -m unittest discover -s qt/tests -p "test_*.py" -v
# or run one test module directly:
python qt/tests/test_drag_sort_overlay.py
```

> Examples and tests are self-contained: they do not read real models, templates, or network resources.

---

## 4. DragSort — drag-to-reorder overlay for `QTreeWidget`

### 4.1 Why a placeholder + floating copy instead of an insertion line?

An insertion line is hard to read: users cannot tell what will happen on release, and dragging an **entire row** across columns makes columns look misaligned. DragSort instead keeps the **original rows in the tree**:

- At drag start, the dragged row receives a **masked** flag (`Qt.UserRole + 4`) and is repainted as a **white placeholder** (a light-tinted dashed card), while a **floating copy** of the whole row follows the cursor.
- When the dragged row crosses a neighbour's **visual top/bottom boundary**, the two rows are **really swapped** in the tree (`take`/`insert`), one step at a time.
- Release commits the current order; cancel or release outside restores the original order.

This avoids the hidden-row pitfall of Qt item views: `setHidden(True)` rows that are taken out and re-added can stay hidden; keeping the original row in place sidesteps that entirely.

### 4.2 Quick start

```python
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem
from drag_sort import DragSort

tree = QTreeWidget()
tree.setColumnCount(2)
tree.setHeaderHidden(True)
for name in ("Alpha", "Beta", "Gamma", "Delta"):
    tree.addTopLevelItem(QTreeWidgetItem([name, "detail"]))

drag = DragSort(
    tree,
    row_height=48,                 # content height of a row (px)
    font_pt=16,                    # font size for the floating copy
    handle_width=34,               # hit area for the left handle
    key_of=lambda item: item.text(0),
    on_reorder=lambda target: print("dropped at", target),  # target = dragged row index
)
drag.drag_mode_changed.connect(lambda on: print("drag mode:", on))

# enter/exit: drag.toggle() or drag.enter() / drag.exit()
```

### 4.3 Behaviour & parameters

| Item | Description |
|---|---|
| Row height / pitch | Normal rows use `row_height`; in drag mode the pitch is `row_height + round(row_height * 0.25)` (default 48 → 60, spacing 12). |
| Placeholder | The dragged row stays in the tree, marked `UserRole + 4` (masked) and painted as a placeholder; no hidden rows, no extra placeholder item. |
| Floating copy | Full-row temporary copy (frame + per-column labels); width = viewport width − 24; centred on the cursor and clamped to the viewport; shadow optional. |
| Swapping | Crossing a neighbour's inner visual top/bottom boundary swaps the two rows in place (`take`/`insert`), step by step; `target_index` is the dragged row's current visible index. |
| Commit | Release hides the floating copy, clears the mask and calls `on_reorder(target)`. |
| Cancel | Release outside or cancel restores the original top-level order and clears the mask. |
| Auto-scroll | Near the top/bottom edge, the view scrolls by `AUTO_SCROLL_PX` every `AUTO_SCROLL_MS` ms. |
| Safety | `Esc` is ignored while dragging; release outside cancels; `mode` and `active` are separate flags; `exit()` cancels any drag. |
| Roles (optional, host delegate) | `UserRole + 3` = drag-mode row flag; `UserRole + 4` = masked (placeholder); `UserRole + 5` = row height. Only column 0 is used by the module. |
| Attributes | `mode`, `active`, `key`, `item`, `target_index`, `gap`, `floating`, `pitch`, `drag_mode_changed(bool)`. |

### 4.4 Host responsibilities

- Keep **business relations** (mutual-exclusion groups, parent/child rows, hidden/disabled rows, persistence callbacks) in the host: DragSort only reorders **top-level rows**.
- If the host wants related rows to move as a unit, hide the dependent rows while dragging, so only "primary rows" remain; on drop, restore them under their parent/partner. The demo keeps it simple; real hosts typically rebuild rows on `drag_mode_changed`.
- Normal-state row frames, column widths, and alternating colors are host/delegate concerns.
- If Designer-based row height/font tuning is desired, wire `row_tune.read_tuning()` and rebuild rows on change.

### 4.5 Demo

```bash
python qt/examples/drag_sort_demo.py
```

The demo builds a small synthetic tree (`Item A–E`) and shows the white placeholder, the floating row copy, real swapping, drop commit, cancel/outside restore and mode toggling.

---

## 5. Other components

### 5.1 Frameless dialogs — `qt/ui_dialog.py`

```python
from ui_dialog import ConfirmDialog, MessageDialog

if ConfirmDialog(parent, "Delete item", "This cannot be undone.", confirm_text="Delete", danger=True).ask():
    ...

MessageDialog(parent, "Export", "Export finished.", buttons=[("OK", "primary")]).ask()
```

- Rounded white card with self-drawn title bar, close button, shadow and dragging; centred on the parent.
- `ConfirmDialog(..., danger=True)` highlights the destructive action and defaults to cancel; buttons are keyboard-safe.
- `MessageDialog` supports multiple buttons and returns the chosen label (or `None`).
- `QFileDialog` is intentionally kept as the native dialog.
- `SHELL_QSS` in the module holds the shared style sheet.

### 5.2 Two-step back — `qt/ui_back_guard.py`

```python
from ui_back_guard import ArmedBack

back = ArmedBack(back_button, page, on_confirm=go_back,
                 normal_text="← Back", armed_text="Click again")
```

First click arms the button (highlighted, label changes, **no navigation**); second click confirms; clicking elsewhere or changing pages resets it; button geometry is not changed.

### 5.3 Flow progress — `qt/flow_progress.py`

```python
from flow_progress import FlowProgressBar

bar = FlowProgressBar(parent)
bar.setRange(0, 100); bar.setValue(45); bar.setActive(True)
```

`FlowProgressBar` extends `QProgressBar` with two moving highlight bands. It respects the normal range/value API, stays still at 100%, and does not block the UI (update it from a timer or worker thread).

### 5.4 Drop overlay — `qt/drop_overlay.py`

```python
from drop_overlay import DropOverlayHost

host = DropOverlayHost(page, target=page, on_files=handle_files,
                       title="Drop files here", subtitle="Supported: .txt, .json")
```

A full-page overlay appears while files are dragged over the target: dark scrim + dashed frame + upload arrow; valid drops turn green ("✓ Imported"), invalid ones turn red with the supported types and clear back on leave/drop. File filtering and business rules belong to the host callback.

### 5.5 Row tuning — `qt/row_tune.py` + `ui/row_tune.ui`

```python
import row_tune
rh, fp = row_tune.read_tuning()   # e.g. (48, 16); falls back to defaults on missing/bad file
```

The sample row in `ui/row_tune.ui` can be edited in Qt Designer (row height and font size); the module parses the `.ui` and falls back to 48 / 16. This is optional: DragSort works with its own defaults.

### 5.6 Optional CAD screenshot thumbnails — `qt/tank_thumb.py` + `qt/sw_thumb_capture.ps1`

> **Optional, Windows + SolidWorks only.** The rest of the kit has no CAD dependency. The auto-crop demo runs without any CAD software.

Pipeline:

1. `capture_template_thumbnail(library_root, template_id)` (blocking; call from a worker thread):
   - checks for an **active CAD window** (`active_sw_windows()`): visible or minimised main windows count; hidden background instances do **not**; if active → returns `E-THUMB-SW-ACTIVE` without starting/copying/writing;
   - copies the model to a temporary working copy (originals are never modified);
   - launches an **independent visible CAD instance** on the copy (never closes other instances or user documents; only the instance started by the script);
   - isometric view + zoom-to-fit, then capture via `PrintWindow(PW_RENDERFULLCONTENT)` first, with a screen-copy fallback;
   - **auto-crops** using the largest connected component of the model colour (robust to window size, side panels and toolbar icons; fixed central crops break on wide windows or off-centre models);
   - scales to **512×512** and atomically writes `thumbnail.png`; **no** version/updated-at/index changes;
   - on failure (including an unreadable/placeholder model, `E-THUMB-NO-MODEL`) it does **not** write and keeps the previous thumbnail;
   - cleans up the temporary copy/screenshot/CAD instance in `finally`; stale work directories older than 15 minutes are swept at start.
2. `find_thumb(template_dir)` provides the shared lookup order (`thumbnail.png/jpg` → legacy `preview.png/jpg`).

**Directory convention** (constants at the top of `tank_thumb.py`): `templates/<id>/meta.json` (with `modelFile`); adjust `TEMPLATE_DIRNAME`, `META_NAME`, `THUMB_NAME`, or replace the first part of `capture_template_thumbnail` for your own layout.

**Errors:** `E-THUMB-NOTFOUND`, `NOTREADY`, `CAPTURE`, `TIMEOUT`, `CANCELLED`, `WRITE`, `SW-ACTIVE`, `SWCHECK`, `NO-MODEL`.

**Capture script:** `sw_thumb_capture.ps1` auto-detects `SLDWORKS.exe` (running process → COM registration → common install paths) or accepts `-SwExe`; it handles a common startup prompt by choosing "No/disable" for the optional marketplace add-in; `-CheckOnly` performs a read-only active-window check. Other CAD tools require adapting the launch/shortcut/window-title logic.

**Demo (no CAD):**

```bash
python qt/examples/thumb_crop_demo.py
```

The demo paints a synthetic "CAD-like" screenshot (light background, side panels with small icon noise, a large model-coloured block), then shows that the largest-connected-component detector crops the model to 512×512 and ignores the panel icons.

---

## 6. Legacy PowerShell drag sort — `powershell/ListDragSort.ps1`

A generalized WinForms list drag-sort implementation for Windows PowerShell 5.1 (no Python, no CAD, no network).

- Rows are host controls tagged `LDragRow:<index>`; the host provides `RowsProvider` and `OnReorder(from, to)` callbacks.
- Supports: parent rows only, hidden child rows, placeholder gap + floating copy, boundary swap, long-press start, cancel/outside restore, test hooks.
- Differences from the Qt version: absolute top-position layout with host rebuild callbacks; no auto-scroll; no per-column delegate frames; the Qt version performs real tree-item moves and avoids hidden-row pitfalls.
- See `powershell/README.md` for parameters and a minimal usage snippet.

---

## 7. Pitfalls & design notes

1. **Insertion lines vs. placeholder + floating copy.** A thin insertion line is hard to read and can misalign columns when dragging whole rows. A white placeholder *plus* a floating full-row copy makes the target slot obvious.
2. **Keep the original row; do not hide it.** Hiding a row and inserting a separate placeholder item is tempting, but restored hidden rows in Qt item views can stay hidden after `take → setHidden(False) → add`. Keeping the original row in place and masking it avoids the whole class of bugs.
3. **Spacing = 1/4 row height.** Row pitch is `row_height + round(row_height * 0.25)` (48 → 60, gap 12); the row frame covers the content height, not the gap.
4. **Host-side relations.** Mutual-exclusion pairs and parent/child rows should be handled by hiding dependent rows during drag, so only primary rows participate; the host restores children/partners on drop. This keeps drag math simple and the visual clean.
5. **Auto-scroll.** Scrolling on a timer moves viewport children; the floating copy can lag by one frame unless its geometry is re-applied after each scroll (optional polish).
6. **CAD thumbnails: UI automation, not COM.** In some installations the SolidWorks COM class is unavailable (`TYPE_E_ELEMENTNOTFOUND`). Launching a visible instance on a copy, sending the isometric/zoom shortcuts, and using `PrintWindow` works reliably; screen copy is a fallback and is occlusion-sensitive. Only close the instance you started; never touch hidden instances or user documents.
7. **Never store a screenshot without a model.** A placeholder/unreadable model yields a blank window or the CAD logo. Detect the model via the largest connected component and fail with `E-THUMB-NO-MODEL` (keep the old thumbnail) rather than falling back to a centre crop.
8. **Designer-edited `.ui` files.** Keep user-tuned `.ui` files as plain text and hot-reload them; avoid asking users to hand-edit JSON configuration. Always fall back to safe defaults when the sample row is missing or malformed.
9. **Cleanup.** Temporary model copies, work directories, screenshots and self-started CAD instances must be released in `finally` on success, failure, timeout and cancel; sweep stale work directories at the start of the next run.

---

## 8. Tests

Public, self-contained tests live under `qt/tests/` and use synthetic data/temp directories only (standard-library `unittest`, no pytest required):

```bash
python -m unittest discover -s qt/tests -p "test_*.py" -v
```

Covered behaviour (3 files, 8 tests): DragSort overlay (placeholder/masking, real swap, drop/cancel/restore), auto-crop (largest connected component vs. panel noise, no-model failure), frameless dialogs (`ConfirmDialog`/`MessageDialog`), `FlowProgressBar`, `DropOverlay`, and `ArmedBack`.

---

## 9. Limitations

- DragSort only reorders **top-level rows** of a `QTreeWidget`; tree children and business relations are the host's responsibility.
- The floating copy is a per-column label row; custom delegates with rich cell widgets are not mirrored in the copy.
- Thumbnail capture is **Windows + SolidWorks** specific and can take 20–60 s on a cold start; the optional marketplace prompt is auto-dismissed by choosing "No/disable".
- Thumbnail capture requires a visible CAD window; hidden background instances are ignored by design.
- The legacy PowerShell implementation has no auto-scroll and uses absolute top positions with host rebuilds.
- No installer or packaging is provided; use a virtual environment and copy the `qt/` (or `powershell/`) directory into your project.

---

## 10. License & acknowledgements

- **License:** [MIT](LICENSE) © 2026 qt-drag-kit contributors.
- **Acknowledgements:** Built with PySide6 / Qt 6; the legacy component uses .NET Windows Forms. Thanks to everyone who reported interaction edge cases and helped refine the placeholder model, destructive-action dialogs, drag/overlay behaviour and thumbnail cleanup rules.
- **Contributing:** Issues and pull requests are welcome once the repository is public. Please keep examples synthetic and avoid including proprietary data, models or screenshots.

---

*qt-drag-kit v0.1.0 — small interactions, carefully done.*
