param(
    [Parameter(Mandatory=$true)][string]$ModelCopy,
    [Parameter(Mandatory=$true)][string]$OutPng,
    [int]$TimeoutSec = 90,
    [int]$SettleMs = 1600,
    [string]$SwExe = '',
    [switch]$CheckOnly
)
# CAD (SolidWorks) thumbnail capture script (UI route)
# 说明：部分环境 COM（GetActiveObject / New-Object）不可用（TYPE_E_ELEMENTNOTFOUND）；
# 改用 UI 路线：启动独立可见 SW 实例打开"模型副本" → 等轴测(Ctrl+7)+缩放(F) → PrintWindow(PW_RENDERFULLCONTENT)
#   优先、CopyFromScreen 兜底 → 保存 PNG → 关闭"仅自己启动的" 进程（不保存、不动其它实例/other documents）。
# 输出：日志以 [cap] 开头；最后一行 JSON {ok,method,pid,rect,bytes,elapsed_ms} 或 {ok:false,code,reason}；退出码 0/1。
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
if (-not ('SwCapWin' -as [type])) {
Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class SwCapWin {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder sb, int m);
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint f);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr p, EnumProc cb, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder sb, int m);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
  public static List<IntPtr> Wins(uint pid) {
    var l = new List<IntPtr>();
    EnumWindows((h, x) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) l.Add(h); return true; }, IntPtr.Zero);
    return l;
  }
  public static string Title(IntPtr h) { var sb = new StringBuilder(512); GetWindowText(h, sb, 512); return sb.ToString(); }
  // #28 实测：SW2024 启动时可能弹 "3DEXPERIENCE Marketplace 是否继续加载"（#32770）→ 点"否，禁用…"（安全、持久，后续不再弹）
  public static List<string> DismissDialogs(uint pid) {
    var clicked = new List<string>();
    EnumWindows((h, x) => {
      uint p; GetWindowThreadProcessId(h, out p);
      if (p == pid && IsWindowVisible(h)) {
        var cb = new StringBuilder(128); GetClassName(h, cb, 128);
        if (cb.ToString() == "#32770") {
          EnumChildWindows(h, (c, y) => {
            var sb = new StringBuilder(600); GetWindowText(c, sb, 600);
            var cc = new StringBuilder(128); GetClassName(c, cc, 128);
            string t = sb.ToString();
            if (cc.ToString().Contains("Button") && (t.StartsWith("否") || t.StartsWith("No"))) {
              SendMessage(c, 0x00F5, IntPtr.Zero, IntPtr.Zero);  // BM_CLICK
              clicked.Add(t);
              return false;
            }
            return true;
          }, IntPtr.Zero);
        }
      }
      return true;
    }, IntPtr.Zero);
    return clicked;
  }
}
"@
}
function Log($m) { Write-Output ("[cap] " + $m) }
function Emit($o) { Write-Output ($o | ConvertTo-Json -Compress) }
$sw = $null; $doc = $null; $newPid = 0; $proc = $null; $t0 = Get-Date
try {
    # #29 启动前预检：有活动 SW 主窗口（可见/最小化，MainWindowHandle != 0）→ 中断；隐藏后台实例不算
    $visSw = @(Get-Process SLDWORKS -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 })
    $visInfo = @($visSw | ForEach-Object { @{ pid = [int]$_.Id; title = [string]$_.MainWindowTitle } })
    if ($CheckOnly) {
        if ($visSw.Count -gt 0) { Emit @{ ok = $false; active = $true; code = 'E-THUMB-SW-ACTIVE'; windows = $visInfo }; exit 1 }
        Emit @{ ok = $true; active = $false; windows = @() }; exit 0
    }
    if ($visSw.Count -gt 0) { Emit @{ ok = $false; active = $true; code = 'E-THUMB-SW-ACTIVE'; reason = '检测到有活动的 SolidWorks 窗口，导入中断。请关闭 SolidWorks 后重试。'; windows = $visInfo }; exit 1 }
    if (-not (Test-Path -LiteralPath $ModelCopy)) { Emit @{ ok = $false; code = 'E-THUMB-NOTFOUND'; reason = '模型副本不存在' }; exit 1 }
    # 自动探测 SW 可执行文件（默认路径不存在时：运行中的 SW 进程路径 / COM 注册 LocalServer32）
    if (-not (Test-Path -LiteralPath $SwExe)) {
        $cands = @()
        try { $p0 = Get-Process SLDWORKS -ErrorAction SilentlyContinue | Select-Object -First 1; if ($p0 -and $p0.Path) { $cands += $p0.Path } } catch {}
        try { $ls = (Get-ItemProperty 'Registry::HKEY_CLASSES_ROOT\CLSID\{AFBEC3B2-B1A6-4908-B608-D97D2AAB5498}\LocalServer32' -ErrorAction SilentlyContinue).'(default)'; if ($ls) { $cands += ($ls.Trim('"')) } } catch {}
        foreach ($c in $cands) { if ($c -and (Test-Path -LiteralPath $c)) { $SwExe = $c; break } }
    }
    if (-not (Test-Path -LiteralPath $SwExe)) { Emit @{ ok = $false; code = 'E-THUMB-NOTREADY'; reason = "未找到 SW 可执行文件：$SwExe" }; exit 1 }
    $pids0 = @(Get-Process SLDWORKS -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
    $base = [IO.Path]::GetFileNameWithoutExtension($ModelCopy)
    Log ("launch $SwExe with copy [$base]; existing sw=" + ($pids0 -join ','))
    $proc = Start-Process -FilePath $SwExe -ArgumentList ('"' + $ModelCopy + '"') -PassThru
    # 启动等待：SW2024 冷启动可到 ~50s+；给足 timeout-15（上限 70s）；窗口标题带模型名即提前结束，否则 38s 后也接受可见主窗
    $deadline = $t0.AddSeconds([Math]::Max(20, [Math]::Min($TimeoutSec - 15, 70)))
    $best = [IntPtr]::Zero; $bestArea = 0; $bestTitle = ''
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 800
        $swNow = @(Get-Process SLDWORKS -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
        $cand = @($swNow | Where-Object { $pids0 -notcontains $_ })
        if ($cand.Count -eq 0) { continue }
        if ($newPid -eq 0) { $newPid = [int]$cand[0] }
        foreach ($p in $cand) {
            try {
                $clicked = [SwCapWin]::DismissDialogs([uint32]$p)
                if ($clicked -and $clicked.Count -gt 0) { Log ("dismissed SW dialog: " + ($clicked -join ' | ')) }
            } catch {}
            $wins = [SwCapWin]::Wins([uint32]$p)
            foreach ($h in $wins) {
                $r = New-Object SwCapWin+RECT
                if ([SwCapWin]::GetWindowRect($h, [ref]$r)) {
                    $w = $r.Right - $r.Left; $ht = $r.Bottom - $r.Top; $a = $w * $ht
                    $t = [SwCapWin]::Title($h)
                    if ($a -gt $bestArea -and $w -gt 400 -and $ht -gt 300 -and $t -like '*SOLIDWORKS*') { $bestArea = $a; $best = $h; $bestTitle = $t }
                }
            }
        }
        if ($best -ne [IntPtr]::Zero) {
            if ($bestTitle -like ('*' + $base + '*')) { break }
            if (((Get-Date) - $t0).TotalSeconds -ge 38) { break }
        }
    }
    if ($newPid -eq 0) { Emit @{ ok = $false; code = 'E-THUMB-BUSY'; reason = '未检测到新启动的 SW 实例（可能被已有实例接管；为避免干扰caller已停止）' }; exit 1 }
    if ($best -eq [IntPtr]::Zero) { Emit @{ ok = $false; code = 'E-THUMB-TIMEOUT'; reason = '等待 SW 可见窗口超时（启动慢/弹窗/许可？）' }; exit 1 }
    Log ("window hwnd=$best pid=$newPid title=$bestTitle")
    if ([SwCapWin]::IsIconic($best)) { [SwCapWin]::ShowWindow($best, 9) | Out-Null }
    [SwCapWin]::ShowWindow($best, 9) | Out-Null
    [SwCapWin]::SetForegroundWindow($best) | Out-Null
    Start-Sleep -Milliseconds 900
    # 等轴测 + ZoomToFit（SW 快捷键：Ctrl+7 / F）
    try { [System.Windows.Forms.SendKeys]::SendWait('^7'); Start-Sleep -Milliseconds 1400 } catch { Log ("keys ^7 warn: " + $_.Exception.Message) }
    try { [System.Windows.Forms.SendKeys]::SendWait('f'); Start-Sleep -Milliseconds 2200 } catch { Log ("keys f warn: " + $_.Exception.Message) }
    Start-Sleep -Milliseconds ([Math]::Max(400, $SettleMs))
    $cr = New-Object SwCapWin+RECT; $pt = New-Object SwCapWin+POINT
    [SwCapWin]::GetClientRect($best, [ref]$cr) | Out-Null
    [SwCapWin]::ClientToScreen($best, [ref]$pt) | Out-Null
    $cw = $cr.Right - $cr.Left; $ch = $cr.Bottom - $cr.Top
    if ($cw -lt 400 -or $ch -lt 300) { Emit @{ ok = $false; code = 'E-THUMB-CAPTURE'; reason = "SW 客户区过小(${cw}x${ch})" }; exit 1 }
    Log ("client at $($pt.X),$($pt.Y) size ${cw}x${ch}")
    # 1) PrintWindow(PW_RENDERFULLCONTENT=2) 优先
    $pwBmp = New-Object System.Drawing.Bitmap $cw, $ch
    $g = [System.Drawing.Graphics]::FromImage($pwBmp); $hdc = $g.GetHdc()
    $pwOk = $false
    try { $pwOk = [SwCapWin]::PrintWindow($best, $hdc, 2) } catch { Log ("PrintWindow warn: " + $_.Exception.Message) }
    $g.ReleaseHdc($hdc); $g.Dispose()
    # 采样判断是否空白/纯色（>8% 采样点与角点差异明显 → 认为有内容）
    $uniq = 0; $bg = $pwBmp.GetPixel(4, 4); $tot = 0
    for ($yy = 20; $yy -lt ($ch - 20); $yy += 40) {
        for ($xx = 20; $xx -lt ($cw - 20); $xx += 40) {
            $tot++
            $c = $pwBmp.GetPixel($xx, $yy)
            if ([Math]::Abs($c.R - $bg.R) + [Math]::Abs($c.G - $bg.G) + [Math]::Abs($c.B - $bg.B) -gt 24) { $uniq++ }
        }
    }
    $pwContent = ($tot -gt 0) -and (($uniq / $tot) -gt 0.08)
    Log ("printwin ok=$pwOk content=$pwContent uniq=$uniq/$tot bg=$($bg.R),$($bg.G),$($bg.B)")
    $method = 'PrintWindow'
    if ($pwOk -and $pwContent) {
        $pwBmp.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png)
    } else {
        # 2) CopyFromScreen 兜底（需窗口前台、不被遮挡）
        $pwBmp.Dispose()
        $bmp2 = New-Object System.Drawing.Bitmap $cw, $ch
        $g2 = [System.Drawing.Graphics]::FromImage($bmp2)
        $g2.CopyFromScreen($pt.X, $pt.Y, 0, 0, (New-Object System.Drawing.Size $cw, $ch))
        $g2.Dispose()
        $bmp2.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png); $bmp2.Dispose()
        $method = 'CopyFromScreen'
    }
    $pwBmp.Dispose()
    $bytes = (Get-Item -LiteralPath $OutPng).Length
    if ($bytes -le 0) { Emit @{ ok = $false; code = 'E-THUMB-CAPTURE'; reason = '截屏文件为空' }; exit 1 }
    Log ("saved $OutPng bytes=$bytes method=$method")
    $elapsed = [int]((Get-Date) - $t0).TotalMilliseconds
    Emit @{ ok = $true; method = $method; pid = $newPid; title = $bestTitle; rect = @{ x = $pt.X; y = $pt.Y; w = $cw; h = $ch }; bytes = $bytes; elapsed_ms = $elapsed }
    exit 0
} catch {
    Emit @{ ok = $false; code = 'E-THUMB-CAPTURE'; reason = ($_.Exception.GetType().Name + ': ' + $_.Exception.Message) }
    exit 1
} finally {
    # 只关闭本次启动的 SW 进程；不保存；绝不动其它 SW 实例/other documents
    try {
        if ($newPid -ne 0) {
            $p2 = Get-Process -Id $newPid -ErrorAction SilentlyContinue
            if ($p2) {
                try { $p2.CloseMainWindow() | Out-Null } catch {}
                for ($i = 0; $i -lt 16; $i++) {
                    Start-Sleep -Milliseconds 500
                    if (-not (Get-Process -Id $newPid -ErrorAction SilentlyContinue)) { break }
                }
                if (Get-Process -Id $newPid -ErrorAction SilentlyContinue) {
                    try { Stop-Process -Id $newPid -Force } catch {}
                    Log ("force-closed own SW pid=$newPid (copy unmodified)")
                } else { Log ("closed own SW pid=$newPid") }
            }
        }
    } catch { Log ("cleanup warn: " + $_.Exception.Message) }
}
