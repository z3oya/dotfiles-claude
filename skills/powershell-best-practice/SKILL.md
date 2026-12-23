---
name: powershell-best-practice
description: PowerShell .ps1/.psm1/.psd1 脚本编写最佳实践与避坑规范。覆盖命名、文件头、参数验证、错误处理、输出管道、安全规则、路径与编码陷阱、GUI（WinForms）与 ps2exe 打包，以及 AI 生成特有失败模式（bash-isms、跨解释器混淆、GBK 乱码、破坏性放大）。在 Windows 上编写、审查、修复或执行 PowerShell 脚本时使用。
---

# PowerShell 脚本最佳实践

写、审查、修复或执行 `.ps1`、`.psm1`、`.psd1` 文件时应用本规范。适用于 Windows PowerShell 5.1 与 PowerShell 7.x。每条规范的坏写法与好写法代码对照见 [references/ab-comparison.md](references/ab-comparison.md)。

## 1. 生成协议：写代码之前

先探测环境，再写第一个 cmdlet：

```powershell
$PSVersionTable.PSVersion      # 5.1 还是 7.x
$PSVersionTable.PSEdition      # Desktop 还是 Core
Get-ExecutionPolicy -List
Get-Module -ListAvailable -Name ActiveDirectory, Az.Accounts, PSScriptAnalyzer
```

探测不到所需模块就停下说明。不写"假设它在"的脚本。

操作分五级，按涉及的最高级执行：

| 级 | 含义 | 默认动作 |
|---|---|---|
| R | 只读（`Get-*`、`Test-Path`） | 放行 |
| W | 写入（`Set-*`、`New-*`、`Copy-Item`） | 先 `-WhatIf` |
| D | 破坏（`Remove-*`、`Stop-*`、ACL 变更） | `-WhatIf` 加人工确认 |
| N | 出网（下载、`Invoke-RestMethod`） | 固定端点，禁止管道进执行 |
| C | 凭据（密码、token、证书） | 拒绝明文处理，交人工 |

交付步骤：

1. 提出脚本时附带假设、爆炸半径与回滚方案。
2. D 与 C 级先带 `-WhatIf` 运行，取得明确批准后再真实执行。
3. 执行后读回目标状态，报告改动与回滚方法。

升级触发（停止并询问）：全域或租户级范围、凭据创建或导出、`Set-ExecutionPolicy`、Defender 排除、不可逆操作、探测结果与用户描述矛盾。

## 2. 核心规范

### 命名

- 函数名用 `Verb-Noun` PascalCase。动词取自 `Get-Verb` 清单，名词用单数。
- 名词加自有前缀：`<Verb>-<Prefix><Noun>`。
- 全名调用。禁用 `gci`、`ls`、`dir` 等别名。
- 参数名对齐内置 cmdlet：`ComputerName`，不用 `Host` 或 `Machine`。

### 结构与文件头

- `#Requires` 语句放文件最前，声明版本地板与模块依赖。
- 随后是注释帮助块：`.SYNOPSIS` 必需，交付件加 `.DESCRIPTION`、`.EXAMPLE`、`.PARAMETER`。
- 高级函数标配 `[CmdletBinding()]` 加 `param()`。块顺序 `param` → `begin` → `process` → `end`。
- 不对脚本自己会 `Install-Module` 的依赖声明 `#Requires -Modules`。该语句在第一行代码之前中断加载，自愈逻辑不可达。

### 参数

- 输入验证用属性，不用函数体内的 `if`。函数体内检查容易遗漏，且副作用可能先于检查发生。
- 属性顺序：验证属性 → 类型 → 变量名。顺序颠倒会校验类型转换前的值。
- 字符串参数标配 `[ValidateNotNullOrEmpty()]`。固定选项用 `[ValidateSet]`，数值范围用 `[ValidateRange]`。
- `[switch]` 参数不默认 `$true`。
- 状态变更函数声明 `SupportsShouldProcess` 并调用 `$PSCmdlet.ShouldProcess()`。`ConfirmImpact` 取值：High 给删除与不可逆，Medium 给重启与重配置，Low 给创建与设置。

### 错误处理

- 状态变更 cmdlet 带 `-ErrorAction Stop` 进 `try/catch`。原生命令检查 `$LASTEXITCODE`。
- 禁用 `$?` 判断错误。它只反映上一命令是否自认成功，无细节。
- `catch` 内先把 `$_` 复制到自有变量。禁止空 `catch`。清理放 `finally`。
- 高级函数的终止错误用 `$PSCmdlet.ThrowTerminatingError()`。`throw` 只用于脚本顶层、类方法与普通 scriptblock。

