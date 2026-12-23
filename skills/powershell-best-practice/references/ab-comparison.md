# PowerShell 好/坏写法对照

每条只讲一个具体事项：反例代码、正例代码、一句理由。按主题分组。全部示例以 Windows PowerShell 5.1 与 PowerShell 7.x 为准。

## A. 结构与文件头

### 1. `#Requires` 放文件最前

反例：

```powershell
Set-StrictMode -Version Latest
#Requires -Version 7.4
```

正例：

```powershell
#Requires -Version 7.4
Set-StrictMode -Version Latest
```

说明：`#Requires` 是加载门禁，放最前才能在执行任何语句之前拦住不满足的环境。

### 2. `#Requires -Modules` 不指向脚本自装的模块

反例：

```powershell
#Requires -Modules powershell-yaml
if (-not (Get-Module -ListAvailable powershell-yaml)) { Install-Module powershell-yaml -Scope CurrentUser }
```

正例：

```powershell
if (-not (Get-Module -ListAvailable powershell-yaml)) { Install-Module powershell-yaml -Scope CurrentUser }
Import-Module powershell-yaml
```

说明：`#Requires -Modules` 在第一行代码之前失败。脚本自己安装模块的逻辑永远执行不到。

### 3. 函数带注释帮助块

反例：

```powershell
function Remove-OldLog {
    param([int]$Days = 90)
    Get-ChildItem *.log | Where-Object LastWriteTime -lt (Get-Date).AddDays(-$Days) | Remove-Item
}
```

正例：

```powershell
function Remove-OldLog {
    <#
    .SYNOPSIS
    删除指定天数之前的日志文件。
    .EXAMPLE
    Remove-OldLog -Days 30
    #>
    param([int]$Days = 90)
    Get-ChildItem *.log | Where-Object LastWriteTime -lt (Get-Date).AddDays(-$Days) | Remove-Item
}
```

说明：`Get-Help` 与参数 Tab 补全都依赖注释帮助。`.SYNOPSIS` 与 `.EXAMPLE` 是最低配置。

### 4. 高级函数声明 `[CmdletBinding()]`

反例：

```powershell
function Get-ServerInfo ($ComputerName) {
    Test-Connection $ComputerName -Count 1
}
```

正例：

```powershell
function Get-ServerInfo {
    [CmdletBinding()]
    param([string]$ComputerName)
    Test-Connection $ComputerName -Count 1
}
```

说明：`CmdletBinding` 让函数自动获得 `-Verbose`、`-WhatIf` 等公共参数。行为与编译 cmdlet 一致。

### 5. `param` 在 `begin/process/end` 之前

反例：

```powershell
function Read-Config {
    process {
        param([string]$Path)
        Get-Content $Path
    }
}
```

正例：

```powershell
function Read-Config {
    param([string]$Path)
    process {
        Get-Content $Path
    }
}
```

说明：`param` 必须在块之前。块顺序按执行流排：`param` → `begin` → `process` → `end`。

## B. 命名

### 6. 动词取自 `Get-Verb` 清单

反例：

```powershell
function Backup-Database { ... }
```

正例：

```powershell
function Save-DatabaseBackup { ... }
```

说明：`Backup` 不在批准清单里。未批准动词在模块导入时告警并损害可发现性。

### 7. 名词用单数

反例：

```powershell
function Get-DiskInfos { ... }
```

正例：

```powershell
function Get-DiskInfo { ... }
```

说明：PSScriptAnalyzer 的 `UseSingularNouns` 规则要求单数名词。`Get-DiskInfo` 返回集合是 PowerShell 惯例。

### 8. 全名调用，不用别名

反例：

```powershell
gci -Recurse -Filter *.log | gc
```

正例：

```powershell
Get-ChildItem -Recurse -Filter *.log | Get-Content
```

说明：别名降低可读性，在受限语言模式下可能不可用。

### 9. 参数名对齐内置 cmdlet

反例：

```powershell
function Test-Server { param([string]$HostName) }
```

正例：

