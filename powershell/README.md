# ListDragSort.ps1（PowerShell 旧版拖动排序 · 通用整理）

整理自旧版 WinForms 列表拖动排序实现；只保留通用拖动逻辑，去除业务/公司/项目/路径内容。

## 依赖

- Windows PowerShell 5.1
- .NET `System.Windows.Forms` / `System.Drawing`（Windows 自带）
- 不依赖三维 CAD、网络或第三方模块。

## 宿主约定

- 行控件 `Tag` 为 `LDragRow:<index>`（例：`LDragRow:0`）；列表为 WinForms 容器（如 Panel）。
- 宿主提供 `RowsProvider`：返回数据对象数组，至少含 `Name`、`Parent`、可选 `DragHidden`（与 Qt 版父项/子项概念对应）。
- 宿主提供 `OnReorder(from, to)`：拖动结束且落位变化时回调；回调内由宿主重建内容/顺序。
- 可选 `IsLocked`、`Enabled` 回调控制锁定/启用；`LongPressMs` 控制手柄长按阈值。

最小调用：

```powershell
. .\ListDragSort.ps1
$state = Initialize-ListDragSort -List $panel `
    -RowsProvider { $script:rows } `
    -OnReorder { param($from, $to) Move-RowData $from $to } `
    -RowHeight 44 -Spacing 11 -GapHeight 44 -HandleWidth 32 -LongPressMs 100
```

> 行 Tag 由宿主在创建行时设置；`OnReorder` 回调会重建视觉，不要在回调后再用旧 `BaseTops` 摆位。

## 关键参数（与 Qt 版对照）

| 参数 | 默认 | 说明 |
|---|---|---|
| `RowHeight` | 44 | 行内容/占位高度 |
| `Spacing` | 11 | 拖动模式下行间距（槽高=RowHeight+Spacing） |
| `GapHeight` | 44 | 占位槽高度 |
| `HandleWidth` | 32 | 左侧手柄命中宽度（`X > HandleWidth` 不起拖） |
| `LongPressMs` | 100 | 长按启动阈值（0=立即开始） |
| `IsLocked` / `Enabled` | `$null` | 回调；返回 true 才可拖 |
| `IndentPx` | 20 | 缩进（保留参数） |

## 行为

- 只拖父项（`Parent` 非空不响应）；拖动时隐藏子行，结束/取消恢复。
- 蓝/浅色占位槽 `LDragGap` 随目标槽移动；浮动副本 `LDragGhost` 跟手。
- 越界换位：`slot = 已越过的栏顶边界数`（单调计数，无回弹）。
- 松手落位：在列表外 → 恢复原顺序；列表内 → 按落点 `OnReorder(from,to)`。
- 长按启动：按住手柄超过 `LongPressMs` 才 Active；短按/移动 >8px 取消。
- 测试钩子：`Invoke-ListDragSortDrop`（begin→move→end 返回 `{From,To,Moved,Locked}`）、`Show-ListDragSortState`（返回行/占位/浮动几何）。

## 与 Qt 版差异/注意

- PS 版使用 WinForms 绝对 `Top` 排版 + 回调重建，**无自动滚动**、**无 Qt delegate 的 48 高整行边框**；占位/浮动颜色为旧版样式，可按宿主主题改。
- Qt 版（`qt/drag_sort.py`）采用“原行在树里白遮 + 真实换位 + 浮动副本”，不隐藏原行、不另插占位 item；因此没有“隐藏行恢复”问题。
- 旧 PS 版把被拖行隐藏为幽灵；Qt 草稿版已改为白遮原行，二者视觉目标一致但实现不同，迁移时不要混用状态字段。
- 旧版业务名/路径/人员注释已去掉，函数统一为 `ListDragSort` 前缀；如宿主只想要接口，可直接复用 `Initialize-* / Reset-* / Invoke-* / Show-*`。
