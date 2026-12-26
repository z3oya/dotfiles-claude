---
name: powershell-best-practice
description: PowerShell .ps1/.psm1/.psd1 脚本编写最佳实践与避坑规范。覆盖命名、文件头、参数验证、错误处理、输出管道、安全规则、路径与编码陷阱、GUI（WinForms）与 ps2exe 打包，以及 AI 生成特有失败模式（bash-isms、跨解释器混淆、GBK 乱码、破坏性放大）。在 Windows 上编写、审查、修复或执行 PowerShell 脚本时使用。
---

# PowerShell 脚本最佳实践

适用于 `.ps1`/`.psm1`/`.psd1` 的写、审、修、执行；环境 Windows PowerShell 5.1 与 PowerShell 7.x。逐条好/坏写法代码对照见 [references/ab-comparison.md](references/ab-comparison.md)。

## 1. 生成协议：写代码之前

写第一个 cmdlet 前先探测环境：

```powershell
$PSVersionTable.PSVersion      # 5.1 还是 7.x
$PSVersionTable.PSEdition      # Desktop 还是 Core
Get-ExecutionPolicy -List
Get-Module -ListAvailable -Name ActiveDirectory, Az.Accounts, PSScriptAnalyzer
```

- 探测不到所需模块：停下并说明。
- 禁写"假设它在"的脚本。

操作分五级，按涉及的最高级执行：

| 级 | 含义 | 默认动作 |
|---|---|---|
| R | 只读（`Get-*`、`Test-Path`） | 放行 |
| W | 写入（`Set-*`、`New-*`、`Copy-Item`） | 先 `-WhatIf` |
| D | 破坏（`Remove-*`、`Stop-*`、ACL 变更） | `-WhatIf` 加人工确认 |
| N | 出网（下载、`Invoke-RestMethod`） | 固定端点，禁止管道进执行 |
| C | 凭据（密码、token、证书） | 拒绝明文处理，交人工 |

交付步骤：

1. 提出脚本时附带假设、爆炸半径、回滚方案。
2. D 与 C 级先 `-WhatIf` 运行，明确批准后实跑。
3. 执行后读回目标状态，报告改动与回滚方法。

升级触发（停止并询问）：全域/租户级范围、凭据创建或导出、`Set-ExecutionPolicy`、Defender 排除、不可逆操作、探测结果与用户描述矛盾。

## 2. 核心规范

### 命名

- 函数名 `Verb-Noun` PascalCase；动词取自 `Get-Verb` 清单，名词单数。
- 名词加自有前缀：`<Verb>-<Prefix><Noun>`。
- 全名调用；禁 `gci`、`ls`、`dir` 等别名。
- 参数名对齐内置 cmdlet：`ComputerName`，不用 `Host`/`Machine`。

### 结构与文件头

- `#Requires` 放文件最前：版本地板、模块依赖。
- 注释帮助块紧随：`.SYNOPSIS` 必需；交付件加 `.DESCRIPTION`、`.EXAMPLE`、`.PARAMETER`。
- 高级函数标配 `[CmdletBinding()]` + `param()`。
- 块顺序 `param` → `begin` → `process` → `end`。
- 脚本自装的模块不声明 `#Requires -Modules`：该语句在首行代码前中断加载，自愈逻辑不可达。

### 参数

- 输入验证用属性，禁函数体 `if`：体内检查易遗漏，副作用可先行。
- 属性顺序：验证属性 → 类型 → 变量名；颠倒则校验类型转换前的值。
- 字符串参数标配 `[ValidateNotNullOrEmpty()]`；固定选项 `[ValidateSet]`，数值范围 `[ValidateRange]`。
- `[switch]` 不默认 `$true`。
- 状态变更函数声明 `SupportsShouldProcess` 并调 `$PSCmdlet.ShouldProcess()`。
- `ConfirmImpact`：High=删除/不可逆，Medium=重启/重配置，Low=创建/设置。

### 错误处理

- 状态变更 cmdlet 带 `-ErrorAction Stop` 进 `try/catch`；原生命令查 `$LASTEXITCODE`。
- 禁 `$?` 判错：仅反映上一命令是否自认成功，无细节。
- `catch` 内先存 `$_` 到自有变量。
- 禁空 `catch`。
- 清理放 `finally`。
- 高级函数终止错误用 `$PSCmdlet.ThrowTerminatingError()`。
- `throw` 仅限脚本顶层、类方法、普通 scriptblock。