```powershell
function Test-Server { param([string]$ComputerName) }
```

说明：39 个内置命令用 `ComputerName`，没有用 `HostName` 的。一致命名让函数可被预期。

## C. 参数

### 10. 验证属性替代函数体内 `if`

反例：

```powershell
function Remove-OldLog {
    param([int]$Days = 90)
    if ($Days -lt 1) { throw 'Days must be positive' }
    ...
}
```

正例：

```powershell
function Remove-OldLog {
    param([ValidateRange(1, 3650)][int]$Days = 90)
    ...
}
```

说明：属性验证在函数体执行之前拦截，杜绝"副作用先于检查"。

### 11. 属性顺序：验证属性 → 类型 → 变量名

反例：

```powershell
param([string][ValidateNotNullOrEmpty()]$ReportName)
```

正例：

```powershell
param([ValidateNotNullOrEmpty()][string]$ReportName)
```

说明：验证属性写在类型之后会校验类型转换前的值，导致意外失败。

### 12. `[switch]` 不默认 `$true`

反例：

```powershell
param([switch]$Force = $true)
```

正例：

```powershell
param([switch]$Force)
```

说明：开关省略即为 `$false`。默认 `$true` 让"不指定"失去意义。

### 13. 破坏性函数声明 `SupportsShouldProcess`

反例：

```powershell
function Remove-TempFolder {
    param([string]$Path)
    Remove-Item $Path -Recurse -Force
}
```

正例：

```powershell
function Remove-TempFolder {
    [CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
    param([string]$Path)
    if ($PSCmdlet.ShouldProcess($Path, 'Delete folder')) {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}
```

说明：`ShouldProcess` 让调用方可用 `-WhatIf` 与 `-Confirm`。破坏性操作由此获得统一确认。

## D. 错误处理

### 14. 可能失败的 cmdlet 带 `-ErrorAction Stop`

反例：

```powershell
Copy-Item a.txt b.txt
Remove-Item a.txt
```

正例：

```powershell
try {
    Copy-Item a.txt b.txt -ErrorAction Stop
    Remove-Item a.txt
}
catch {
    Write-Error $_
    exit 1
}
```

说明：默认 `Continue` 让复制失败后继续删除源文件。`Stop` 才能被 `catch` 捕获。

### 15. 原生命令检查 `$LASTEXITCODE`

反例：

```powershell
git status
Write-Output 'git finished'
```

正例：

```powershell
git status
if ($LASTEXITCODE -ne 0) { Write-Error "git failed with exit code $LASTEXITCODE"; exit $LASTEXITCODE }
```

说明：原生命令的成败只在 `$LASTEXITCODE`。cmdlet 错误流对它无效。

### 16. 禁用 `$?` 判断错误

反例：

```powershell
Get-Content missing.json
if (-not $?) { Write-Error 'read failed' }
```

正例：

```powershell
try { Get-Content missing.json -ErrorAction Stop }
catch { Write-Error "read failed: $_" }
```

说明：`$?` 只反映上一命令是否自认成功。它无细节，且易被中间命令覆盖。

### 17. `catch` 内先保存 `$_`

反例：

```powershell
catch {
    Write-Log 'failed'
    Write-Error $_
}
```

正例：

```powershell
catch {
    $err = $_
    Write-Log 'failed'
    Write-Error $err
}
```

说明：`catch` 内的后续命令会覆盖 `$_`。先保存原始错误再做事。

### 18. 禁止空 `catch`

反例：

```powershell
try { Stop-Service Spooler -ErrorAction Stop } catch { }
```

正例：

```powershell
try { Stop-Service Spooler -ErrorAction Stop }
catch { Write-Error "stop failed: $_"; exit 1 }
```

说明：空 `catch` 把失败变成静默继续，问题在下游才暴露。

### 19. 新建与写入做幂等 guard

反例：

```powershell
New-Item C:\Temp -ItemType Directory
```

正例：

```powershell
if (-not (Test-Path -LiteralPath C:\Temp)) { New-Item C:\Temp -ItemType Directory | Out-Null }
```

