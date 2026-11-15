#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""存在性核验脚本的离线契约测试。

不访问真实 API：用 mock 覆盖“找到 / 查无结果 / 网络不可达”三条分支，
确保 CLI 输出能被上层 Agent 稳定区分，不会把超时误判成作品不存在。
"""
import io
import json
import sys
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


if __name__ == "__main__":
    unittest.main()
