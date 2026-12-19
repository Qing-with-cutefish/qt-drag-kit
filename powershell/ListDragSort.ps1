#requires -Version 5.1
<#
  ListDragSort.ps1 —— 通用列表拖动排序模块
  =============================================================================
  接口：由宿主通过 Initialize/Invoke 钩子调用；参数含义见下方 param()。
  dot-source 本文件后调用接口；不依赖外部程序/网络。

  行为约定：
    ①只拖父项：Rows[from].Parent 非空 → 按下无反应
    ②拖动开始隐藏所有子行；松手/取消恢复
    ③占位槽（Tag LDragGap，默认高=GapHeight）：随目标槽移动，父行按槽位让位
    ④落点用槽位置；⑤空操作不回调；⑥行面板与所有子控件（含手柄 Label）按下都能起拖

  导出：Initialize-ListDragSort / Reset-ListDragSort / Show-ListDragSortState / Invoke-ListDragSortDrop
#>
[CmdletBinding()]
param()

$script:ListDragSort = @{
    List = $null; RowsProvider = $null; OnReorder = $null
    RowHeight = 44; HandleWidth = 32; GapHeight = 44; IndentPx = 20; Spacing = 11; IsLocked = $null; Enabled = $null; LongPressMs = 100
    Active = $false; From = -1; StartY = 0; Slot = 0; Pending = $false; PressFrom = -1; PressX = 0; PressY = 0; Timer = $null
    BaseTops = @{}; Gap = $null; ChildrenHidden = $false; Ghost = $null
}

function Get-ListDragSortRows {
    param($List)
    $acc = New-Object System.Collections.ArrayList
    if ($null -eq $List) { return @() }
    foreach ($c in @($List.Controls)) {
        $tg = [string]$c.Tag
        if ($tg -match '^LDragRow:(\d+)$') { [void]$acc.Add([pscustomobject]@{ Index = [int]$Matches[1]; Ctl = $c }) }
    }
    return @($acc | Sort-Object Index)
}

function Get-ListDragSortData {
    $rp = $script:ListDragSort.RowsProvider
    if ($null -eq $rp) { return @() }
    try { return @(& $rp) } catch { return @() }
}

function Get-ListDragSortRowOf {
    param($Ctl)
    $p = $Ctl
    $guard = 0
    while ($null -ne $p -and $guard -lt 8) {
        $tg = [string]$p.Tag
        if ($tg -match '^LDragRow:(\d+)$') { return @{ Index = [int]$Matches[1]; Ctl = $p } }
        $p = $p.Parent; $guard++
    }
    return $null
}

function Get-ListDragSortRowPoint {
    <# 子控件鼠标坐标 → 相对行控件的 @{X；Y} 与相对 List 的绝对 Y #>
    param($RowCtl, $SrcCtl, [int]$Ex, [int]$Ey, $List)
    $x = $Ex; $y = $Ey; $p = $SrcCtl
    while ($null -ne $p -and $p -ne $RowCtl -and $p -ne $List) {
        $x += [int]$p.Left; $y += [int]$p.Top
        $p = $p.Parent
    }
    $absY = $y
    $p = $RowCtl
    while ($null -ne $p -and $p -ne $List) { $absY += [int]$p.Top; $p = $p.Parent }
    return @{ X = [int]$x; Y = [int]$absY }
}

function Test-ListDragSortLocked {
    $f = $script:ListDragSort.IsLocked
    if ($null -eq $f) { return $false }
    try { return [bool](& $f) } catch { return $false }
}

function Get-ListDragSortParents {
    <# 父项下标（Parent 为空 且 非 DragHidden）按数据顺序；隐藏行不算父项，避免给无控件行留空槽 #>
    param([object[]]$Data)
    $acc = New-Object System.Collections.ArrayList
    for ($i = 0; $i -lt @($Data).Count; $i++) {
        $p = ''; try { $p = [string]$Data[$i].Parent } catch { }
        $hid = $false; try { if ($Data[$i].PSObject.Properties['DragHidden']) { $hid = [bool]$Data[$i].DragHidden } } catch { }
        if ((-not $p) -and (-not $hid)) { [void]$acc.Add($i) }
    }
    return @($acc)
}

