---
name: bash-best-practice
description: Linux bash 脚本编写最佳实践与避坑规范（bash 5.x，含 WSL）。在编写、审查或修复 .sh/.bash 脚本、CI shell 步骤或终端 bash 命令序列时使用。
paths: ["**/*.sh", "**/*.bash"]
disable-model-invocation: true
---

# bash best practices

每行对一条目，Don't/Do 代码与实测观察在 `references/patterns.md`。

| Rule | Summary |
|------|---------|
| 严格模式头 | 头两行 `#!/usr/bin/env bash` 与 `set -eEuo pipefail`；有 `-e` 后裸 `cd` 无需 `\|\| exit`，要自定义诊断才写 `\|\| { printf >&2 ...; exit 1; }` |
| local 拆两行 | `local out=$(cmd)` 的退出码取自 local（恒 0），命令的非零状态静默丢失；声明与赋值分行，`declare`/`readonly`/`export` 有同样问题 |
| 先捕获再 grep -q | `cmd \| grep -q` 在 pipefail 下 SIGPIPE 假失败（rc=141，慢 CI 必现）；先收进变量或改进程替换 |
| `\|\| true` 慎用 | 只放行语义上确实可忽略的命令；必需步骤 `rc=0; cmd \|\| rc=$?` 接住状态再分支 |
| 守卫匹配后置条件 | `-e`/`-f`/`-d`/`-s` 语义不同，`mkdir -p` 的 0 不担保落点与形态；守卫与后置条件同语义 |
| case 先验 `$#` | 带值 flag 分支先 `[[ $# -ge 2 ]]`，防末尾 flag 触发 `$2: unbound variable` |
| ERR trap 限定在 helper | 常驻 ERR trap 在内层误触发、被 `\|\|`/`if` 抑制，触发与否随调用写法变化；trap 只针对具体命令，协议码显式接住 |
| trap 串用单引号 | 双引号在注册时展开（`$TMP` 当时可能为空）；mktemp 临时文件配 `trap 'rm -f "$TMP"' EXIT` |
| usage 与注释解耦 | `grep '^# ' "$0"` 让注释变成 `--help` 输出，改注释即改行为；帮助文本进 here-doc |
| stderr 与退出码 | 诊断走 `>&2`，退出码 0 与非零表达成败（1 一般错误、2 用法错误）；混写让 `$(...)` 把错误当数据 |
| 展开加引号 | 引号防切词与 glob；空值用 `${VAR:-d}` 或 `${VAR:?msg}` 前置暴露；命令替换用 `$(...)`，输出格式化用 printf |
| 转发用 `"$@"` | `"$@"` 逐参保边界；`"$*"` 并成一词；不带引号两者都再切词 |
| 引与不引是语义选择 | 字面段加引号、glob 段裸露；`rm -f "$d/*"` 删除的是名为 `*` 的字面路径 |
| 遍历不用 `$(ls)` | glob 或 `find -print0 \| xargs -0`；空目录需消除假迭代时 `shopt -s nullglob` |
| 名字单一来源 | 产物路径只在一处定义；手抄字面量拼错时 `bash -n` 与 shellcheck 全放行，打开前 `[[ -f ]]` 断言 |
| sed 替换串转义 | 不可信输入先转义 `\`、`&`、分隔符再进 `s` 命令；`${var//pat/rep}` 的替换串同样要转义 `&` |
| `$()` 内无出口 | `exit` 只杀子 shell；辅助逻辑用 `return` 报状态，调用侧裸赋值接住 |
| 管道右侧是子 shell | `cmd \| while read` 内赋值外层不可见；用 `done < <(cmd)` |
| 算术自增退出码 | `((i++))` 求值为 0 时 rc=1，`set -e` 下首轮自增即中止脚本；赋值形态 `i=$((i + 1))` 恒 rc=0 |
| 用 bash 运行 bash 脚本 | `sh deploy.sh` 忽略 shebang 落进 dash，`[[`、数组、进程替换失效且可能 rc=0 静默；用 `bash x.sh` 或 `./x.sh` |
| LF 行尾 | Windows 编辑器保存 CRLF：直接执行报 `env: 'bash\\r'`，`set -e\\r` 静默失效；仓库配 `*.sh text eol=lf` |
| read 带 -r 守末行 | 无 `-r` 反斜杠被吞；无结尾换行丢最后一行，加 `\|\| [[ -n $l ]]` |
| `$()` 剥结尾换行 | 命令替换删掉输出结尾的全部换行；保字节写回用 `out=$(cmd; printf x); out=${out%x}` |

好/差对照与实测观察：`references/patterns.md`。