### 输出

- 结果放管道对象。
- `Write-Host` 仅限纯 UI。
- `Write-Progress` 仅瞬时状态。
- 诊断细节用 `Write-Verbose`。
- `[OutputType()]` 声明输出。
- 单命令输出同型。
- 对象独立成行放 `process` 块，不用 `return` 发射。

### 安全

- 凭据用 `[PSCredential]`；禁明文 `-Password`、明文 `ConvertTo-SecureString`、硬编码 API key。
- 禁 `Invoke-Expression`、`iex`、`& $string`、`[scriptblock]::Create`、encoded command。
- 下载 ≠ 执行：下载 → 校验哈希 → 检查 → 执行落盘文件。
- 最小权限运行；函数内不调 `Get-Credential`。

### 路径

- 可能含 `[]*?` 的路径一律 `-LiteralPath`；`-Path` 把 `[1]` 当通配符展开。
- 拼接用 `Join-Path`；脚本内定位用 `$PSScriptRoot`。
- 家目录用 `$HOME`/`$env:USERPROFILE`；禁 `~`（语义随 provider 变）与硬编码 `C:\Users\...`。
- .NET 静态方法不认相对路径，先 `Resolve-Path` 转绝对。

### 编码与中文

- 脚本全 ASCII；输出标记 `[OK]`/`[!]`/`[X]`，不用 ✓、✗、⚠️。
- 中文路径经执行外壳 GBK 错编码 → 磁盘乱码文件名。对策：`[char]` 码点构造 / 通配命中后操作 `$_.FullName` / 隔离到 ASCII 路径。
- 无 BOM 写文件用 `[IO.File]::WriteAllText($p, $s, (New-Object System.Text.UTF8Encoding $false))`；5.1 的 `-Encoding UTF8` 仍写 BOM。
- 判断成败看 `$LASTEXITCODE` 与客观返回值（`Test-Path`、`Length`）；乱码回显 ≠ 失败。
- 分发含中文脚本用 UTF-8 + BOM。
- 5.1 对无 BOM 按系统 ACP 解读（936 必乱码，65001 碰巧正确）。
- BOM 是唯一全环境（5.1 任意 ACP、7.x）正确编码，7.x 对 BOM 无害。
- 本机无 BOM 可跑 ≠ 目标机可跑。

### GUI（WinForms）与 ps2exe

技术选型：

- 工具窗口/托盘应用：WinForms（`Add-Type System.Windows.Forms`），5.1/7.x 双栈，ps2exe 产物唯一稳妥路径。
- 图表曲线：GDI+ 自绘（`Paint` 事件 + `Graphics.DrawCurve`/`DrawLines`）；MSChart（`System.Windows.Forms.DataVisualization`）仅 .NET Framework、外观停在 2008，禁用于新代码。
- 菜单、上下文菜单等跟随系统外观的关键件：原生 Win32（系统渲染自动适配 Win11 与后续版本）；窗口布局与业务控件：WinForms。
- 复杂布局、数据绑定、网页级 UI 超出 PowerShell 合理范围：迁 C#/.NET 或 WebView2 承载 HTML；禁脚本内堆 WPF 自定义模板。

现代适配：

- 保留 `[System.Windows.Forms.Application]::EnableVisualStyles()`（Add-Type 后、建窗前）；缺失则按钮/复选框退回 Win95 灰。
- 高 DPI：ps2exe 编译加 `-winFormsDPIAware`（自动生成 config 声明 PerMonitorV2）；config 须与 exe 同目录分发。
- 字体统一 `Segoe UI` 9pt，等宽区（代码、数据）`Consolas`；禁 Tahoma、MS Shell Dlg 等遗留字体。
- 背景用 `SystemColors` 或中性色（White/Gainsboro），视觉强调交系统渲染件；WinForms 不感知深色模式，保持浅色基调，禁不完整的深色自适配。
- 布局用 `Anchor`/`Dock` 随窗口缩放；禁固定像素硬排。

陷阱：