说明：重跑脚本达到同一状态。目录已存在时不再报错。

## E. 输出

### 20. 结果放管道对象

反例：

```powershell
Write-Host "user: $($u.Name), id: $($u.Id)"
```

正例：

```powershell
$u | Select-Object Name, Id
```

说明：对象输出可继续过滤与格式化。`Write-Host` 只进控制台、不可管道。

### 21. 诊断细节用 `Write-Verbose`

反例：

```powershell
foreach ($f in $files) {
    # processing file
    Convert-File $f
}
```

正例：

```powershell
foreach ($f in $files) {
    Write-Verbose "processing $($f.Name)"
    Convert-File $f
}
```

说明：`-Verbose` 开关控制输出。行内注释到不了调用方手里。

### 22. 输出类型保持一致

反例：

```powershell
if ($found) { $found } else { 'not found' }
```

正例：

```powershell
if ($found) { $found }
```

说明：混入字符串破坏表格视图，使下游类型判断失效。找不到时无输出即可。

## F. 安全

### 23. 禁止动态执行

反例：

```powershell
iex (Get-Content .\deploy.ps1 -Raw)
```

正例：

```powershell
& .\deploy.ps1
```

说明：`Invoke-Expression` 绕过解析器安全边界。字符串拼接即注入。

### 24. 凭据用 `[PSCredential]`

反例：

```powershell
function Connect-Server { param([string]$User, [string]$Password) }
```

正例：

```powershell
function Connect-Server { param([PSCredential]$Credential) }
```

说明：`PSCredential` 在内存中保护密码。命令行历史与日志里不留明文。

### 25. 下载不等于执行

反例：

```powershell
iwr https://example.com/setup.ps1 | iex
```

正例：

```powershell
Invoke-WebRequest https://example.com/setup.ps1 -OutFile setup.ps1
Get-FileHash setup.ps1 -Algorithm SHA256
& .\setup.ps1
```

说明：先落盘并校验哈希，再执行本地文件。管道直连执行无法审计内容。

## G. 语法陷阱

### 26. 变量后紧跟冒号用 `${}`

反例：

```powershell
Write-Output "count: $n items"
```

正例：

```powershell
Write-Output "count: ${n} items"
```

说明：解析器把 `$n:` 当作作用域限定符，报 ParserError。

### 27. 逻辑运算符中的 cmdlet 调用各自加括号

反例：

```powershell
if (Test-Path a.txt -or Test-Path b.txt) { }
```

正例：

```powershell
if ((Test-Path a.txt) -or (Test-Path b.txt)) { }
```

说明：不加括号时 `b.txt` 被当作第一个 `Test-Path` 的额外参数，报"找不到参数 or"。

### 28. here-string 结束符顶格

反例：

```powershell
$sql = @'
SELECT * FROM users
    '@
```

正例：

```powershell
$sql = @'
SELECT * FROM users
'@
```

说明：`'@` 必须在行首。缩进是解析错误。

### 29. 单引号内的单引号双写

反例：

```powershell
$s = 'don't stop'
```

正例：

```powershell
$s = 'don''t stop'
```

说明：单引号字符串内的单引号用两个连续单引号转义。

### 30. `ConvertTo-Json` 显式 `-Depth`

反例：

```powershell
$cfg | ConvertTo-Json | Set-Content config.json
```

正例：

```powershell
$cfg | ConvertTo-Json -Depth 10 | Set-Content config.json
```

说明：默认深度 2，更深的嵌套被替换为类型名字符串且无告警。

### 31. 空键 JSON 加 `-AsHashtable`

反例：

```powershell
Get-Content package-lock.json -Raw | ConvertFrom-Json
```

正例：

```powershell
Get-Content package-lock.json -Raw | ConvertFrom-Json -AsHashtable
```

说明：JSON 空键 `""` 转 PSCustomObject 会失败。`-AsHashtable` 支持。

### 32. `IndexOf` 结果先判边界

反例：

