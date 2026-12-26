#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网页核验台核心层（liken-demo/webcore.py）离线测试。

webcore 只依赖标准库与主脚本 recommend.py，不 import gradio，
因此 CI（未安装 gradio）也能运行本文件；UI 层 app.py 不在此测试。
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "liken-demo"))

import webcore  # noqa: E402


def _item(status="found", source="openlibrary", mode="book", **over):
    base = {
        "query": "百年孤独",
        "mode": mode,
        "source": source,
        "status": status,
        "exists": status == "found",
        "hits": [],
    }
    if status == "unavailable":
        base["exists"] = None
        base["error"] = {"type": "URLError", "message": "timed out",
                         "retryable": True}
        base["hint"] = "核实接口暂不可达，不能判定作品不存在"
    base.update(over)
    return base


class ParseNamesTest(unittest.TestCase):
    def test_ignores_blank_comments_and_bom(self):
        text = "\ufeff# 注释行\n\nA\n# 另一条\nB\n  C  \n"
        self.assertEqual(webcore.parse_names(text), ["A", "B", "C"])

    def test_empty_and_none(self):
        self.assertEqual(webcore.parse_names(""), [])
        self.assertEqual(webcore.parse_names(None), [])


class RenderSingleTest(unittest.TestCase):
    def test_found_book_renders_fields(self):
        item = _item(hits=[{
            "title": "百年孤独", "author": "加西亚·马尔克斯", "year": 1967}])
        html = webcore.render_single(item)
        self.assertIn("已核实存在", html)
        self.assertIn("百年孤独", html)
        self.assertIn("加西亚·马尔克斯", html)
        self.assertIn("1967", html)

    def test_found_music_renders_fields(self):
        item = _item(source="itunes-music", mode="music", hits=[{
            "track": "Karma Police", "artist": "Radiohead",
            "album": "OK Computer", "year": "1997"}])
        html = webcore.render_single(item)
        self.assertIn("Karma Police", html)
        self.assertIn("Radiohead", html)
        self.assertIn("OK Computer", html)

    def test_found_movie_renders_qid_and_desc(self):
        item = _item(source="wikidata", mode="movie",
                     hits=[{"qid": "Q25188", "label": "Inception",
                            "desc": "2010 film directed by Nolan"}])
        html = webcore.render_single(item)
        self.assertIn("Q25188", html)
        self.assertIn("Inception", html)
        self.assertIn("2010 film", html)

    def test_found_show_renders_premiered(self):
        item = _item(source="tvmaze", mode="show", hits=[{
            "name": "Breaking Bad", "premiered": "2008-01-20"}])
        html = webcore.render_single(item)
        self.assertIn("Breaking Bad", html)
        self.assertIn("2008-01-20", html)

    def test_not_found_state(self):
        html = webcore.render_single(_item(status="not_found", exists=False))
        self.assertIn("未检索到匹配", html)

    def test_unavailable_state_shows_retry_hint(self):
        html = webcore.render_single(_item(status="unavailable"))
        self.assertIn("接口暂不可达", html)
        self.assertIn("URLError", html)
        self.assertIn("timed out", html)
        self.assertIn("可重试", html)
        self.assertIn("不能判定作品不存在", html)

    def test_empty_and_error_states(self):
        self.assertIn("请输入", webcore.render_single({"status": "empty"}))
        err = webcore.render_single(
            {"status": "error", "error": {"message": "未知类型 podcast"}})
        self.assertIn("参数有误", err)
        self.assertIn("podcast", err)

    def test_all_dynamic_text_is_html_escaped(self):
        evil = "<script>alert(1)</script> & \"q\" '"
        item = _item(query=evil, hits=[{
            "title": evil, "author": "<b>x</b>", "year": 2020}])
        html = webcore.render_single(item)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;b&gt;", html)
        self.assertIn("&amp;", html)
        self.assertIn("&quot;", html)
        self.assertIn("&#x27;", html)


class RunSingleTest(unittest.TestCase):
    def test_blank_name_returns_empty_without_network(self):
        with patch.object(webcore.recommend, "check_item") as ci:
            out = webcore.run_single("book", "   ")
        self.assertEqual(out["status"], "empty")
        ci.assert_not_called()

    def test_unknown_mode_returns_error_without_network(self):
        with patch.object(webcore.recommend, "check_item") as ci:
            out = webcore.run_single("podcast", "X")
        self.assertEqual(out["status"], "error")
        ci.assert_not_called()

    def test_run_single_passes_limit(self):
        with patch.object(webcore.recommend, "check_item",
                          return_value=_item()) as ci:
            webcore.run_single("movie", "Inception", limit=4)
        ci.assert_called_once_with("movie", "Inception", 4)


class RunBatchTest(unittest.TestCase):
    def _fake(self, mode, name, limit=3):
        if name == "A":
            return _item(query=name, hits=[{"title": "A", "author": "甲",
                                           "year": 2001}])
        if name == "B":
            return _item(status="not_found", exists=False, query=name)
        return _item(status="unavailable", query=name)

    def test_batch_payload_markdown_and_html(self):
        with patch.object(webcore.recommend, "check_item",
                          side_effect=self._fake):
            res = webcore.run_batch("book", ["A", "B", "C"], limit=3)
        p = res["payload"]
        self.assertEqual(p["total"], 3)
        self.assertEqual(p["found"], 1)
        self.assertEqual(p["not_found"], 1)
        self.assertEqual(p["unavailable"], 1)
        self.assertIn("SUMMARY", res["markdown"])
        self.assertIn("| status | query | source | hit |", res["markdown"])
        html = res["html"]
        self.assertIn("共 3 条", html)
        self.assertIn("找到 1", html)
        self.assertIn("未找到 1", html)
        self.assertIn("不可达 1", html)
        self.assertIn("A", html)
        self.assertIn("B", html)

    def test_batch_html_escapes_query(self):
        evil = "<img src=x onerror=alert(1)>"
        with patch.object(webcore.recommend, "check_item",
                          side_effect=lambda m, n, l=3: _item(query=n)):
            res = webcore.run_batch("book", [evil])
        self.assertNotIn("<img src=x onerror=alert(1)>", res["html"])
        self.assertIn("&lt;img", res["html"])

    def test_empty_batch(self):
        res = webcore.run_batch("book", [])
        self.assertEqual(res["payload"]["total"], 0)
        self.assertIn("共 0 条", res["html"])


class ScriptPathTest(unittest.TestCase):
    def test_candidate_paths_prefer_repo_skills_then_sibling(self):
        paths = webcore._candidate_paths()
        # 首选仓库内 skills 主脚本（本地开发 / CI 布局）
        self.assertEqual(paths[0].name, "recommend.py")
        self.assertIn("skills", str(paths[0]))
        self.assertTrue(paths[0].exists())
        # 回退：liken-demo 同目录副本（HF Space 把本目录作为根时的自包含布局）
        self.assertEqual(
            paths[1].resolve(),
            (Path(webcore.__file__).resolve().parent / "recommend.py"),
        )


if __name__ == "__main__":
    unittest.main()