function Get-ListDragSortBaseTop {
    $d = $script:ListDragSort
    $tops = @($d.BaseTops.Values | ForEach-Object { [int]$_ })
    if (@($tops).Count -eq 0) { return 22 }
    return [int](($tops | Measure-Object -Minimum).Minimum)
}


function Set-ListDragSortLayout {
    <# 拖动模式行距 = 行高 + 间距；本体隐藏为幽灵；占位栏在 slot；整格交换，其余栏不动 #>
    param([int]$Slot, [int]$Dy, [int]$MouseY = -1)
    $d = $script:ListDragSort
    $rows = @(Get-ListDragSortRows -List $d.List)
    $data = @(Get-ListDragSortData)
    $rowH = [int]$d.RowHeight; $sp = [int]$d.Spacing; $gapH = [int]$d.GapHeight
    $base = Get-ListDragSortBaseTop
    $parents = @(Get-ListDragSortParents -Data $data)
    foreach ($r in $rows) {
        $par = ''; try { $par = [string]$data[[int]$r.Index].Parent } catch { }
        if ($par) { $r.Ctl.Visible = $false } else { $r.Ctl.Visible = $true }
    }
    $d.ChildrenHidden = $true
    $body = $null
    foreach ($r in $rows) { if ([int]$r.Index -eq [int]$d.From) { $body = $r.Ctl; break } }
    if ($null -ne $body) { $body.Visible = $false }
    $gap = $d.Gap
    if ($null -eq $gap) {
        $g = New-Object System.Windows.Forms.Panel
        $g.Tag = 'LDragGap'; $g.Width = 600; $g.Height = $gapH
        $g.BackColor = [System.Drawing.Color]::FromArgb(232, 240, 254)
        [void]$d.List.Controls.Add($g)
        try { $g.BringToFront() } catch { }
        $d.Gap = $g; $gap = $g
    }
    $gap.Visible = $true; $gap.Height = $gapH
    $others = @($parents | Where-Object { [int]$_ -ne [int]$d.From })
    $t = 0; $top = $base
    $nOthers = @($others).Count
    for ($k = 0; $k -le $nOthers; $k++) {
        if ($k -eq $Slot) {
            $gap.Top = [int]$top; $t++ ; $top += ($rowH + $sp)
            continue
        }
        $idxP = -1
        if ($k -lt $Slot) { $idxP = $k } elseif ($k -gt $Slot) { $idxP = $k - 1 }
        if ($idxP -lt 0 -or $idxP -ge $nOthers) { continue }
        $pi = [int]$others[$idxP]
        $r = @($rows | Where-Object { [int]$_.Index -eq $pi })[0]
        if ($null -ne $r) { $r.Ctl.Top = [int]$top }
        $top += ($rowH + $sp)
    }
    $nAllP = @($parents).Count; $contentH = [int]($base + ($nAllP * $rowH) + ([Math]::Max(0, ($nAllP - 1)) * $sp) + 20)
    try { $d.List.PerformLayout() } catch { }
}



function Get-ListDragSortSlotAt {
    <# 单调边界计数——slot = 已越过的栏顶边界数（base+k×pitch）；无回弹、上下对称 #>
    param([int]$Y, [object[]]$Data, [int]$From, [int]$Current = 0)
    $d = $script:ListDragSort
    $rowH = [int]$d.RowHeight; $sp = [int]$d.Spacing
    $base = Get-ListDragSortBaseTop
    $parents = @(Get-ListDragSortParents -Data $Data)
    $n = @($parents).Count
    if ($n -le 0) { return 0 }
    $pitch = $rowH + $sp
    $slot = 0
    for ($k = 1; $k -lt $n; $k++) {
        $edge = $base + ($k * $pitch)
        if ($Y -gt $edge) { $slot = $k } else { break }
    }
    return [int]$slot
}