```powershell
$s.Substring(0, $s.IndexOf(':'))
```

正例：

```powershell
$i = $s.IndexOf(':')
if ($i -ge 0) { $s.Substring(0, $i) }
```

说明：`IndexOf` 找不到时返回 -1，直接传给 `Substring` 抛异常。

### 33. `$null` 检查先于 `.Count`

反例：

```powershell
if ($results.Count -gt 0) { ... }
```

正例：

```powershell
if ($results -and $results.Count -gt 0) { ... }
```

说明：`$results` 为 `$null` 时 `.Count` 直接报错。

### 34. `if/elseif` 块各占独立行

反例：

```powershell
if ($a) { 1 }; elseif ($b) { 2 }
```

正例：

```powershell
if ($a) { 1 }
elseif ($b) { 2 }
```

说明：分号连接后 `elseif` 被当作新语句，报"无法识别 elseif"。

### 35. `return` 不放 `try` 块内

反例：

```powershell
try { $r = Get-Data -ErrorAction Stop; return $r }
catch { Write-Error $_ }
```

正例：

```powershell
try { $r = Get-Data -ErrorAction Stop }
catch { Write-Error $_; exit 1 }
$r
```

说明：`try` 内 `return` 会跳过 `catch` 之后的清理逻辑。

## H. 路径

### 36. 含 `[]` 的路径用 `-LiteralPath`

反例：

```powershell
Set-Content -Path '.\report[1].txt' -Value $text
```

正例：

```powershell
Set-Content -LiteralPath '.\report[1].txt' -Value $text
```

说明：`[1]` 被当通配符展开后后续参数解析错位，报"找不到参数"。

### 37. 路径拼接用 `Join-Path`

反例：

```powershell
$target = $PSScriptRoot + '\logs'
```

正例：

```powershell
$target = Join-Path -Path $PSScriptRoot -ChildPath 'logs'
```

说明：手写拼接漏分隔符或多写反斜杠。`Join-Path` 统一处理。

### 38. 资源定位用 `$PSScriptRoot`

反例：

```powershell
Get-Content .\config.json
```

正例：

```powershell
Get-Content (Join-Path $PSScriptRoot 'config.json')
```

说明：相对路径依赖调用方当前目录。`$PSScriptRoot` 定位脚本自身位置。

## I. 编码

### 39. 脚本与输出保持 ASCII 标记

反例：

```powershell
Write-Output '✓ 处理完成'
```

正例：

```powershell
Write-Output '[OK] 处理完成'
```

说明：✓ ✗ ⚠️ 在 5.1 下乱码。脚本经执行外壳传输还可能被 GBK 错编码。

### 40. 无 BOM 写文件用 `WriteAllText`

反例：

```powershell
Set-Content -Path out.json -Value $json -Encoding UTF8
```

正例：

```powershell
[IO.File]::WriteAllText($out, $json, (New-Object System.Text.UTF8Encoding $false))
```

说明：5.1 的 `-Encoding UTF8` 仍写 BOM，部分 JSON 解析器拒绝 BOM。

## J. 跨解释器

### 41. 禁止经 `cmd /c` 处理路径与删除

反例：

```powershell
cmd /c rmdir "C:\Logs\app" /s /q
```

正例：

```powershell
Remove-Item -LiteralPath C:\Logs\app -Recurse -Force
```

说明：CMD 与 PowerShell 转义规则不同。跨解释器传参是 2026 年清盘事故的根源。

### 42. 环境变量用 `$env:`

反例：

```powershell
export PATH="$PATH:C:\tools"
```

正例：

```powershell
$env:PATH += ';C:\tools'
```

说明：PowerShell 没有 `export`。环境变量走 `$env:` 驱动器。

### 43. PowerShell 5.1 无 `&&`

反例：

```powershell
npm install && npm run build
```

正例：

```powershell
npm install
if ($LASTEXITCODE -eq 0) { npm run build }
```

说明：`&&` 是 PowerShell 7+ 特性，5.1 直接报错。

## K. 破坏性操作

