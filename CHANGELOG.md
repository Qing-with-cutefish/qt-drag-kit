# Changelog

All notable changes to **qt-drag-kit** are documented here.
The format follows Keep a Changelog and this project adheres to Semantic Versioning.

## [0.1.0]

First public release.

### Added
- **DragSort** (`qt/drag_sort.py`): drag-to-reorder overlay for `QTreeWidget` top-level rows.
  - Original rows stay in the tree and are masked as a white placeholder (no hidden rows, no extra placeholder item).
  - Floating row copy (full-width inset, centred on the cursor, clamped to the viewport) with shadow.
  - Real row swapping when the dragged row crosses a neighbour's visual boundary.
  - Drop commits the current order; cancel/outside release restores the original order; auto-scroll near edges.
- **Frameless dialogs** (`qt/ui_dialog.py`): `FramelessDialog`, `ConfirmDialog`, `MessageDialog`.
- **Armed back button** (`qt/ui_back_guard.py`): two-step back confirmation without layout changes.
- **Flow progress bar** (`qt/flow_progress.py`): animated `QProgressBar` subclass.
- **Drop overlay** (`qt/drop_overlay.py`): full-page drag-and-drop overlay with valid/invalid feedback.
- **Row tuning** (`qt/row_tune.py`) + `ui/row_tune.ui`: optional Designer-editable row height / font size.
- **Thumbnail capture (optional, Windows + SolidWorks)** (`qt/tank_thumb.py`, `qt/sw_thumb_capture.ps1`): UI-automation screenshot capture, largest-connected-component auto-crop to 512×512, atomic write, stale-work-dir sweep, and a shared thumbnail lookup helper.
- **Legacy PowerShell implementation** (`powershell/ListDragSort.ps1`): generalized WinForms drag-sort list logic.
- **Examples** (`qt/examples/`): `drag_sort_demo.py`, `thumb_crop_demo.py` (synthetic data, no CAD required).
- **Tests** (`qt/tests/`): public, self-contained tests for the core components.
- **Screenshots** (`screenshots/`): synthetic demo screenshots.

### Notes
- The legacy PowerShell implementation uses absolute top-position layout and host rebuild callbacks; the Qt implementation performs real tree-item moves.
- Thumbnail capture is optional and platform-specific; the image auto-crop demo runs without any CAD software.