function Invoke-ListDragSortBegin {
    param($List, [string]$RowTag, [int]$Y, [int]$X = -1)
    if (Test-ListDragSortLocked) { return $false }
    if (-not (Test-ListDragSortEnabled)) { return $false }
    $d = $script:ListDragSort
    if ($null -eq $d.List) { $d.List = $List }
    if ($RowTag -notmatch '^LDragRow:(\d+)$') { return $false }
    $idx = [int]$Matches[1]
    if ($X -ge 0 -and $X -gt [int]$d.HandleWidth) { return $false }
    $data = @(Get-ListDragSortData)
    $par = ''; try { $par = [string]$data[$idx].Parent } catch { }
    if ($par) { return $false }
    $d.Active = $true; $d.From = $idx; $d.StartY = $Y
    $parents = @(Get-ListDragSortParents -Data $data)
    $d.Slot = [Math]::Max(0, [array]::IndexOf($parents, $idx))
    $d.OrigTops = @{}
    foreach ($r in @(Get-ListDragSortRows -List $d.List)) { $d.OrigTops[[int]$r.Index] = [int]$r.Ctl.Top }
    $g = $d.Ghost
    if ($null -eq $g) {
        $g = New-Object System.Windows.Forms.Panel
        $g.Tag = 'LDragGhost'; $g.Width = 600; $g.Height = 44
        $g.BackColor = [System.Drawing.Color]::FromArgb(219, 234, 254)
        try { $g.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle } catch { }
        [void]$d.List.Controls.Add($g)
        try { $g.BringToFront() } catch { }
        $d.Ghost = $g
    }
    try {
        foreach ($ch in @($g.Controls)) { $g.Controls.Remove($ch); $ch.Dispose() }
        $nm = ''; try { $nm = [string]$data[$idx].Name } catch { }
        $gl = New-Object System.Windows.Forms.Label
        $gl.Text = '⋮⋮  ' + $nm
        $gl.Left = 8; $gl.Top = 10; $gl.Width = 520; $gl.Height = 22
        $gl.Font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10)
        $gl.ForeColor = [System.Drawing.Color]::FromArgb(24, 90, 180)
        $gl.BackColor = [System.Drawing.Color]::Transparent
        [void]$g.Controls.Add($gl)
    } catch { }
    $g.Visible = $true; $g.Top = [int]($Y - 22)
    Set-ListDragSortLayout -Slot $d.Slot -Dy 0 -MouseY $Y
    return $true
}



function Invoke-ListDragSortMove {
    param($List, [int]$Y)
    $d = $script:ListDragSort
    if (-not $d.Active) { return $false }
    if ($null -eq $d.List) { $d.List = $List }
    $data = @(Get-ListDragSortData)
    $slot = Get-ListDragSortSlotAt -Y $Y -Data $data -From $d.From -Current $d.Slot
    $d.Slot = $slot
    Set-ListDragSortLayout -Slot $slot -Dy ($Y - $d.StartY) -MouseY $Y
    if ($null -ne $d.Ghost) { $d.Ghost.Top = [int]($Y - 22); $d.Ghost.Visible = $true; try { $d.Ghost.BringToFront() } catch { } }
    return $true
}



function Restore-ListDragSortRows {
    $d = $script:ListDragSort
    foreach ($r in @(Get-ListDragSortRows -List $d.List)) {
        $r.Ctl.Visible = $true
        try { $r.Ctl.Height = [int]$d.RowHeight } catch { }
        try { $r.Ctl.BackColor = [System.Drawing.Color]::White } catch { }
        if ($d.BaseTops.ContainsKey([int]$r.Index)) { $r.Ctl.Top = [int]$d.BaseTops[[int]$r.Index] }
    }
    if ($null -ne $d.Ghost) { try { $d.List.Controls.Remove($d.Ghost); $d.Ghost.Dispose() } catch { }; $d.Ghost = $null }
    if ($null -ne $d.Gap) { try { $d.List.Controls.Remove($d.Gap); $d.Gap.Dispose() } catch { }; $d.Gap = $null }
    $d.ChildrenHidden = $false
    try { $d.List.PerformLayout() } catch { }
}