### 输出

- 结果放管道对象。`Write-Host` 仅限纯 UI 场景。`Write-Progress` 只做瞬时状态。诊断细节用 `Write-Verbose`。
- 用 `[OutputType()]` 声明输出。单命令输出保持同一类型。
- 不用 `return` 发射对象。对象独立成行放 `process` 块内。

### 安全

- 凭据用 `[PSCredential]`。禁明文 `-Password` 参数、明文 `ConvertTo-SecureString`、硬编码 API key。
- 禁 `Invoke-Expression`、`iex`、`& $string`、`[scriptblock]::Create`、encoded command。
- 下载不等于执行。下载 → 校验哈希 → 检查 → 执行落盘文件。
- 最小权限运行。函数内不调用 `Get-Credential`。

### 路径

- 可能含 `[]*?` 的路径一律用 `-LiteralPath`。`-Path` 把 `[1]` 当通配符展开。
- 拼接用 `Join-Path`。脚本内定位用 `$PSScriptRoot`。
- 用 `$HOME` 或 `$env:USERPROFILE`。不用 `~`（语义随 provider 变化），不硬编码 `C:\Users\...`。
- .NET 静态方法不认相对路径，先 `Resolve-Path` 转绝对。

### 编码与中文

- 脚本保持全 ASCII。输出标记用 `[OK]`、`[!]`、`[X]`，不用 ✓、✗、⚠️。
- 中文路径经执行外壳会被 GBK 错编码，磁盘上出现乱码文件名。中文路径用 `[char]` 码点构造、或通配命中对象后操作 `$_.FullName`、或隔离在 ASCII 路径下。
- 无 BOM 写文件用 `[IO.File]::WriteAllText($p, $s, (New-Object System.Text.UTF8Encoding $false))`。`-Encoding UTF8` 在 5.1 仍写 BOM。
- 判断成败看 `$?`、`$LASTEXITCODE`、客观返回值（`Test-Path`、`Length`）。乱码回显不代表失败。
- 分发含中文的脚本用 UTF-8 带 BOM。5.1 对无 BOM 文件按系统 ANSI 代码页（ACP）解读：中文 Windows（ACP 936）必乱码，开启 UTF-8 beta（ACP 65001）的机器碰巧正确。BOM 是唯一在全部环境（5.1 任意 ACP、7.x）都正确的编码，pwsh 7 对 BOM 无害。本机无 BOM 可跑不代表目标机可跑。

### GUI（WinForms）与 ps2exe

技术选型：

- 常规工具窗口与托盘应用用 WinForms（`Add-Type System.Windows.Forms`），5.1/7.x 双栈可用，是 ps2exe 产物唯一稳妥路径。
- 图表与曲线用 GDI+ 自绘（`Paint` 事件 + `Graphics.DrawCurve`/`DrawLines`）。MSChart（`System.Windows.Forms.DataVisualization`）仅 .NET Framework 存在、外观停在 2008，不要用于新代码。
- 菜单、上下文菜单等跟随系统外观的关键件用原生 Win32（系统渲染自动适配 Win11 风格与后续系统版本），窗口布局与业务控件用 WinForms。
- 需要复杂布局、数据绑定或网页级界面的现代 UI 超出 PowerShell 的合理范围：迁 C#/.NET 或用 WebView2 承载 HTML，不在脚本里堆 WPF 自定义模板。

现代适配：

- 保留 `[System.Windows.Forms.Application]::EnableVisualStyles()`（Add-Type 后、建窗前调用），缺失时按钮/复选框退回 Win95 灰。
- 高 DPI：ps2exe 编译加 `-winFormsDPIAware`（自动生成 config 声明 PerMonitorV2），config 必须与 exe 同目录分发。
- 字体统一 `Segoe UI` 9pt（代码、数据等等宽文本区 `Consolas`）；不用 Tahoma、MS Shell Dlg 等遗留字体。
- 颜色背景用 `SystemColors` 或中性色（White/Gainsboro），视觉强调交给系统渲染件；WinForms 不感知深色模式，浅色基调即可，不做不完整的深色自适配。
- 布局用 `Anchor`/`Dock` 随窗口缩放，不用固定像素坐标硬排。

陷阱：

