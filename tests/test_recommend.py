#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""存在性核验脚本的离线契约测试。

不访问真实 API：用 mock 覆盖“找到 / 查无结果 / 网络不可达”三条分支，
确保 CLI 输出能被上层 Agent 稳定区分，不会把超时误判成作品不存在。
"""
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "liken" / "scripts"))

import recommend  # noqa: E402


def run_main(args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = recommend.main(args)
    return code, stdout.getvalue(), stderr.getvalue()


class RecommendCliTest(unittest.TestCase):
    @patch("recommend._get_json")
    def test_book_found_returns_machine_readable_status(self, get_json):
        get_json.return_value = {
            "docs": [
                {"title": "百年孤独", "author_name": ["加西亚·马尔克斯"],
                 "first_publish_year": 1967},
                {"title": "霍乱时期的爱情", "author_name": ["加西亚·马尔克斯"],
                 "first_publish_year": 1985},
            ]
        }
        code, stdout, _ = run_main(["book", "百年孤独", "--limit", "2"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["status"], "found")
        self.assertEqual(out["mode"], "book")
        self.assertEqual(out["source"], "openlibrary")
        self.assertTrue(out["exists"])
        self.assertEqual(len(out["hits"]), 2)
        self.assertEqual(out["hits"][0]["title"], "百年孤独")

    @patch("recommend._get_json")
    def test_empty_result_is_not_found(self, get_json):
        get_json.return_value = {"docs": []}
        code, stdout, _ = run_main(["book", "不存在的书"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["status"], "not_found")
        self.assertFalse(out["exists"])
        self.assertEqual(out["hits"], [])

    @patch("recommend._get_json")
    def test_network_error_is_unavailable_not_false(self, get_json):
        get_json.side_effect = urllib.error.URLError("timed out")
        code, stdout, _ = run_main(["book", "百年孤独"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["status"], "unavailable")
        self.assertIsNone(out["exists"])
        self.assertEqual(out["source"], "openlibrary")
        self.assertEqual(out["hits"], [])
        self.assertTrue(out["error"]["retryable"])
        self.assertIn("不能判定作品不存在", out["hint"])

    @patch("recommend._get_json")
    def test_music_uses_itunes_source(self, get_json):
        get_json.return_value = {
            "results": [{"trackName": "Karma Police", "artistName": "Radiohead",
                         "collectionName": "OK Computer", "releaseDate": "1997-05-21"}]
        }
        code, stdout, _ = run_main(["music", "Karma Police"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["status"], "found")
        self.assertEqual(out["source"], "itunes-music")
        self.assertEqual(out["hits"][0]["track"], "Karma Police")

    def test_unknown_mode_returns_2(self):
        code, stdout, stderr = run_main(["podcast", "某播客"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("未知模式", stderr)

    @patch("recommend._get_json")
    def test_batch_file_summarizes_mixed_statuses(self, get_json):
        get_json.side_effect = [
            {"docs": [{"title": "A", "author_name": ["作者甲"],
                       "first_publish_year": 2001}]},
            {"docs": []},
        ]
        with tempfile.TemporaryDirectory() as td:
            batch = Path(td) / "candidates.txt"
            batch.write_text("A\nB\n", encoding="utf-8")
            code, stdout, _ = run_main(
                ["book", "--batch-file", str(batch)])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["total"], 2)
        self.assertEqual(out["found"], 1)
        self.assertEqual(out["not_found"], 1)
        self.assertEqual(out["unavailable"], 0)
        self.assertEqual([i["status"] for i in out["items"]], ["found", "not_found"])

    @patch("recommend._get_json")
    def test_batch_table_is_markdown_with_summary(self, get_json):
        get_json.side_effect = [
            {"docs": []},
            {"docs": [{"title": "B", "author_name": ["作者乙"],
                       "first_publish_year": 2002}]},
        ]
        with tempfile.TemporaryDirectory() as td:
            batch = Path(td) / "candidates.txt"
            batch.write_text("A\nB\n", encoding="utf-8")
            code, stdout, _ = run_main(
                ["book", "--batch-file", str(batch), "--format", "table"])
        self.assertEqual(code, 0)
        self.assertIn(
            "SUMMARY mode=book source=openlibrary total=2 found=1 not_found=1 unavailable=0",
            stdout,
        )
        self.assertIn("| status | query | source | hit |", stdout)
        self.assertIn("| not_found | A | openlibrary | - |", stdout)
        self.assertIn("| found | B | openlibrary | B / 作者乙 / 2002 |", stdout)

    @patch("recommend._get_json")
    def test_batch_unavailable_does_not_stop_other_items(self, get_json):
        get_json.side_effect = [
            urllib.error.URLError("timed out"),
            {"docs": [{"title": "B", "author_name": ["作者乙"],
                       "first_publish_year": 2002}]},
        ]
        with tempfile.TemporaryDirectory() as td:
            batch = Path(td) / "candidates.txt"
            batch.write_text("A\nB\n", encoding="utf-8")
            code, stdout, _ = run_main(
                ["book", "--batch-file", str(batch)])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["unavailable"], 1)
        self.assertEqual(out["found"], 1)
        self.assertEqual(out["items"][0]["status"], "unavailable")
        self.assertIsNone(out["items"][0]["exists"])

    @patch("recommend._get_json")
    def test_batch_file_ignores_comments_blank_lines_and_bom(self, get_json):
        get_json.return_value = {"docs": []}
        with tempfile.TemporaryDirectory() as td:
            batch = Path(td) / "candidates.txt"
            batch.write_text("\ufeff# 注释\n\nA\n# 也忽略\n", encoding="utf-8")
            code, stdout, _ = run_main(
                ["book", "--batch-file", str(batch)])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["total"], 1)
        self.assertEqual(out["items"][0]["query"], "A")

    def test_batch_file_missing_returns_2(self):
        with tempfile.TemporaryDirectory() as td:
            code, stdout, stderr = run_main(
                ["book", "--batch-file", str(Path(td) / "missing.txt")])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("读取批量文件失败", stderr)

    def test_empty_batch_file_returns_2(self):
        with tempfile.TemporaryDirectory() as td:
            batch = Path(td) / "empty.txt"
            batch.write_text("# 只有注释\n\n", encoding="utf-8")
            code, stdout, stderr = run_main(
                ["book", "--batch-file", str(batch)])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("没有有效候选", stderr)

    def test_name_and_batch_file_are_mutually_exclusive(self):
        code, stdout, stderr = run_main(
            ["book", "A", "--batch-file", "x.txt"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("只能二选一", stderr)

    def test_name_is_required_without_batch_file(self):
        code, stdout, stderr = run_main(["book"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("缺少候选名称", stderr)


class MovieFilmFilterTest(unittest.TestCase):
    """电影核验要按 CHANGELOG 0.2.3 的承诺，用 description 区分同名非电影条目。

    实测 movie "Inception" 曾把 "date of establishment"（维基属性）、同名小说、
    文本标注软件、原声专辑都算成电影命中，status 误报 found。
    """

    # 真实抓取到的 Wikidata 返回（movie "Inception"）
    MIXED_HITS = {"search": [
        {"id": "Q3406134", "label": "date of establishment",
         "description": "date something was established"},
        {"id": "Q54888270", "label": "Inception", "description": "book by S. D. Perry"},
        {"id": "Q105824503", "label": "INCEpTION",
         "description": "text-annotation computer program"},
        {"id": "Q25188", "label": "Inception",
         "description": "2010 film directed by Christopher Nolan"},
        {"id": "Q3797611", "label": "Inception",
         "description": "soundtrack album by Hans Zimmer for same-title film directed by Christopher Nolan"},
    ]}

    @patch("recommend._get_json")
    def test_movie_keeps_only_film_hits(self, get_json):
        get_json.return_value = self.MIXED_HITS
        code, stdout, _ = run_main(["movie", "Inception"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["status"], "found")
        self.assertTrue(out["exists"])
        self.assertEqual([h["qid"] for h in out["hits"]], ["Q25188"])
        self.assertEqual(out["filtered_out"], 4)

    @patch("recommend._get_json")
    def test_movie_without_film_hits_is_not_found(self, get_json):
        get_json.return_value = {"search": [
            {"id": "Q1", "label": "date of establishment",
             "description": "date something was established"},
            {"id": "Q2", "label": "Inception", "description": "book by S. D. Perry"},
        ]}
        code, stdout, _ = run_main(["movie", "Inception"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(out["status"], "not_found")
        self.assertFalse(out["exists"])
        self.assertEqual(out["hits"], [])
        self.assertEqual(out["filtered_out"], 2)


class LimitPropagationTest(unittest.TestCase):
    """CLI 全局 --limit 必须对四类来源都生效；movie 因要先过滤同名条目，
    需向 Wikidata 取更大候选池，再在客户端截断到 limit。"""

    @patch("recommend._get_json")
    def test_movie_limit_truncates_film_hits(self, get_json):
        films = [
            {"id": f"Q{i}", "label": f"Film {i}",
             "description": "2010 film directed by Christopher Nolan"}
            for i in range(6)
        ]
        get_json.return_value = {"search": films}
        code, stdout, _ = run_main(["movie", "X", "--limit", "2"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(len(out["hits"]), 2)
        self.assertEqual([h["qid"] for h in out["hits"]], ["Q0", "Q1"])
        # 过滤前的候选池不能只取 2 条，否则同名过滤后可能不够 limit 条
        sent = get_json.call_args.kwargs.get("data") or {}
        self.assertGreaterEqual(int(sent.get("limit", 0)), 10)

    @patch("recommend._get_json")
    def test_show_limit_truncates_hits(self, get_json):
        get_json.return_value = [
            {"show": {"name": f"Show {i}", "premiered": "2020-01-01"}}
            for i in range(5)
        ]
        code, stdout, _ = run_main(["show", "X", "--limit", "2"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(len(out["hits"]), 2)
        self.assertEqual(out["hits"][0]["name"], "Show 0")

    @patch("recommend._get_json")
    def test_movie_cli_default_limit_is_three(self, get_json):
        # CLI 全局 --limit 默认 3；movie 放大候选池后也只返回 ≤3 条电影
        films = [
            {"id": f"Q{i}", "label": f"Film {i}",
             "description": "film"}
            for i in range(8)
        ]
        get_json.return_value = {"search": films}
        code, stdout, _ = run_main(["movie", "X"])
        self.assertEqual(code, 0)
        out = json.loads(stdout)
        self.assertEqual(len(out["hits"]), 3)


if __name__ == "__main__":
    unittest.main()