function Invoke-ListDragSortEnd {
    <# 先复位拖动态并清幽灵/占位，再回调 OnReorder（回调会重建内容）；重建后不得再用旧 BaseTops 摆位 #>
    param($List, [int]$Y)
    $d = $script:ListDragSort
    if (-not $d.Active) { return $false }
    $inside = ($Y -ge 0) -and ($Y -le [int]$d.List.ClientSize.Height)
    $from = $d.From; $to = $d.Slot
    if ($Y -ge 0) { try { $to = [int](Get-ListDragSortSlotAt -Y $Y -Data (Get-ListDragSortData) -From $d.From -Current 0) } catch { } }   # 按松手位置重算落位（无 Move 也能落）
    $parents = @(Get-ListDragSortParents -Data (Get-ListDragSortData))
    $fromSlot = [array]::IndexOf($parents, $from)
    $doMove = $inside -and ($to -ne $fromSlot)
    $d.Active = $false; $d.From = -1; $d.Pending = $false
    if ($null -ne $d.Timer) { try { $d.Timer.Stop() } catch { } }
    if ($null -ne $d.Ghost) { try { $d.List.Controls.Remove($d.Ghost); $d.Ghost.Dispose() } catch { }; $d.Ghost = $null }
    if ($null -ne $d.Gap) { try { $d.List.Controls.Remove($d.Gap); $d.Gap.Dispose() } catch { }; $d.Gap = $null }
    $d.ChildrenHidden = $false
    $moved = $false
    if ($doMove) { try { $null = & $d.OnReorder $from $to; $moved = $true } catch { } }
    else {
        foreach ($r in @(Get-ListDragSortRows -List $d.List)) { $r.Ctl.Visible = $true; if ($d.BaseTops.ContainsKey([int]$r.Index)) { $r.Ctl.Top = [int]$d.BaseTops[[int]$r.Index] } }
        try { $d.List.PerformLayout() } catch { }
    }
    $d.OrigTops = @{}
    $d.Slot = 0
    return $moved
}



function Test-ListDragSortEnabled {
    $f = $script:ListDragSort.Enabled
    if ($null -eq $f) { return $true }
    try { return [bool](& $f) } catch { return $true }
}

function Stop-ListDragSortPending {
    $d = $script:ListDragSort
    $d.Pending = $false; $d.PressFrom = -1
    if ($null -ne $d.Timer) { try { $d.Timer.Stop() } catch { } }
    return $true
}

function Start-ListDragSortPending {
    <# 长按启动——按住手柄 LongPressMs 不松手才进入 Active；短按/移动>8px 取消 #>
    param($List, [string]$RowTag, [int]$Y, [int]$X = -1)
    if (Test-ListDragSortLocked) { return $false }
    if (-not (Test-ListDragSortEnabled)) { return $false }
    $d = $script:ListDragSort
    if ($null -eq $d.List) { $d.List = $List }
    if ($RowTag -notmatch '^LDragRow:(\d+)$') { return $false }
    $idx = [int]$Matches[1]
    if ($X -ge 0 -and $X -gt [int]$d.HandleWidth) { return $false }
    $data = @(Get-ListDragSortData)
    $par = '' ; try { $par = [string]$data[$idx].Parent } catch { }
    if ($par) { return $false }
    $d.Pending = $true; $d.PressFrom = $idx; $d.PressX = $X; $d.PressY = $Y; $d.StartY = $Y
    if ($null -ne $d.Timer) { try { $d.Timer.Stop() } catch { } }
    if ([int]$d.LongPressMs -le 0) { $d.Pending = $false; return (Invoke-ListDragSortBegin -List $List -RowTag $RowTag -Y $Y -X $X) }
    $tm = New-Object System.Windows.Forms.Timer
    $tm.Interval = [int]$d.LongPressMs
    $tm.Add_Tick({
            try {
                $dd = $script:ListDragSort
                if (-not $dd.Pending) { return }
                $dd.Pending = $false
                if ($null -ne $dd.Timer) { try { $dd.Timer.Stop() } catch { } }
                $null = Invoke-ListDragSortBegin -List $dd.List -RowTag ('LDragRow:' + $dd.PressFrom) -Y $dd.PressY -X $dd.PressX
            } catch { }
        })
    $d.Timer = $tm
    $tm.Start()
    return $true
}

