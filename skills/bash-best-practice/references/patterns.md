# bash 好/差对照

每节一个事项，与 `SKILL.md` 表行一一对应。`Don't` 是差写法，`Do` 是好写法。"观察"均为 WSL2（GNU bash 5.2.37）实测记录；标注"素材核实"的结论来自调研来源，本机未复跑。

## 1. 严格模式头两行

```bash
# Don't.
cd "$WORK_DIR"
generate_report > ./out.txt
```

观察：`WORK_DIR` 指向不存在的路径时，`cd` 失败 rc=1 但脚本继续，报告写到当前工作目录。

```bash
# Do.
#!/usr/bin/env bash
set -eEuo pipefail
cd "$WORK_DIR"
generate_report > ./out.txt
```

观察：`cd` 失败立即中止，rc=1，后续语句不执行。

机理：`-e` 使未被条件结构（`if`/`&&`/`||`）覆盖的非零退出立即结束脚本；`-u` 把未定义变量当错误；`-o pipefail` 取管道最右非零码；`-E` 让 ERR trap 传入函数。有 `-e` 后裸 `cd` 无需再 `|| exit`，要自定义诊断才写 `cd path || { printf >&2 '...'; exit 1; }`。`-e` 的豁免面：`||` 与 `&&` 列表、`if` 条件、`!` 前缀不触发，这些位置仍需显式分支，见第 4、7 节。

## 2. local 声明与赋值拆两行

```bash
# Don't.
f() {
  local out="$(false)" || echo "失败分支 rc=$?"
  echo "out=[$out]"
}
f
```

观察：失败分支永不触发，打印 `out=[]` 并继续；`set -e` 下函数同样存活（返回 0）。shellcheck 0.9.0 对此不报（素材核实）。

```bash
# Do.
f() {
  local out
  out="$(false)" || echo "失败分支 rc=$?"
}
```

观察：失败分支触发并取得 rc=1；命令成功时 `out` 正常拿到输出。

机理：`local` 是内置命令而非语法结构。求值顺序：先求值命令替换拿到输出与状态，再执行"声明加赋值"这条命令，`local` 自身退出码只反映声明是否成功（恒 0）。`||` 与 `set -e` 看到的都是这个 0，替换状态在赋值完成前被丢弃。拆两行后 `out=$(...)` 是普通赋值语句，退出码等于替换状态。变体：`declare`、`readonly`、`export` 同行赋值有同样问题。

## 3. 管道匹配先捕获，再 grep -q

```bash
# Don't.
set -o pipefail
seq 1 200000 | grep -q '^1'
```

观察：3/3 次 rc=141（128+13，SIGPIPE）；1 万行以内实测 rc=0。匹配本身成功，非零来自上游被 SIGPIPE 杀死。输出越大越必然，慢 CI 必现。

```bash
# Do.
set -o pipefail
data="$(seq 1 200000)"
grep -q '^1' <<<"$data"
```

观察：3/3 次 rc=0。

机理：管道两侧是两个并发进程。`grep -q` 读到匹配行立即退出、不再消费管道；上游下一次 write 得 EPIPE，内核递 SIGPIPE(13)，上游以 141 死亡。pipefail 取"管道中最后一个非零状态"，141 覆盖 grep 的 0。该失败只在调度时序恰好让上游晚于 grep 退出时出现，与数据内容无关。变体：`head -1`、`awk 'NR==1{exit}'`、任何提前退出的下游。流式大输出场景改用进程替换 `grep -q '^1' < <(cmd)`，绕开管道退出码。

## 4. `|| true` 只放行确实可忽略的命令

```bash
# Don't.
set -e
deploy || true
echo "继续 rc=$?"
```

观察：`deploy`（以 `false` 代替）失败后照常打印"继续 rc=0"。`set -e` 不触发，`$?` 里不再有任何失败信息，失败类型不可分辨。

```bash
# Do.
set -e
rc=0
deploy || rc=$?
(( rc == 0 )) || { printf >&2 'deploy 失败 rc=%s\n' "$rc"; exit "$rc"; }
```