### 44. 禁止裸通配删除

反例：

```powershell
Remove-Item C:\Logs\* -Recurse -Force
```

正例：

```powershell
Get-ChildItem C:\Logs -File | Where-Object LastWriteTime -lt (Get-Date).AddDays(-30) |
    Remove-Item -WhatIf
```

说明：裸通配删除作用域过大。先按条件过滤、`-WhatIf` 预览、确认后再实跑。

### 45. 删目录必带 `-Recurse`

反例：

```powershell
Remove-Item C:\Logs\app -Force
```

正例：

```powershell
Remove-Item -LiteralPath C:\Logs\app -Recurse -Force
```

说明：非空目录没有 `-Recurse` 时交互挂起或报错。自动化环境直接卡死。

### 46. 破坏类命令先 `-WhatIf`

反例：

```powershell
Stop-Process -Name chrome
```

正例：

```powershell
Stop-Process -Name chrome -WhatIf
```

说明：先看 `-WhatIf` 输出的目标清单，确认作用域再实跑。

### 47. 分发的中文脚本用 UTF-8 带 BOM

反例：

```powershell
# '你好世界' 存为无 BOM UTF-8，在 ACP 936 的机器上被 5.1 按 GBK 解读成乱码
```

正例：

```powershell
$c = [IO.File]::ReadAllText($p, [Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText($p, $c, [Text.UTF8Encoding]::new($true))
```

说明：5.1 对无 BOM 文件按系统 ACP 解读，936 必乱码、65001 碰巧正确。BOM 是唯一全环境正确编码，对 7.x 无害。

## L. GUI（WinForms）与 ps2exe

### 48. 驻留窗口用 Application.Run 而非 ShowDialog

反例：

```powershell
$form.Add_FormClosing({
    param($sender, $e)
    $e.Cancel = $true
    $form.Hide()
})
[void]$form.ShowDialog()   # Hide 后模态循环立即结束，进程退出
```

正例：

```powershell
$form.Add_FormClosing({
    param($sender, $e)
    $e.Cancel = $true
    $form.Hide()
})
[void][System.Windows.Forms.Application]::Run($form)   # Hide 后消息循环继续
```

说明：ShowDialog 的模态循环在窗体 Hide 时终止。"关闭到托盘"必须用 Application.Run。

### 49. Win11 托盘菜单用原生 Win32 菜单

反例：

```powershell
$menu = New-Object System.Windows.Forms.ContextMenuStrip
[void]$menu.Items.Add('Exit')
$notifyIcon.ContextMenuStrip = $menu
# 即使再用 DWMWA_WINDOW_CORNER_PREFERENCE 补圆角，内部仍是 Vista 风格自绘
```

正例：

```powershell
$hMenu = [Win32.NativeMethods]::CreatePopupMenu()
[void][Win32.NativeMethods]::AppendMenu($hMenu, 0, [UIntPtr]::new(2), 'Exit')
$pos = [System.Windows.Forms.Cursor]::Position
[void][Win32.NativeMethods]::SetForegroundWindow($form.Handle)
$cmd = [Win32.NativeMethods]::TrackPopupMenuEx($hMenu, 0x100, $pos.X, $pos.Y, $form.Handle, [IntPtr]::Zero)
[void][Win32.NativeMethods]::PostMessage($form.Handle, 0, [IntPtr]::Zero, [IntPtr]::Zero)
```

说明：Win32 菜单由系统渲染，Win11 自动圆角、材质、hover，与托盘系统菜单同源。ContextMenuStrip 无法达到一致。

### 50. 事件 handler 包 try/catch 落日志

反例：

```powershell
$button.Add_Click({ Invoke-RiskyStep })   # 异常被吞，无迹可查
```

正例：

```powershell
$button.Add_Click({
    try { Invoke-RiskyStep }
    catch { $err = $_; [IO.File]::AppendAllText($logPath, $err.ToString()) }
})
```

说明：WinForms 事件 handler 内的异常默认静默，现象只剩"行为不对"，调试无从下手。

