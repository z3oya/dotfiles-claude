---
name: baidu-pan
description: "百度网盘文件管理工具：浏览、搜索、上传/下载（多线程+断点续传）、文件管理（复制/移动/重命名/删除）。授权需 BAIDUDISK_APPKEY 和 BAIDUDISK_SECRETKEY，支持 token 自动刷新。"
---

# 百度网盘

百度网盘 API 全功能文件管理工具。

## Script

```bash
BPAN="uv run .agents/skills/baidu-pan/baidu-pan.py"
```

## 前提

- 环境变量 `BAIDUDISK_APPKEY` 和 `BAIDUDISK_SECRETKEY`（已在 `.bashrc` 中配置）
- 环境变量 `BAIDUDISK_TOKEN_FILE`（token 文件路径，必须设置）
- 环境变量 `BAIDUDISK_DOWNLOAD_DIR`（下载目标目录，默认 `~/Downloads/BaiduPan/`）
- 仅 auth 和 token 刷新时需要 APPKEY/SECRETKEY，日常使用无需凭证
- 首次使用需要运行 `auth` 完成 OAuth 授权（用户码方式）

## Token

授权后 token 保存到 `~/.baidu_token.json`，有效期 30 天。过期后自动使用 refresh_token 刷新，无需重新授权。dlink 有效期 8 小时。

## 命令一览

| 命令 | 说明 |
|------|------|
| `auth` | Get user code for OAuth |
| `auth-token` | Exchange device code for token (after user authorizes) |
| `info` | 用户信息 + 网盘容量 |
| `list` | 列出目录 |
| `find` | 递归展开子目录 |
| `search` | 按关键词搜索文件 |
| `dl` | 下载文件（支持断点续传 + 多线程） |
| `bg` | 后台下载（默认 4 线程） |
| `jobs` | 查看后台下载状态 |
| `mkdir` | 创建目录 |
| `cp` | 复制文件 |
| `mv` | 移动文件 |
| `rename` | 重命名文件 |
| `rm` | 删除文件或目录 |
| `upload` | 上传本地文件 |

## 用户信息

```bash
$BPAN info
```

## 浏览与搜索

```bash
$BPAN list "/路径"          # 列出目录
$BPAN list /                 # 根目录
$BPAN find "/路径"           # 递归展开，max_depth 默认 5
$BPAN search "关键词"        # 全网盘搜索
$BPAN search "关键词" "/范围" # 指定目录搜索
```

## 下载

```bash
$BPAN dl "/文件路径"         # 单线程，支持断点续传
$BPAN dl "/文件路径" 4       # 4 线程并行下载
$BPAN bg "/文件路径"         # 后台下载，默认 4 线程
$BPAN bg "/文件路径" 8       # 指定 8 线程
$BPAN jobs                   # 查看后台下载状态和进度
```

单线程模式下中断后重新执行同一命令自动续传。多线程模式不支持续传。
**大文件（>50MB）必须使用 `bg` 后台下载**，避免阻塞主会话。

| 文件大小 | 方式 | 说明 |
|----------|------|------|
| < 50MB | `dl` | 前台下载（可指定线程数） |
| ≥ 50MB | `bg` | 后台多线程下载，用 `jobs` 跟踪 |

当使用 subagent 执行下载时，让 subagent 用 `bg` 启动，主 agent 用 `jobs` 轮询状态。

## 文件管理

```bash
$BPAN mkdir "/新目录"
$BPAN cp "/源文件" "/目标目录/新名"    # 复制
$BPAN mv "/源文件" "/目标目录/新名"    # 移动
$BPAN rename "/文件路径" "新文件名"
$BPAN rm "/文件或目录"
```

## 上传

```bash
$BPAN upload 本地文件.txt                    # 上传到根目录
$BPAN upload 本地文件.txt "/目标目录"        # 上传到指定目录
```

大文件自动分片（4MB/片），三步上传：precreate → 分片上传 → create 合并。