观察：捕获 rc=1，诊断走 stderr，脚本以捕获到的状态终止；意外失败不再得到 0 退出码。

机理：`cmd || true` 求值时 `cmd` 失败后执行 `true`，列表整体状态为 `true` 的 0，`set -e` 因此不触发，调用方拿到的也是 0。显式捕获（`cmd || rc=$?`）把状态留在变量里，由分支决定放行还是携带状态上报。

## 5. 守卫匹配后置条件

```bash
# Don't.
p="/var/log/app"              # 实际是个目录
[[ -e $p ]] || exit 2
tail -n 20 "$p"               # 要的是日志文件
```

观察：`[[ -e 目录 ]]` 为真放行，`tail` 报 Is a directory，失败后移到读取点。

```bash
# Do.
p="/var/log/app"
[[ -f $p ]] || { printf >&2 '缺日志文件: %s\n' "$p"; exit 2; }
tail -n 20 "$p"
```

观察：`[[ -f 目录 ]]` 为假，读取前干净退出并携带路径。

机理：守卫语义由谓词决定：`-e` 是"存在"（目录、fifo、设备都真），`-f` 才是"常规文件"，`-d` 是"目录"，`-s` 是"非空"。后置条件是"可读的日志文件"，守卫用了更宽的 `-e`，失败后移。

`mkdir -p` 的退出码同样不担保落点形态，两个方向均实测：`$out` 为指向已删目标的 symlink 时，`[[ -e $out ]]` 为假触发修复分支，`mkdir -p` 却报 File exists rc=1，修复被陈旧条目卡死，`set -e` 下死在离根因很远的位置；反过来，对已存在但不可写的目录 `mkdir -p` 返回 0，失败延迟到写入点才暴露。悬挂 symlink 在 macOS/BSD 上的行为与 Linux 相反（素材记录：返回 0，本机未复现），以目标环境实测为准。需要修复目录时先清陈旧条目：`[[ -d "$out" ]] || { rm -f "$out"; mkdir -p "$out"; }`。

## 6. case 取值分支先验 `$#`

```bash
# Don't.
set -u
case "$1" in
  -o) val="$2" ;;
esac
```

观察：以 `-o` 结尾调用（flag 在末尾无值）报 `line 4: $2: unbound variable`，脚本文件运行实测 rc=1（`bash -c` 字符串求值形式才是 127）。诊断指向 case 内部，调用方拿到的不是用法提示。

```bash
# Do.
set -u
case "$1" in
  -o) [[ $# -ge 2 ]] || { printf >&2 '%s 需要一个值\n' "$1"; exit 2; }
      val="$2" ;;
esac
```

观察：flag 缺值时打印 `-o 需要一个值` 并以 rc=2 终止；带值时正常取到。

机理：位置参数在命令行解析期确定；`case` 分支体与普通命令一样在执行期展开 `$2`，`set -u` 把"展开未绑定参数"变成致命错误。flag 是否带值是调用约定，只有 `$#` 能在展开前验出来。

## 7. ERR trap 限定在 helper，不常驻 caller

```bash
# Don't.
set -E
trap 'echo "失败: $BASH_COMMAND"' ERR   # caller 常驻，全脚本生效
helper() { false; echo "helper 完成"; }
helper
```

观察：trap 在 helper 内部的 `false` 处触发（`BASH_COMMAND=[false]`），helper 照常打印"helper 完成"并以 rc=0 返回，caller 对内层失败无感知。trap 体带 `exit 1` 时脚本以 trap 体退出值结束（实测 rc=1，而非函数返回的 3）。`||` 与 `if` 条件上下文会压制 ERR trap：实测 `helper || rc=$?` 时 trap 不触发、rc=3 脚本存活。同一个失败，触发与否取决于调用写法。

```bash
# Do.
set -E
helper() {
  trap 'echo >&2 "fetch 失败"; exit 3' ERR   # 只针对下面这一条
  fetch                                      # 可中断命令
  trap - ERR
}
helper
```

