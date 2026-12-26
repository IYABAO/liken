---
title: liken 知音 · 存在性核验台
emoji: 🎯
colorFrom: green
colorTo: blue
sdk: gradio
sdk_version: 6.28.0
app_file: app.py
pinned: false
license: mit
---

# liken 知音 · 网页核验台

liken Skill 的可选图形界面：在浏览器里对书 / 音乐 / 电影 / 剧集做**存在性核验**，
与命令行 `skills/liken/scripts/recommend.py` 共用同一套核验逻辑与输出口径。

> 本页面只回答「这个作品在公开数据库里是否真实存在」（`found` / `not_found` /
> `unavailable` 三态）。liken 的核心能力——品味画像、同域 7+ 候选、跨域推荐与
> 「为什么像」——由 LLM 在 Agent Skill 中完成，不在本页面伪造。

## 本地运行

```bash
# 在仓库根目录
pip install -r liken-demo/requirements.txt
python liken-demo/app.py
# 国内网络访问 OpenLibrary / iTunes / Wikidata / TVmaze 时：
#   HTTPS_PROXY=http://127.0.0.1:10809 python liken-demo/app.py
```

浏览器打开 <http://127.0.0.1:7860>。

- **单条核验**：输入名称、选择类型、调整命中条数，查看来源与命中明细。
- **批量核验**：每行一个候选（空行与 `#` 注释忽略），一次核验 7+ 候选，
  给出 `total/found/not_found/unavailable` 汇总、明细表和可复制的 Markdown 自查表。
- `unavailable` 表示接口暂不可达（`exists=null`），**不能**据此判定作品不存在。

## 目录结构

| 文件 | 职责 | 是否依赖 gradio |
|---|---|---|
| `app.py` | Gradio UI 与事件绑定（单条 / 批量两个 Tab） | 是 |
| `webcore.py` | 输入解析、调用核验、HTML/Markdown 渲染与转义；零第三方依赖 | 否 |

`webcore.py` 按以下顺序查找核验脚本：① 仓库内
`skills/liken/scripts/recommend.py`（本地开发 / CI，单一事实源）；
② 本目录 `recommend.py`（HF Space 自包含部署副本）。

测试位于仓库 `tests/test_demo_webcore.py`，只测 `webcore`，因此 CI 无需安装 gradio：

```bash
python -m unittest discover -s tests -v
```

## 部署到 Hugging Face Space（需本人登录，Agent 不代发布）

1. 在 <https://huggingface.co/new-space> 新建 Space，SDK 选 **Gradio**，
   名称如 `liken-existence-check`，可见性按需要选择。
2. 在仓库根把核验主脚本复制到本目录（`webcore` 找不到仓库 `skills/` 时会回退加载
   同目录副本；该副本已被 `.gitignore` 忽略，不入库、不与主脚本漂移）：

   ```powershell
   Copy-Item skills\liken\scripts\recommend.py liken-demo\recommend.py
   ```

3. 把 `liken-demo/` 目录内容（`app.py`、`webcore.py`、`recommend.py`、
   `requirements.txt`、`README.md`）作为 Space 仓库**根目录**上传；
   本文件顶部的 frontmatter 已声明 `sdk: gradio` 与 `app_file: app.py`。
4. `requirements.txt` 锁定 `gradio>=6.0,<7`（在 gradio 6.28.0、Python 3.12 实测）。
5. 若 Space 运行时访问四个公开 API 超时，可在 **Settings → Variables and secrets**
   配置 `HTTPS_PROXY`（自建代理）；公共 HF Space 通常可直连这些 API。
6. 部署完成后把 Space URL 回填到主 README 的「已发布平台」表。

> 说明：2026-12-26 本轮只交付可本地运行、全仓 35 个离线测试（其中网页核心层 17 个）
> 与部署物料的代码，未实际上传 HF（需要 HF 登录与对外发布授权，属用户本人动作）。