function Reset-ListDragSort {
    $d = $script:ListDragSort
    [void](Stop-ListDragSortPending)
    if ($null -ne $d.Timer) { try { $d.Timer.Dispose() } catch { }; $d.Timer = $null }
    if ($null -ne $d.List) { try { Restore-ListDragSortRows } catch { } }
    $d.Active = $false; $d.From = -1; $d.OrigTops = @{}
    return [pscustomobject]@{ Ok = $true }
}

function Initialize-ListDragSort {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]$List,
        [Parameter(Mandatory = $true)][scriptblock]$RowsProvider,
        [Parameter(Mandatory = $true)][scriptblock]$OnReorder,
        [int]$RowHeight = 44,
        [scriptblock]$IsLocked = $null,
        [int]$IndentPx = 20,
        [int]$HandleWidth = 32,
        [int]$GapHeight = 44,
        [int]$Spacing = 11,
        [scriptblock]$Enabled = $null,
        [int]$LongPressMs = 100
    )
    $d = $script:ListDragSort
        $d.BaseTops = @{}   # 初始化前清旧基线，避免 Reset 用旧 BaseTops 覆盖新渲染行位（退出后行叠/错位根因）
    [void](Reset-ListDragSort)
    $d.List = $List; $d.RowsProvider = $RowsProvider; $d.OnReorder = $OnReorder
    $d.RowHeight = $RowHeight; $d.IsLocked = $IsLocked; $d.IndentPx = $IndentPx
    $d.HandleWidth = $HandleWidth; $d.GapHeight = $GapHeight; $d.Spacing = $Spacing; $d.Enabled = $Enabled; $d.LongPressMs = $LongPressMs
    $rows = @(Get-ListDragSortRows -List $List)
        $d.BaseTops = @{}
        foreach ($r in $rows) { $d.BaseTops[[int]$r.Index] = [int]$r.Ctl.Top }
    $n = 0
    foreach ($r in $rows) {
        $targets = New-Object System.Collections.ArrayList
        [void]$targets.Add($r.Ctl)
        $stack = New-Object System.Collections.Stack
        $stack.Push($r.Ctl)
        while ($stack.Count -gt 0) {
            $node = $stack.Pop()
            foreach ($ch in @($node.Controls)) { [void]$targets.Add($ch); $stack.Push($ch) }
        }
        foreach ($tg0 in $targets) {
            $tg0.Add_MouseDown({
                    param($s0, $e0)
                    try {
                        $d0 = $script:ListDragSort
                        $r0 = Get-ListDragSortRowOf -Ctl $s0
                        if ($null -ne $r0) {
                            $pt = Get-ListDragSortRowPoint -RowCtl $r0.Ctl -SrcCtl $s0 -Ex ([int]$e0.X) -Ey ([int]$e0.Y) -List $d0.List
                            $null = Start-ListDragSortPending -List $d0.List -RowTag ('LDragRow:' + $r0.Index) -Y ([int]$pt.Y) -X ([int]$pt.X)
                        }
                    } catch { }
                })
            $tg0.Add_MouseMove({
                    param($s0, $e0)
                    try {
                        $d1 = $script:ListDragSort
                        if ($d1.Pending) {
                            $r1p = Get-ListDragSortRowOf -Ctl $s0
                            if ($null -ne $r1p) { $ptp = Get-ListDragSortRowPoint -RowCtl $r1p.Ctl -SrcCtl $s0 -Ex ([int]$e0.X) -Ey ([int]$e0.Y) -List $d1.List; if ([Math]::Abs([int]$ptp.Y - [int]$d1.PressY) -gt 8) { [void](Stop-ListDragSortPending) } }
                            return
                        }
                        if (-not $d1.Active) { return }
                        $r1 = Get-ListDragSortRowOf -Ctl $s0
                        if ($null -ne $r1) {
                            $pt1 = Get-ListDragSortRowPoint -RowCtl $r1.Ctl -SrcCtl $s0 -Ex ([int]$e0.X) -Ey ([int]$e0.Y) -List $d1.List
                            $null = Invoke-ListDragSortMove -List $d1.List -Y ([int]$pt1.Y)
                        }
                    } catch { }
                })
            $tg0.Add_MouseUp({
                    param($s0, $e0)
                    try {
                        $d2 = $script:ListDragSort
                        if ($d2.Pending) { [void](Stop-ListDragSortPending); return }
                        if (-not $d2.Active) { return }
                        $r2 = Get-ListDragSortRowOf -Ctl $s0
                        if ($null -ne $r2) {
                            $pt2 = Get-ListDragSortRowPoint -RowCtl $r2.Ctl -SrcCtl $s0 -Ex ([int]$e0.X) -Ey ([int]$e0.Y) -List $d2.List
                            $null = Invoke-ListDragSortEnd -List $d2.List -Y ([int]$pt2.Y)
                        }
                    } catch { }
                })
        }
        $n++
    }
    return [pscustomobject]@{ Ok = $true; Rows = $n }
}