观察：打印"fetch 失败"并以 rc=3 终止；trap 圈内失败才上报，圈外恢复原状。

机理：trap 注册在进程级，同一 sigspec 只有一份；`set -E` 让 ERR trap 被 function 调用继承，helper 内任何命令都执行 caller 的 trap 体。协议化返回码必须显式接住（`rc=0; cmd || rc=$?`），善后 trap 的作用域与它保护的那条命令同层。

## 8. trap 串用单引号，临时文件配 mktemp

```bash
# Don't.
trap "rm -f '$TMP'" EXIT     # 注册时 $TMP 还没值
TMP=$(mktemp); : > "$TMP"
work
```

观察：退出时执行 `rm -f ''`，无声失败，mktemp 创建的临时文件泄漏。内层不加引号的 `trap "rm -f $TMP" EXIT` 同样无声泄漏：展开成零操作数的 `rm -f`，GNU coreutils 下 `-f` 使其静默 rc=0。

```bash
# Do.
trap 'rm -f "$TMP"' EXIT     # 触发时才取当前值
TMP=$(mktemp); : > "$TMP"
work
```

观察：退出时临时文件已删除。

机理：trap 的参数是将来执行的命令串，bash 只在注册语句求值时记录它。双引号让 `$TMP` 在注册那一刻展开（当时的值，可能为空或旧值）；单引号把展开推迟到触发时。变体：循环里重复注册时，双引号会把每轮旧值固定进同一条 trap。

## 9. usage 文本与头部注释解耦

```bash
# Don't.
#!/usr/bin/env bash
# sync.sh SRC DST —— 同步文件
# 选项: -h 显示本帮助
case "${1:-}" in
  -h|--help) grep '^# ' "$0" | sed 's/^# //'; exit 0 ;;
esac
```

观察：`-h` 原样打印那两行注释。此后任何人改注释措辞或删一行，都改变 `--help` 输出以及解析该输出的调用方行为。

```bash
# Do.
usage() {
  cat <<'EOF'
sync.sh SRC DST —— 同步文件
EOF
}
case "${1:-}" in
  -h|--help) usage; exit 0 ;;
esac
```

观察：帮助文本只在 `usage()` 一处定义；注释恢复为纯注释，改动不影响运行时行为。

机理：脚本把自己的源文件当数据读（`grep "$0"`），注释行同时承担两种角色：对解析器是惰性文本，对运行时输出是内容。单一角色的文本（帮助归 here-doc、注释归注释）才能各自独立修改。

## 10. 诊断走 stderr，退出码有含义

```bash
# Don't.
check() { [[ -f $1 ]] || { echo "missing: $1"; return 0; }; }
out=$(check /no/such 2>/dev/null)
```

观察：rc=0，诊断"missing: /no/such"被捕获进 `out` 当数据，stderr 侧毫无痕迹。`exit 0` 的变体更糟。调用方的 `&&` 与 `set -e` 视为成功，失败完全不可见。

```bash
# Do.
check() { [[ -f $1 ]] || { printf 'missing: %s\n' "$1" >&2; return 2; }; }
out=$(check /no/such 2>/dev/null); echo "rc=$? out=[$out]"
```

观察：rc=2、`out` 为空，诊断落在 stderr；数据通道干净，退出码可判成败。

机理：三条通道各司其职：stdout 承载数据、stderr 承载诊断、`$?` 承载状态。`$(...)` 与管道只接 stdout，诊断混进 stdout 会污染数据流；退出码 0 成功、非零失败（约定 1 一般错误、2 用法错误），调用方的所有错误判断都建立在这个约定上。

## 11. 展开一律加引号，空值显式化

```bash
# Don't.
rm -rf "$base/$UNSET_SUB"     # UNSET_SUB 未定义时展开成 "$base/"
printf '[%s]' $msg            # msg="a   b" 被切词
```

观察：`UNSET_SUB` 为空时展开成 `$base/`，rc=0 静默删光 `$base` 下全部内容；未加引号的 `$msg` 输出 `[a][b]`，空白边界丢失。

