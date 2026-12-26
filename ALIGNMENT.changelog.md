# CHANGELOG 对齐文档

> 参考自 Keep a Changelog 1.1.0 规范

目标：让每个版本的显著变更可追溯、可链接。

原则：

- changelog 为人而写，只记显著变更
- 每个已发布版本都应有条目

## 1. 文件与结构

```
# Changelog

本项目所有显著变更记录于此。

## [Unreleased]

## [1.0.0] - 2017-06-20

## [0.3.0] - 2015-12-03

[0.3.0]: https://github.com/user/repo/compare/v0.2.0...v0.3.0
```

- 文件位于仓库根目录 `CHANGELOG.md`
- 最新版本在最前，倒序
- `## [Unreleased]` 段在顶部常驻，累积未发布变更
- `## [版本号] - YYYY-MM-DD` 作为发布节标题，日期为发布日
- `[版本]: <compare URL>` 可选尾注链接节，指向版本间 diff
- tag 发布时，把 Unreleased 条目转入新版本节

## 2. 分组

| 类型 | 语义 |
|---|---|
| Added | 新功能 |
| Changed | 对现有功能的变更 |
| Deprecated | 即将移除的功能 |
| Removed | 已移除的功能 |
| Fixed | 缺陷修复 |
| Security | 安全漏洞修补 |

- 同类变更归入 `### <类型>` 分组
- 条目用 `-` 列表

## 3. 版本与 SemVer

- 文件头部声明是否遵循 SemVer
- 遵循时按变更类型升版：
  - 破坏性变更 -> MAJOR
  - 新功能 -> MINOR
  - 缺陷修复 -> PATCH
- 类型-版本对应与 `COMMIT_RULES` 保持一致

## 4. yanked 版本

- 误发的版本保留条目，标题后加 `[YANKED]` 并说明原因：

```
## [0.0.5] - 2014-12-13 [YANKED]
```

## 5. 示例

```
## [1.1.0] - 2026-10-11

### Added

- 支持嵌套 glob 模式

### Fixed

- 修复请求竞态导致的乱序响应
```

反例：把 `git log` 原样粘贴为版本条目 / 版本节无日期 / Unreleased 内容未随发版转移。

## 6. 打 tag 前自检

1. Unreleased 条目已全部转入当天日期的新版本节？
2. 条目已按六类归组？
3. 版本号符合文件头部的 SemVer 声明？
4. 条目均为显著变更，且不是直接按照 `git log` 的复述？
