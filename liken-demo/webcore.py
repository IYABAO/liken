#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""liken 网页核验台核心层。

只做三件事：解析批量文本、调用主脚本 ``recommend.check_item``、
把核验结果渲染成已做 HTML 转义的片段 / Markdown 表。

不 import gradio，因此 CI 即使没装 gradio 也能离线测试本模块；
UI 层 ``app.py`` 只负责把这些函数绑到 Gradio 组件上。

设计边界：本模块只呈现「作品是否真实存在」的核验结果；
品味画像与跨域推荐由 LLM 按 skills/liken/SKILL.md 推理，不在此伪造。
"""
import html as _html
import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "skills" / "liken" / "scripts"
_HERE = Path(__file__).resolve().parent


def _candidate_paths():
    """recommend.py 查找顺序：仓库 skills 主脚本，其次本目录自包含副本。

    本地开发 / CI 走第一个（单一事实源，不复制）；把 liken-demo/ 单独作为
    Hugging Face Space 根目录部署时，用第二个（部署前复制，见 liken-demo/README.md）。
    """
    return [_SCRIPTS / "recommend.py", _HERE / "recommend.py"]


def _load_recommend():
    for candidate in _candidate_paths():
        if candidate.exists():
            parent = str(candidate.parent)
            if parent not in sys.path:
                sys.path.insert(0, parent)
            spec = importlib.util.spec_from_file_location(
                "liken_recommend", candidate)
            module = importlib.util.module_from_spec(spec)
            sys.modules.setdefault("liken_recommend", module)
            spec.loader.exec_module(module)
            return module
    raise ModuleNotFoundError(
        "找不到 recommend.py：既不在 skills/liken/scripts/，"
        "也不在 liken-demo/ 同目录；HF 部署请先把主脚本复制到本目录。"
    )


recommend = _load_recommend()

MODE_LABELS = {
    "book": "书（OpenLibrary）",
    "music": "音乐（iTunes）",
    "movie": "电影（Wikidata）",
    "show": "剧集（TVmaze）",
}

STATUS_LABELS = {
    "found": "已核实存在",
    "not_found": "未检索到匹配",
    "unavailable": "接口暂不可达",
    "empty": "请输入要核验的名称",
    "error": "参数有误",
}

_STATUS_COLOR = {
    "found": "#1a7f37",
    "not_found": "#9a6700",
    "unavailable": "#cf222e",
    "empty": "#57606a",
    "error": "#cf222e",
}


def _e(value):
    """所有来自 API / 用户输入的文本进 HTML 前统一转义。"""
    if value is None:
        return ""
    return _html.escape(str(value), quote=True)


def parse_names(text):
    """批量文本解析：一行一个，忽略空行与 # 开头注释（含 BOM 首行）。"""
    # \ufeff 属 Cf 格式符而非空白，str.lstrip() 去不掉，需显式剥离文件头 BOM。
    text = (text or "").lstrip("\uFEFF")
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def run_single(mode, name, limit=6):
    """单条核验；空名 / 非法类型直接返回状态 dict，不发网络请求。"""
    name = (name or "").strip()
    if not name:
        return {"status": "empty", "query": "", "mode": mode}
    if mode not in recommend.SOURCES:
        return {
            "status": "error",
            "query": name,
            "mode": mode,
            "error": {"message": f"未知类型：{mode}（支持 book / music / movie / show）"},
        }
    return recommend.check_item(mode, name, limit)


def run_batch(mode, names, limit=6):
    """批量核验，复用 CLI 的汇总 payload 与 Markdown 表，保证网页/命令行同源。"""
    names = list(names or [])
    if mode not in recommend.SOURCES:
        payload = {
            "mode": mode, "source": "", "total": 0,
            "found": 0, "not_found": 0, "unavailable": 0, "items": [],
        }
        return {
            "payload": payload,
            "markdown": f"未知类型：{mode}（支持 book / music / movie / show）",
            "html": render_batch_html(payload),
        }
    items = [recommend.check_item(mode, name, limit) for name in names]
    payload = recommend._batch_payload(mode, items)
    return {
        "payload": payload,
        "markdown": recommend._format_table(items, mode),
        "html": render_batch_html(payload),
    }


def _hit_main_sub(source, hit):
    """按来源把一条命中拆成（主标题, 副信息）。"""
    if source == "openlibrary":
        main = hit.get("title")
        sub = " / ".join(str(p) for p in (hit.get("author"), hit.get("year")) if p)
    elif source == "itunes-music":
        main = hit.get("track")
        sub = " / ".join(str(p) for p in (
            hit.get("artist"), hit.get("album"), hit.get("year")) if p)
    elif source == "wikidata":
        main = hit.get("label")
        sub = " / ".join(str(p) for p in (hit.get("desc"), hit.get("qid")) if p)
    else:  # tvmaze
        main = hit.get("name")
        sub = hit.get("premiered") or ""
    return main or "(无标题)", sub