```bash
# Do.
rm -rf "$base/${UNSET_SUB:?必填}"
printf '[%s]' "$msg"
```

观察：空值在展开处即报 `UNSET_SUB: 必填` 并中止该行（脚本文件运行实测 rc=1），`$base` 下内容完好；加引号后输出 `[a   b]` 保真。可缺省场景用 `${VAR:-default}` 给出显式回退。

机理：简单命令求值链：参数展开，未加引号的展开结果按 IFS 切词（连续空白折叠），再做路径名展开；引号在展开阶段就标记该字段免切词免 glob。空值展开则整体消失，参数形状悄悄改变。`${VAR:?msg}` 对空与未绑定报错并使非交互 shell 立即终止。变体：`array=($(ls))` 依赖同一条切词链，实测含空格文件名时拆出 10 段，`mapfile -t arr < <(ls)` 得 8 段；需要数组一律 `mapfile -t` 或 `read -r -a`。命令替换用 `$(...)` 不用反引号；输出格式化用 `printf '%s\n'`，数据不进格式串。

## 12. 转发参数只用 `"$@"`

```bash
# Don't.
inner() { echo "n=$#"; }
fwd() { inner $*; }
fwd "a b" c
```

观察：`inner` 收到 3 个参数（n=3），`"a b"` 被切词拆开。

```bash
# Do.
inner() { echo "n=$#"; }
fwd() { inner "$@"; }
fwd "a b" c
```

观察：n=2，边界原样传递。

机理：`"$@"` 是特殊展开，每个位置参数生成一个独立字段，与 IFS 无关；`"$*"` 把全部参数用 IFS 首字符连接成一个字段；不带引号的 `$@` 与 `$*` 先连串再切词。三形态实测：`"$@"` 得 2、`$*` 得 3、`"$*"` 得 1。

## 13. 引与不引是语义选择

```bash
# Don't.
d=/tmp/work                    # 里面有 a.txt
rm -f "$d/*"
```

观察：rc=0 静默，`a.txt` 原样保留，删除的是名为 `*` 的字面路径。语法完全合法，`bash -n` 与 shellcheck 0.9.0 全放行（素材核实）。

```bash
# Do.
d=/tmp/work
rm -f "$d"/*
```

观察：glob 展开，`a.txt` 被删除。

机理：引号保护字面值，glob 段需要展开，两者是语义选择。目录段加引号防切词，glob 段保持裸露让 shell 展开；把整个模式都引起来会把 glob 变成字面文件名。此类错误静态工具查不出，只能靠理解引号的求值时机。

## 14. 遍历文件不用 `$(ls)`

```bash
# Don't.
for f in $(ls dir); do cp "$f" backup/; done
```

观察：`dir` 含 `my file.txt` 时循环体收到 `my`、`file.txt` 多次不存在的路径（本机实测拆段复现）；含 glob 字符的文件名还会被再展开一次。

```bash
# Do.
for f in dir/*; do cp "$f" backup/; done
```

观察：每个文件迭代一次，完整路径直达 `cp`；目录为空且未设 `nullglob` 时 `f` 为字面量 `dir/*`，需要消除假迭代时 `shopt -s nullglob`。

机理：`$(ls)` 的输出供人阅读，进入 bash 后被字段拆分与 glob 二次处理，文件名不是原子单位。glob 由 shell 直接在文件系统上匹配，每个匹配是一个完整参数。递归或跨目录场景用 `find … -print0 | xargs -0`，NUL 分隔符不可能出现在路径里。

## 15. 名字单一来源，打开前断言

```bash
# Don't.
conf="/etc/app/confg.json"     # 真实文件是 config.json
source "$conf"
```

观察：`bash -n` rc=0 放行；shellcheck 0.9.0 对字面量内容同样无检查（素材核实，模式检查不持有真实文件名清单）。失败延迟到运行时报 No such file。

```bash
# Do.
conf="${APP_DIR}/config.json"  # 名字从上游单一来源派生，不手抄
[[ -f $conf ]] || { printf >&2 'missing: %s\n' "$conf"; exit 2; }
source "$conf"
```