function Invoke-ListDragSortDrop {
    <# 测试钩子：begin→move→end；返回 @{From;To;Moved;Locked} #>
    param($List, [int]$Y, [int]$StartFrom = 0, [int]$StartX = 10)
    $d = $script:ListDragSort
    if ($null -eq $d.List) { $d.List = $List }
    $locked = Test-ListDragSortLocked
    if ($locked) { return [pscustomobject]@{ From = $StartFrom; To = -1; Moved = $false; Locked = $true } }
    $rows = @(Get-ListDragSortRows -List $d.List)
    $row = @($rows | Where-Object { [int]$_.Index -eq $StartFrom })
    $startY = 22; if (@($row).Count -gt 0) { $startY = [int]$row[0].Ctl.Top + 22 }
    $began = Invoke-ListDragSortBegin -List $List -RowTag ('LDragRow:' + $StartFrom) -Y $startY -X $StartX
    if (-not $began) { return [pscustomobject]@{ From = $StartFrom; To = -1; Moved = $false; Locked = $false } }
    $null = Invoke-ListDragSortMove -List $List -Y $Y
    $to = $d.Slot
    $moved = Invoke-ListDragSortEnd -List $List -Y $Y
    return [pscustomobject]@{ From = $StartFrom; To = $to; Moved = $moved; Locked = $false }
}

function Show-ListDragSortState {
    <# 只读测试钩子：本体隐藏 + 幽灵(跟手) + 蓝占位栏高44 在 slot；返回 rows + gap(-1) + ghost(-2) #>
    param($List, [int]$From = 0, [int]$Target = 0, [int]$Y = -1)
    $d = $script:ListDragSort
    if ($null -ne $List) { $d.List = $List }
    if ($null -eq $d.List) { return @() }
    $d.OrigTops = @{}
    foreach ($r in @(Get-ListDragSortRows -List $d.List)) { $d.OrigTops[[int]$r.Index] = [int]$r.Ctl.Top }
    $d.From = $From
    if ($null -eq $d.Ghost) {
        $g = New-Object System.Windows.Forms.Panel
        $g.Tag = 'LDragGhost'; $g.Width = 600; $g.Height = 44
        $g.BackColor = [System.Drawing.Color]::FromArgb(219, 234, 254)
        [void]$d.List.Controls.Add($g); $d.Ghost = $g
    }
    Set-ListDragSortLayout -Slot $Target -Dy 0 -MouseY $Y
    $d.Ghost.Visible = $true; if ($Y -ge 0) { $d.Ghost.Top = [int]($Y - 22) }
    $res = @()
    foreach ($r in @(Get-ListDragSortRows -List $d.List)) {
        $res += [pscustomobject]@{ Index = [int]$r.Index; Top = [int]$r.Ctl.Top; Height = [int]$r.Ctl.Height; Visible = [bool]$r.Ctl.Visible }
    }
    if ($null -ne $d.Gap) { $res += [pscustomobject]@{ Index = -1; Top = [int]$d.Gap.Top; Height = [int]$d.Gap.Height; Visible = [bool]$d.Gap.Visible; GapColor = $d.Gap.BackColor.ToArgb() } }
    $res += [pscustomobject]@{ Index = -2; Top = [int]$d.Ghost.Top; Height = 44; Visible = [bool]$d.Ghost.Visible }
    return $res
}