def _shell(status, mode, source, query, body_html):
    color = _STATUS_COLOR.get(status, "#57606a")
    label = STATUS_LABELS.get(status, status)
    mode_label = MODE_LABELS.get(mode, mode or "")
    return (
        '<div style="border:1px solid #d0d7de;border-radius:10px;padding:14px 16px;'
        'font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;font-size:14px;'
        'line-height:1.7;color:#1f2328;">'
        f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">'
        f'<span style="background:{color};color:#fff;border-radius:999px;padding:2px 12px;'
        f'font-weight:600;font-size:13px;">{_e(label)}</span>'
        f'<span style="color:#57606a;">{_e(mode_label)}</span>'
        f'<span style="color:#57606a;">来源：{_e(source or "-")}</span>'
        f'</div>'
        f'<div style="margin-bottom:8px;">查询：<b>{_e(query) or "（空）"}</b></div>'
        f"{body_html}"
        "</div>"
    )


def render_single(item):
    """把单条核验结果渲染成已转义的 HTML 片段。"""
    item = item or {}
    status = item.get("status", "error")
    mode = item.get("mode", "")
    source = item.get("source", "")
    query = item.get("query", "")

    if status == "empty":
        return _shell(
            "empty", mode, "", "",
            "<p style='margin:0;'>请输入要核验的名称，例如：百年孤独 / Inception / "
            "Radiohead / Breaking Bad。</p>",
        )

    if status == "error":
        message = (item.get("error") or {}).get("message", "参数错误")
        return _shell(
            "error", mode, source, query,
            f"<p style='margin:0;'>{_e(message)}</p>",
        )

    if status == "unavailable":
        err = item.get("error") or {}
        retryable = err.get("retryable")
        retry_text = ("可重试（网络 / 超时类，稍后再试）" if retryable
                      else "通常不可重试（参数或解析问题）")
        body = (
            "<ul style='margin:6px 0 0;padding-left:20px;'>"
            f"<li>错误类型：{_e(err.get('type'))}</li>"
            f"<li>错误信息：{_e(err.get('message'))}</li>"
            f"<li>{_e(retry_text)}</li>"
            f"<li>{_e(item.get('hint'))}</li>"
            "</ul>"
        )
        return _shell(status, mode, source, query, body)

    # found / not_found
    hits = item.get("hits") or []
    if status == "found" and hits:
        rows = []
        for idx, hit in enumerate(hits, 1):
            main, sub = _hit_main_sub(source, hit)
            rows.append(
                "<li style='margin-bottom:4px;'>"
                f"<b>{idx}. {_e(main)}</b>"
                + (f" <span style='color:#57606a;'>— {_e(sub)}</span>" if sub else "")
                + "</li>"
            )
        body = (
            "<ol style='margin:6px 0 0;padding-left:22px;'>"
            + "".join(rows)
            + "</ol>"
        )
    elif status == "found":
        body = "<p style='margin:0;'>接口返回存在，但没有可展示的命中明细。</p>"
    else:
        body = (
            "<p style='margin:0;'>该数据源未检索到匹配。不代表作品一定不存在"
            "（电影源只统计描述为 film/movie 的条目）；可换别名或拼写，"
            "或用「批量核验」一次核多个候选。</p>"
        )
    return _shell(status, mode, source, query, body)


def render_batch_html(payload):
    """批量结果：汇总行 + 转义明细表。"""
    payload = payload or {}
    items = payload.get("items") or []
    rows = []
    for item in items:
        status = item.get("status", "")
        label = STATUS_LABELS.get(status, status)
        color = _STATUS_COLOR.get(status, "#57606a")
        hit = recommend._first_hit(item)
        rows.append(
            "<tr>"
            f'<td style="padding:6px 10px;white-space:nowrap;">'
            f'<span style="color:{color};font-weight:600;">{_e(label)}</span></td>'
            f'<td style="padding:6px 10px;">{_e(item.get("query"))}</td>'
            f'<td style="padding:6px 10px;white-space:nowrap;">{_e(item.get("source"))}</td>'
            f'<td style="padding:6px 10px;">{_e(hit)}</td>'
            "</tr>"
        )
    table_body = "".join(rows) or (
        '<tr><td colspan="4" style="padding:10px;color:#57606a;">没有有效候选'
        "（每行一个，空行和 # 开头行会被忽略）。</td></tr>"
    )
    return (
        '<div style="font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;'
        'font-size:14px;color:#1f2328;">'
        '<div style="margin-bottom:10px;font-weight:600;">'
        f"共 {payload.get('total', 0)} 条 · 找到 {payload.get('found', 0)} · "
        f"未找到 {payload.get('not_found', 0)} · 不可达 {payload.get('unavailable', 0)}"
        "</div>"
        '<table style="border-collapse:collapse;width:100%;border:1px solid #d0d7de;">'
        '<thead><tr style="background:#f6f8fa;">'
        '<th style="border:1px solid #d0d7de;padding:6px 10px;text-align:left;">状态</th>'
        '<th style="border:1px solid #d0d7de;padding:6px 10px;text-align:left;">查询</th>'
        '<th style="border:1px solid #d0d7de;padding:6px 10px;text-align:left;">来源</th>'
        '<th style="border:1px solid #d0d7de;padding:6px 10px;text-align:left;">命中</th>'
        "</tr></thead>"
        f"<tbody>{table_body}</tbody></table></div>"
    )