观察：名字收敛到单一来源后没有手抄面；存在性在打开前验证，失败信息携带完整路径。

机理：shell 求值链（展开、切词、执行）只处理字符序列，不解析其指向；引号保证的只是"作为一个词完整传递"。`bash -n` 只做语法解析，shellcheck 做模式级检查，都不持有真实文件名清单，字面名字写错时整条链畅通，直到打开文件才失败。必须手写路径时，打开前用 `[[ -f ]]` 或 `[[ -d ]]` 验证并携带路径报错。

## 16. 不可信输入进 sed 替换串先转义

```bash
# Don't.
v='a/b'                        # 来自用户或上游数据
sed "s/x/$v/" <<< x
```

观察：rc=1，sed: unknown option to `s'。`/` 提前终止 `s` 命令。`v='a&b'` 时不报错但输出 `axb`（`&` 被当"整段匹配"展开）。

```bash
# Do.
v='a/b'
e=$(printf '%s' "$v" | sed 's|[&\\|]|\\&|g')   # 转义 \ & |
sed "s|x|$e|" <<< x                             # 输出 a/b
```

观察：rc=0，输出 `a/b`；对 `a/b&c\d` 实测转义后替换输出 `a/b&c\d`。

机理：替换串里 `\`、`&`、分隔符是语法字符：`&` 指代整段匹配，`\` 是转义前缀，分隔符提前终止 `s` 命令。转义顺序先 `\` 再 `&` 再分隔符，`s|[&\\|]|\\&|g` 一步完成（GNU sed 4.9 实测）。用 `|` 作外层分隔符时 `/` 无需转义，少一类字符。附注：bash 5.2 默认开启 patsub_replacement，`${var//pat/rep}` 的替换串里 `&` 同样指代匹配（本机实测 `${s//a/$v}` 在 `v='x&y'` 时得 `xayxayxay`），引号包裹的替换部分豁免（实测得字面 `x&yx&yx&y`），纯 bash 替换要同样转义 `&`。

## 17. `$()` 内的 exit 只杀子 shell

```bash
# Don't.
set -e
gen() { echo "部分输出"; exit 1; }
echo "结果: $(gen)"
echo "仍然执行到这里"
```

观察：打印"结果: 部分输出"与"仍然执行到这里"，脚本 rc=0。`gen` 的 `exit 1` 在替换内只杀子 shell；替换嵌在 `echo` 参数里，其状态被 `echo` 的 0 覆盖，`set -e` 不可见。

```bash
# Do.
set -e
gen() { echo "部分输出"; return 1; }
r="$(gen)"
```

观察：在赋值行以 rc=1 终止；裸赋值让替换状态成为命令状态。无 `set -e` 时改用 `r="$(gen)" || { echo >&2 "gen 失败"; exit 2; }`，实测以 rc=2 终止。

机理：`$(...)` fork 子 shell，`exit N` 只终止该子 shell，父进程收到"到此为止的输出"并继续。状态是否可见取决于语法位置：替换是整条命令（裸赋值）时状态赋给该命令；替换嵌在更大的命令（`echo` 参数、`local`、管道中间）时被外层命令的状态覆盖。约定：子 shell 辅助逻辑用 `return` 报告状态，调用侧裸赋值加显式分支承接。

## 18. 管道右侧 while 在子 shell 中运行

```bash
# Don't.
sum=0
seq 3 | while read -r n; do sum=$((sum+n)); done
echo "sum=$sum"
```

观察：sum=0，循环内的累加发生在子 shell 的变量副本上。

```bash
# Do.
sum=0
while read -r n; do sum=$((sum+n)); done < <(seq 3)
echo "sum=$sum"
```

观察：sum=6。

机理：管道每段是独立子 shell（fork），右侧 `while` 里的 `sum` 是副本，子 shell 退出时副本销毁。`done < <(cmd)` 进程替换让 `while` 留在当前 shell、stdin 接替换输出。`shopt -s lastpipe` 也能让管道末段留在当前 shell（本机实测 sum=6），但它改变的是执行位置，作用域规则不变，首选进程替换。

## 19. 算术自增的退出码

```bash
# Don't.
set -e
i=0
((i++))
echo "不可达"
```

观察：`i` 为 0 时 `((i++))` 求值结果为 0，退出码 1，`set -e` 在此终止脚本（实测 rc=1）；`i=5` 时实测存活。

```bash
# Do.
set -e
i=0
i=$((i + 1))
```

观察：赋值语句退出码恒 0。

机理：`(( ))` 是独立命令，退出码等于算术求值结果：结果非零得 0，结果为零得 1。`i++` 是后置自增，表达式返回旧值，首轮自增在 `set -e` 下必然中断。同类：`((count++))`。

## 20. 用 bash 运行 bash 脚本

```bash
# Don't.
sh deploy.sh     # 脚本 shebang 是 bash，含 [[ ]]、数组、进程替换
```

观察：WSL 的 `sh` 是 dash，报 `line 2: [[: not found`，整个 if 块被跳过，脚本仍以 rc=0 结束，失败是静默的。

```bash
# Do.
bash deploy.sh   # 或 ./deploy.sh，让 shebang 生效
```

观察：bash 语义下 if 体正常执行。

机理：`sh` 在多数发行版是 dash 的符号链接；显式调用 `sh` 时 shebang 被忽略。bash 专属语法（`[[ ]]`、数组、`< <()`、`${var,,}`）在 dash 下要么报错要么静默跳过。

## 21. 脚本保存为 LF 行尾

```bash
# Don't. （Windows 编辑器保存成 CRLF 的脚本）
#!/usr/bin/env bash
set -e
var=y
[[ $var == y ]] && echo match
exit 0
```

观察：直接执行报 `env: 'bash\r': No such file or directory`，rc=127。改用 `bash s.sh` 运行则 `set -e\r` 报 invalid option，严格模式静默失效；`exit 0\r` 报 numeric argument required，rc=2。

```bash
# Do.
# 仓库根 .gitattributes 写一行:
# *.sh text eol=lf
# 应急清理已有 CRLF:
tr -d '\r' < s.sh | bash
```

观察：LF 脚本在 WSL bash 5.2.37 下行为与源码一致。

机理：CR 不属于 bash 语法，落在行尾就并进最后一个词：shebang 行的 `bash\r` 让内核找不到解释器；`set -e\r` 不再是合法选项；`exit 0\r` 的参数变成 `0\r`。部分写法（如纯 `echo`）只是把 `\r` 带进输出，看起来正常，问题延迟暴露。

## 22. read 带 -r 并守住末行

```bash
# Don't.
while read l; do echo "[$l]"; done < in.txt
```

观察：`in.txt` 含 `a\tb` 一行加末行 `b`（无结尾换行）时，实测输出 `[atb]`：反斜杠被吞，末行丢失。

```bash
# Do.
while read -r l || [[ -n $l ]]; do echo "[$l]"; done < in.txt
```

观察：实测输出 `[a\tb]` 与 `[b]`。

机理：`read` 默认把反斜杠当转义符处理，`-r` 关闭该行为。`read` 对无结尾换行的最后一行返回非零，`|| [[ -n $l ]]` 在非零但读到内容时继续处理。

## 23. `$(...)` 剥掉结尾换行

```bash
# Don't.
content=$(cat cfg)             # cfg 以换行结尾
printf '%s' "$content" > cfg
```

观察：写回后 cfg 少了结尾换行，下次 diff 与校验和不一致。实测 `out=$(printf 'a\nb\n')` 后 `${#out}` 为 3 而非 4。

```bash
# Do.
content=$(cat cfg; printf x)
content=${content%x}
printf '%s' "$content" > cfg
```

观察：结尾换行原样保留（哨兵字符法）。

机理：命令替换在替换发生前剥掉输出结尾的全部换行（实测 `$(printf 'x\n')` 长度为 1）。需要逐行处理用 `mapfile -t`，需要保字节写回用哨兵字符法。
