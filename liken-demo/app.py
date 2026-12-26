#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""liken 知音 · 存在性核验台（Gradio Web UI）。

UI 层只负责收集输入、调用零依赖核心 ``webcore`` 并展示；
所有解析 / 调用 / 转义 / 汇总逻辑都在 webcore.py，可离线单测。

启动：
    pip install -r liken-demo/requirements.txt
    python liken-demo/app.py
    # 国内网络：
    #   HTTPS_PROXY=http://127.0.0.1:10809 python liken-demo/app.py
然后浏览器打开 http://127.0.0.1:7860

边界：本页面只核验作品是否真实存在（OpenLibrary / iTunes / Wikidata / TVmaze）；
「品味画像 + 跨域推荐」是 liken Skill 中由 LLM 完成的能力，不在本页伪造。
"""
import os

import gradio as gr

import webcore

MODE_CHOICES = [
    ("📚 书 · OpenLibrary", "book"),
    ("🎵 音乐 · iTunes", "music"),
    ("🎬 电影 · Wikidata", "movie"),
    ("📺 剧集 · TVmaze", "show"),
]


def do_single(name, mode, limit):
    item = webcore.run_single(mode, name, int(limit))
    return webcore.render_single(item)


def do_batch(text, mode, limit):
    names = webcore.parse_names(text)
    result = webcore.run_batch(mode, names, int(limit))
    return result["html"], result["markdown"]


with gr.Blocks(title="liken 知音 · 存在性核验台") as demo:
    gr.Markdown("# 🎯 liken 知音 · 存在性核验台")
    gr.Markdown(
        "输入喜欢的书 / 电影 / 音乐 / 剧集名，核验它是否真实存在"
        "（免费无 key：OpenLibrary / iTunes / Wikidata / TVmaze）。\n\n"
        "**本页只做存在性核验**；「品味画像 + 跨域推荐 + 为什么像」是 liken "
        "Skill 中由 LLM 完成的核心能力，见仓库 README 与 `skills/liken/SKILL.md`。"
    )

    with gr.Tabs():
        with gr.Tab("单条核验"):
            with gr.Row():
                name_box = gr.Textbox(
                    label="名称", scale=4,
                    placeholder="例如：百年孤独 / Inception / Radiohead / Breaking Bad",
                )
                mode_box = gr.Dropdown(
                    label="类型", choices=MODE_CHOICES, value="book", scale=1)
                limit_box = gr.Slider(
                    label="每条命中数", minimum=3, maximum=10,
                    value=6, step=1, scale=1)
            single_btn = gr.Button("🔍 核验存在性", variant="primary")
            single_out = gr.HTML()
            single_btn.click(
                do_single, [name_box, mode_box, limit_box], single_out)
            name_box.submit(
                do_single, [name_box, mode_box, limit_box], single_out)

        with gr.Tab("批量核验"):
            gr.Markdown(
                "一行一个候选；空行和 `#` 开头的注释行会被忽略。"
                "一次核同域 7+ 候选，输出汇总计数与可直接贴进文档的 Markdown 自查表。"
            )
            with gr.Row():
                batch_mode = gr.Dropdown(
                    label="类型", choices=MODE_CHOICES, value="book")
                batch_limit = gr.Slider(
                    label="每条命中数", minimum=3, maximum=10,
                    value=6, step=1)
            batch_box = gr.Textbox(
                label="候选清单（每行一个）", lines=8,
                placeholder="百年孤独\n霍乱时期的爱情\n# 这是注释，会被忽略\n...")
            batch_btn = gr.Button("📋 批量核验并生成自查表", variant="primary")
            batch_html = gr.HTML(label="核验结果")
            batch_md = gr.Textbox(
                label="Markdown 自查表（可复制）", lines=10, interactive=False)
            batch_btn.click(
                do_batch, [batch_box, batch_mode, batch_limit],
                [batch_html, batch_md])

    gr.Markdown(
        "---\n"
        "数据来自公开免费 API；`unavailable` 表示接口暂不可达，"
        "**不能**据此判定作品不存在，可稍后重试或只推高把握知名作品。"
        "国内网络可设置 `HTTPS_PROXY` 环境变量后启动。"
        "[GitHub · IYABAO/liken](https://github.com/IYABAO/liken)"
    )


if __name__ == "__main__":
    demo.launch(
        server_name=os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1"),
        server_port=int(os.environ.get("GRADIO_SERVER_PORT", "7860")),
        inbrowser=False,
    )
