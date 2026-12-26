# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `liken-demo/` 新增 Gradio 网页核验台（单条 + 批量两个 Tab）：复用 `recommend.py` 同源核验，三态结果卡片、四源字段渲染、批量汇总与可复制 Markdown 自查表；核心 `webcore.py` 零第三方依赖并做 HTML 转义，配套 `tests/test_demo_webcore.py` 17 个离线用例；README 增加运行入口与 HF Space 部署说明
- `recommend.py` 新增 `--batch-file`（`-` 读 stdin）与 `--format table`：一次核验 7+ 候选，输出 `total/found/not_found/unavailable` 汇总、批量 JSON 或可直接贴文档的 Markdown 表；单个候选不可达不中断其余候选
- `recommend.py` 输出新增 `status`（`found` / `not_found` / `unavailable`）与 `error.retryable`，上层可区分“接口不可达”和“查无此作品”
- `tests/test_recommend.py`：离线契约测试覆盖单条、批量、表格、不可达隔离、空文件与参数互斥（共 15 个）
- GitHub Actions CI：`compileall` + `unittest`

### Changed
- 网络异常时输出 `exists: null`、`hits: []`、`source`、`error`，不再只给一条 note

### Fixed
- `movie` / `show` 核验现在遵循全局 `--limit`：movie 放大 Wikidata 候选池后再按 `description` 过滤并截断、show 对 TVmaze 结果客户端截断（此前二者忽略 `--limit`，分别固定返回 5 / 3 条）；新增 3 个回归用例，全量测试由 15 增至 35（含网页核心层 17 个）
- `movie` 核验真正按 `description` 判别电影：同名维基属性/小说/软件/原声带不再算作命中（实测 `movie "Inception"` 曾把 "date of establishment" 排在第一），新增 `filtered_out` 记录被过滤条数；补 2 个离线契约测试（共 7 个）

## [0.3.0] - 2026-09-26

### Added
- 同域候选从 3 条放大到至少 7 条（用户校验样本量）
- 输出改表格化：候选｜它是什么｜为什么像｜上手难度｜质量信号
- 新增"入门路径"：先从这一个开始 → 再读那个
- 新增总标签：给这组品味起有记忆点的名字
- 领域按用户输入动态分块，不再预设书影音
- skill-card.md 发布卡片
- EVAL-REPORT.md 最终评测报告（NVIDIA 5 维 90/100、agent-creator 7 维 70/70、自有 6 维 12/12）

### Changed
- 跨域每类固定 3 个（稳妥 2 + 冒险 1）
- tags 去掉 books/movies/music 预设感，改为通用 recommendation
- 质量自查清单更新到 11 项

### Fixed
- 无（v0.2.3 已清理 TasteDive / Google Books / iTunes movie 不可用接口）

## [0.2.3] - 2026-09-25

### Removed
- TasteDive（Cloudflare 403 拦截）
- Google Books（429 限流）
- iTunes movie（恒返 0，不可靠）

### Added
- OpenLibrary 书存在性核实
- iTunes Search 音乐存在性核实
- Wikidata 电影存在性核实（按 description 含 "film" 区分同名）
- TVmaze 剧集存在性核实（备用）

## [0.2.0] - 2026-09-24

### Added
- 跨域品味画像核心流程
- 3 轮自进化评测循环（v0.2.0=9 → v0.2.1=11 → v0.2.2=12）
- 稳妥款/冒险款分档
- NEVER 清单

## [0.1.0] - 2026-09-23

### Added
- 基础书影音推荐
- TasteDive + OpenLibrary 初版召回
