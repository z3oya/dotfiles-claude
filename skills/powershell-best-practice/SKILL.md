---
name: powershell-best-practice
description: PowerShell .ps1/.psm1/.psd1 脚本编写最佳实践与避坑规范。覆盖命名、文件头、参数验证、错误处理、输出管道、安全规则、路径与编码陷阱，以及 AI 生成特有失败模式（bash-isms、跨解释器混淆、GBK 乱码、破坏性放大）。在 Windows 上编写、审查、修复或执行 PowerShell 脚本时使用。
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

| 级 | 含义 | 默认姿态 |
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
| 缩进的 `'@` | here-string 结束符顶格列一 |
| `}; elseif` 拼接 | 块各占独立行 |
| 续行用 `\` | 行尾反引号 |
| bash heredoc `<<EOF` | PowerShell 解析为文件重定向，重写为原生语法 |

bash-isms 一律禁：`rm -rf`、`ls -la`、`grep pat *.log`、`export`、`sed`、`curl --version`（PS 里 `curl` 是 `Invoke-WebRequest` 别名）、`sudo`。

执行策略问题按序处理：`powershell -ExecutionPolicy Bypass -File .\script.ps1`，然后 `Set-ExecutionPolicy -Scope Process Bypass`，然后 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。禁 `Unrestricted`。

## 5. 详细对照

references/ab-comparison.md 按主题分组收录全部对照条目，每条只讲一个事项，含反例代码、正例代码与一句理由。修改脚本前先查对应分组。