- 托盘驻留消息循环用 `[System.Windows.Forms.Application]::Run($form)`，禁 `ShowDialog()`：`Hide()` 会终止模态循环、进程直接退出，"关闭到托盘"无法成立。
- Win11 托盘右键菜单用原生 Win32：`CreatePopupMenu` + `AppendMenu` + `TrackPopupMenuEx(TPM_RETURNCMD)`，前后配 `SetForegroundWindow` 与 `WM_NULL`（KB135788）；`ContextMenuStrip` 是 Vista 风格自绘，DWM 圆角只补外形，内部渲染无法统一。
- WinForms 事件 handler 异常默认被吞（现象只剩"行为不对"）：调试期给可疑 handler 包 `try/catch` 落日志文件。
- ps2exe（1.0.x）无论调用方 shell，内部 nested 到 Windows PowerShell 5.1 编译，产物面向 .NET Framework 4.x。
- 源码须 5.1 兼容、目标机零依赖。
- 含中文输入脚本用 UTF-8 + BOM（ps2exe 要求 UTF-8/UTF-16）。
- ps2exe 报 "compilation errors"：先查产物 exe 是否被驻留进程锁定（托盘 Hide 后进程存活）；杀进程再编译，重编译驻留程序前先退旧实例。
- P/Invoke `[UIntPtr]` 参数显式构造 `[UIntPtr]::new(1)`：5.1 对 `[UIntPtr]1` 字面量转换不可靠，失败还会被 handler 吞。
- 图标两处资源：文件图标 = 编译参数 `-iconFile`；窗口/任务栏图标 = 脚本内 `$form.Icon = [System.Drawing.Icon]::ExtractAssociatedIcon($exePath)`（exe 路径取 `[Diagnostics.Process]::GetCurrentProcess().MainModule.FileName`）。

## 3. 硬规则：违反即重写

- 禁经 `cmd /c` 处理路径或转义；文件系统操作只用原生 cmdlet。
- 删除必带 `-LiteralPath` 与过滤条件，先 `-WhatIf`；禁裸通配删除。
- 删目录必带 `-Recurse`。
- 新建/写入做幂等 guard：`if (-not (Test-Path -LiteralPath $p)) { New-Item $p | Out-Null }`。
- `ConvertTo-Json` 永远显式 `-Depth`。
- `ConvertFrom-Json` 遇可能含空键的文件（如 package-lock.json）加 `-AsHashtable`。
- `Get-WmiObject` 已弃用，用 `Get-CimInstance`。
- 7-only 构造（三元运算符、`&&`、`ForEach-Object -Parallel`）须探测证明 7.x，否则显式声明版本要求。
- `IndexOf` 返回值先判 `-ge 0` 再传 `Substring`。

## 4. 语法速查：高频解析错误

| 陷阱 | 修正 |
|---|---|
| `"$var: text"` ParserError | `"${var}: text"` |
| `'don't'` | `'don''t'` |
| `if (Test-Path a -or Test-Path b)` | `if ((Test-Path a) -or (Test-Path b))` |
| 缩进的 `'@` | here-string 结束符顶格 |
| `}; elseif` 拼接 | 块各占独立行 |
| 续行用 `\` | 行尾反引号 |
| bash heredoc `<<EOF` | 解析为文件重定向，重写为原生语法 |

bash-isms 一律禁：`rm -rf`、`ls -la`、`grep pat *.log`、`export`、`sed`、`curl --version`（PS 里 `curl` 是 `Invoke-WebRequest` 别名）、`sudo`。

跨进程与远程会话：

- 双层 shell 调用（pwsh 内调 `powershell.exe -Command`）外层单引号包命令，防 `$` 被外层先展开；内层单引号双写。
- GUI 截图验证用 `PrintWindow`（flag `PW_RENDERFULLCONTENT`）：`CopyFromScreen` 走屏幕合成，RDP 断开时稳定失败（handle invalid）；分层窗口透明区渲染为黑属正常。
- 交互式 shell（工具/agent 多次调用）间进程状态不持久：变量、函数、Add-Type 类型每次调用重建。

执行策略按序处理：`powershell -ExecutionPolicy Bypass -File .\script.ps1` → `Set-ExecutionPolicy -Scope Process Bypass` → `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。禁 `Unrestricted`。

## 5. 详细对照

references/ab-comparison.md 按主题分组收录全部条目：一条一事，含反例、正例与一句理由。修改脚本前先查对应分组。