### 51. 重编译驻留类 exe 前先退出旧实例

反例：

```powershell
Invoke-ps2exe -inputFile TrayApp.ps1 -outputFile TrayApp.exe ...   # compilation errors
```

正例：

```powershell
Get-Process TrayApp -ErrorAction SilentlyContinue | Stop-Process
Invoke-ps2exe -inputFile TrayApp.ps1 -outputFile TrayApp.exe ...
```

说明：托盘 Hide 后进程存活并锁定 exe 文件，ps2exe 无法覆盖，报出误导性的 "compilation errors"。

### 52. P/Invoke 的 UIntPtr 用显式构造

反例：

```powershell
[void][Win32.NativeMethods]::AppendMenu($hMenu, 0, [UIntPtr]1, 'text')
```

正例：

```powershell
[void][Win32.NativeMethods]::AppendMenu($hMenu, 0, [UIntPtr]::new(1), 'text')
```

说明：5.1 对 `[UIntPtr]1` 字面量的转换不可靠，异常还会被事件 handler 吞掉。

### 53. 双层 shell 调用外层加单引号

反例：

```powershell
powershell.exe -NoProfile -Command "$bytes = Get-Data; Use-$bytes"
```

正例：

```powershell
powershell.exe -NoProfile -Command '$bytes = Get-Data; Use-$bytes'
```

说明：双引号里的 `$` 先被外层会话展开成空值，内层收到残缺命令。单引号原样传递，内层单引号双写。

### 54. GUI 验证用 PrintWindow 而非 CopyFromScreen

反例：

```powershell
$g.CopyFromScreen($x, $y, 0, 0, $size)   # RDP 断开时稳定失败：handle is invalid
```

正例：

```powershell
$hdc = $g.GetHdc()
[void][Win32.NativeMethods]::PrintWindow($hwnd, $hdc, 2)   # PW_RENDERFULLCONTENT
$g.ReleaseHdc($hdc)
```

说明：CopyFromScreen 走屏幕合成，RDP 断开会话的屏幕 DC 失效。PrintWindow 取窗口自渲染，不受会话状态与遮挡影响；分层窗口透明区渲染为黑是正常现象。

### 55. 图表用 GDI+ 自绘，不用 MSChart

反例：

```powershell
Add-Type -AssemblyName System.Windows.Forms.DataVisualization
$chart = New-Object System.Windows.Forms.DataVisualization.Charting.Chart
```

正例：

```powershell
$panel.Add_Paint({
    param($sender, $e)
    $g = $e.Graphics
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.DrawCurve($pen, $points)   # PointF[] 采样数组
})
```

说明：MSChart 只存在于 .NET Framework（5.1），7.x/ps2exe 场景不可靠，外观停在 2008；GDI+ 自绘零依赖、样式完全可控。

### 56. 保留 EnableVisualStyles

反例：

```powershell
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object System.Windows.Forms.Form
```

正例：

```powershell
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object System.Windows.Forms.Form
```

说明：缺失时按钮、复选框等 ComCtl 控件退回 Win95 灰外观，与系统风格割裂。

### 57. 颜色用 SystemColors 或中性色

反例：

```powershell
$form.BackColor = [System.Drawing.Color]::FromArgb(240, 240, 240)   # 模拟系统色
```

正例：

```powershell
$form.BackColor = [System.Drawing.SystemColors]::Window
```

说明：硬编码色是在猜系统主题值。WinForms 不感知深色模式，用 SystemColors 保证与系统浅色一致，深浅切换交给系统渲染件兜底。

### 58. 字体用 Segoe UI

反例：

```powershell
$font = New-Object System.Drawing.Font('Tahoma', 8)
```

正例：

```powershell
$font = New-Object System.Drawing.Font('Segoe UI', 9)
$mono = New-Object System.Drawing.Font('Consolas', 10)
```

说明：Tahoma、MS Shell Dlg 是 XP 时代遗留字体。Segoe UI 9pt 是 Win11 应用标准，代码/数据区用 Consolas。