- 托盘驻留窗口的消息循环必须用 `[System.Windows.Forms.Application]::Run($form)`，不用 `ShowDialog()`。`ShowDialog` 下对窗体 `Hide()` 会终止模态循环、进程直接退出，"关闭到托盘"无法成立。
- Win11 下托盘右键菜单要与系统风格一致，用原生 Win32 菜单：`CreatePopupMenu` + `AppendMenu` + `TrackPopupMenuEx(TPM_RETURNCMD)`，前后配 `SetForegroundWindow` 与 `WM_NULL`（KB135788）。`ContextMenuStrip` 是 Vista 风格自绘，DWM 圆角属性只补外形，内部渲染无法统一。
- WinForms 事件 handler 内的异常默认被吞，现象只剩"行为不对"。调试期给可疑 handler 包 `try/catch` 并把异常落日志文件。
- ps2exe（1.0.x）无论从哪个 shell 调用，内部都 nested 到 Windows PowerShell 5.1 编译，产物面向 .NET Framework 4.x：源码必须 5.1 兼容，产物目标机零依赖。含中文的输入脚本用 UTF-8 带 BOM（ps2exe 要求输入为 UTF-8/UTF-16）。
- ps2exe 报 "compilation errors" 先查产物 exe 是否被驻留进程锁定（托盘 Hide 后进程存活、不会自己退出），杀进程再编译。重编译驻留类程序前先退出旧实例。
- P/Invoke 的 `[UIntPtr]` 参数用显式构造 `[UIntPtr]::new(1)`，5.1 对 `[UIntPtr]1` 字面量的转换不可靠，失败还会被事件 handler 吞掉。
- 文件图标与窗口/任务栏图标是两处资源：前者在编译参数 `-iconFile`，后者脚本里 `$form.Icon = [System.Drawing.Icon]::ExtractAssociatedIcon($exePath)`（exe 路径取 `[Diagnostics.Process]::GetCurrentProcess().MainModule.FileName`）。

## 3. 硬规则：违反即重写

- 禁止经 `cmd /c` 调用 CMD 命令处理路径或转义。文件系统操作只用原生 cmdlet。
- 删除必带 `-LiteralPath` 与过滤条件，先 `-WhatIf`。禁止裸通配删除。
- 删目录必带 `-Recurse`。
- 新建与写入做幂等 guard：`if (-not (Test-Path -LiteralPath $p)) { New-Item $p | Out-Null }`。
- `ConvertTo-Json` 永远显式 `-Depth`。
- `ConvertFrom-Json` 处理可能含空键的文件（如 package-lock.json）加 `-AsHashtable`。
- `Get-WmiObject` 已弃用，用 `Get-CimInstance`。
- 7-only 构造（三元运算符、`&&`、`ForEach-Object -Parallel`）仅在探测证明 7.x 后使用，否则显式声明版本要求。
- `IndexOf` 的返回值先判 `-ge 0` 再传给 `Substring`。

## 4. 语法速查：高频解析错误

| 陷阱 | 修正 |
|---|---|
| `"$var: text"` ParserError | `"${var}: text"` |
| `'don't'` | `'don''t'` |
| `if (Test-Path a -or Test-Path b)` | `if ((Test-Path a) -or (Test-Path b))` |
| 缩进的 `'@` | here-string 结束符顶格 |
| `}; elseif` 拼接 | 块各占独立行 |
| 续行用 `\` | 行尾反引号 |
| bash heredoc `<<EOF` | PowerShell 解析为文件重定向，重写为原生语法 |

bash-isms 一律禁：`rm -rf`、`ls -la`、`grep pat *.log`、`export`、`sed`、`curl --version`（PS 里 `curl` 是 `Invoke-WebRequest` 别名）、`sudo`。

跨进程与远程会话：

- 双层 shell 调用（pwsh 内调 `powershell.exe -Command`）外层用单引号包命令，防止 `$` 变量被外层会话先展开；内层单引号双写。
- GUI 截图验证用 `PrintWindow`（flag `PW_RENDERFULLCONTENT`）：`CopyFromScreen` 走屏幕合成路径，RDP 会话断开时稳定失败（handle invalid）；分层窗口的透明区域（圆角裁切处）在 PrintWindow 下渲染为黑是正常现象。
- 交互式 shell（工具/agent 多次调用）之间进程状态不持久：变量、函数、Add-Type 定义的类型每个调用重新创建。

执行策略问题按序处理：`powershell -ExecutionPolicy Bypass -File .\script.ps1`，然后 `Set-ExecutionPolicy -Scope Process Bypass`，然后 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。禁 `Unrestricted`。

## 5. 详细对照

references/ab-comparison.md 按主题分组收录全部对照条目，每条只讲一个事项，含反例代码、正例代码与一句理由。修改脚本前先查对应分组。
