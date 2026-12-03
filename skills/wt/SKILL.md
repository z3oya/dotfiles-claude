---
name: wt
description: 管理 git worktree 与 Windows Terminal tab：列出全部 worktree、在新 tab 打开已有的、新建 worktree 并打开、安全移除、环境自检。仅支持 Windows Terminal 与 PowerShell 7。
---

# /wt

## 环境

仅 Windows Terminal 与 PowerShell 7。依赖 PATH 上的 wt、git、pwsh。

## 用法（固定模板，help 与 ? 直接输出本块）

```
用法: /wt <子命令|模糊词>

  /wt | /wt ls           列出 worktree（编号模板）
  /wt open [词]          打开；缺参出编号列表选择
  /wt new <branch> [from <base>]
                         新建并打开；基点默认当前分支顶端
  /wt rm [词] [--force]  安全移除；脏树拒绝并列出改动
  /wt doctor             环境自检
  /wt ? | /wt help       本用法
  开关: --claude  --title <t>  --color <#hex|auto|off>  --profile <名>
```

? 与 help 在模糊匹配之前拦截，保证 /wt help 永远打印用法而不会被当成 worktree 查询。

## 脚本分工

全部确定性操作由脚本执行，输出 JSON。模型解析 JSON 后按模板回复，版式零自由度：

```
pwsh -NoProfile -File C:\Users\Q\.claude\skills\wt\wt.ps1 <list|doctor|open|new|rm> [参数]
```

| 子命令 | 参数 |
|---|---|
| list | 无 |
| doctor | 无 |
| open | -Path <路径> [-Title t] [-Color #hex\|auto\|off] [-ProfileName 名] [-Claude] [-DryRun] |
| new | -Branch <branch> [-Base <base>] [-Template <模板>] [-Path <绝对路径>] [-Title t] [-Color ...] [-ProfileName 名] [-Claude] [-DryRun] |
| rm | -Path <路径> [-Force] [-DryRun] |

模型职责：把中文、缩写、省略词解析为子命令与参数；模糊匹配目录名与分支名，子串匹配，大小写不敏感；按下文模板渲染回复；与用户交互选择。

## 列表模板（/wt、/wt ls、选择场景共用）

```
repo: {repo名} ({n} worktrees)
  1  {名称}  {完整路径}  clean
* 2  {名称}  {完整路径}  dirty ({改动文件数})
```

- 五列固定：序号、当前标记、名称、路径、状态
- 星号标记当前所在的树
- 名称取 worktree 目录名；状态列取 JSON 的 dirty 字段，dirty 为 null 时显示 missing
- 按名称字母序编号
- 列表后固定附一句：回复编号或名称打开

## 选择规则

1. /wt open 缺参：输出全量编号列表，用户回复编号或名称后直接打开，无需重新调用 /wt
2. 模糊匹配唯一命中：跳过列表直接打开
3. 多命中：同一模板只列命中项
4. 零命中：回复 无匹配 并附全量列表，零副作用
5. 用户回复编号时先重跑 list 核对，防列表过期
6. 回复 q 取消

## open

模型把匹配结果解析为精确路径后调用脚本 open。标题默认 branch slug；颜色默认 auto 映射：feature 蓝 #0C789D，fix 与 hotfix 红 #C50F1F，chore 与 docs 灰 #6B6B6B，其余无色；映射表在脚本顶部，可改。

pwsh profile 探测顺序：

1. 显式 -ProfileName 参数
2. settings.json 的 defaultProfile 对应 profile，且 commandline 含 pwsh 或 source 含 PowershellCore
3. profiles 列表中首个满足同条件的 profile
4. 全部落空时省略 -p

profile 只决定外观，tab 的 shell 始终由 commandline 指定为 pwsh 7。

tab 一律带原生参数 --reloadEnvironment 创建，该参数自 Windows Terminal 1.18 提供，底层调用 shell32 的 RegenerateUserEnvironment。环境从注册表与会话现场全新重建，零继承窗口或调用方进程变量。-Claude 时 commandline 为 pwsh -NoExit -NoLogo -Command claude，claude 退出后 shell 存活。

成功后回复一行已打开信息，含标题、颜色、claude 状态。脚本只报告 wt 退出码，tab 实际状态以用户所见为准。

## new

1. branch 缺失时直接追问一句，收到后继续
2. 基点：用户说了 from <base> 就传 Base；没说就省略，即当前分支顶端；HEAD detached 时基点为当前 commit，回复中注明
3. 落点由脚本决策：wt.pathTemplate 已设置或可从既有 worktree 家族推断时直接使用。两种状态脚本拒绝执行并要求用户决定，模型把 JSON 转述为提问：firstRun（首次建树，无 config 无家族）给出推荐模板 ..\{repo}-{slug} 与 examplePath 请求确认；mixedParents（家族落点不一致）询问落点，可把推荐值列为选项之一
4. 用户确认推荐或给出其他模板时，调用 new -Template <模板>，建树成功后模板写入该 repo 的 .git/config，此后不再询问。用户给出一次性具体位置时，调用 new -Path <绝对路径>，不写入 config
5. git 拒绝时原样转述 stderr：分支已存在请用户换名；分支已被其他 worktree 检出则提示改用 open
6. 成功后继续调用 open，继承用户给过的全部开关

## rm

1. 模糊匹配同 open，解析为精确路径后调用脚本 rm
2. 脏树拒绝并列出改动文件清单，--force 才放行；主检出树拒绝移除
3. 成功后脚本自动 prune。prune 失败不影响删除已成功的事实，模型按 JSON 的 pruned 与 warning 字段如实转述给用户。提醒用户手动关闭对应 tab
4. 报 unable to remove directory 时通常是某个 shell 停在该目录锁住了它：请用户关闭对应 tab 后重试

## 限制（相关场景主动向用户说明）

- Windows Terminal 无按标题聚焦或查重 tab 的 API：重复 open 同一 worktree 得到第二个 tab
- -w 0 落在当前虚拟桌面最近的 Windows Terminal 窗口
- rm 之后对应 tab 不会自动消失，需手动关闭
- doctor 上报 profile 探测来源；探测落空时省略 -p，外观用 WT 默认，shell 仍为 pwsh 7

## doctor

按脚本返回的环境事实回复：wt 版本与 PATH、settings.json 路径与 defaultProfile、profile 探测结果及来源、pwsh 路径与版本、当前 repo 与 pathTemplate 及其来源。
