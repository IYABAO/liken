#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
liken 存在性核实脚本（只核实"作品是否真实存在"，不做相似推荐；相似由 LLM 按品味维度推理）。

可用源（均免费无 key，已实测）：
  book  -> OpenLibrary   https://openlibrary.org/search.json
  music -> iTunes Search  https://itunes.apple.com/search?media=music
  movie -> Wikidata      https://www.wikidata.org/w/api.php (wbsearchentities)
  show  -> TVmaze        https://api.tvmaze.com/search/shows

已弃用（不可达，不要再调）：TasteDive（Cloudflare 拦截）、Google Books（429 限流）。

用法：
  py recommend.py book "<书名>"
  py recommend.py music "<歌名/艺人名>"
  py recommend.py movie "<电影名>"
  py recommend.py book --batch-file candidates.txt --format table

输出 JSON 到 stdout；错误打到 stderr。代理：读 HTTPS_PROXY / HTTP_PROXY。
"""
import sys, os, json, argparse, socket, pathlib, urllib.request, urllib.parse, urllib.error

OPENLIBRARY = "https://openlibrary.org/search.json"
ITUNES = "https://itunes.apple.com/search"
WIKIDATA = "https://www.wikidata.org/w/api.php"
TVMAZE = "https://api.tvmaze.com/search/shows"

SOURCES = {
    "book": "openlibrary",
    "music": "itunes-music",
    "movie": "wikidata",
    "show": "tvmaze",
}


def _is_retryable(exc):
    """网络类异常可重试；解析/参数错误不应当被当成“作品不存在”。"""
    return isinstance(exc, (urllib.error.URLError, TimeoutError, socket.timeout))


def _opener():
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if not proxy:
        proxy = os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
    if proxy:
        handler = urllib.request.ProxyHandler({"https": proxy, "http": proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def _get_json(url, timeout=20, data=None):
    opener = _opener()
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={
        "User-Agent": "liken/0.2 (existence-check)",
        "Accept": "application/json",
    })
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check_book(name, limit=3):
    q = urllib.parse.urlencode({"q": name, "limit": limit,
                               "fields": "title,author_name,first_publish_year"})
    data = _get_json(f"{OPENLIBRARY}?{q}")
    docs = data.get("docs", [])[:limit]
    return {"source": "openlibrary", "exists": bool(docs),
            "hits": [{"title": d.get("title"),
                      "author": (d.get("author_name") or [None])[0],
                      "year": d.get("first_publish_year")} for d in docs]}


def check_music(name, limit=3):
    q = urllib.parse.urlencode({"term": name, "media": "music", "limit": limit})
    data = _get_json(f"{ITUNES}?{q}")
    res = data.get("results", [])[:limit]
    return {"source": "itunes-music", "exists": bool(res),
            "hits": [{"track": r.get("trackName"), "artist": r.get("artistName"),
                      "album": r.get("collectionName"),
                      "year": (r.get("releaseDate") or "")[:4]} for r in res]}


def check_movie(name, limit=5):
    # wbsearchentities 按标签匹配，会把维基属性、同名小说、软件、原声专辑混进来；
    # 按 description 只留电影/影片条目（即 CHANGELOG 0.2.3 承诺的口径）。
    # 过滤会损耗候选，先取一个更大的候选池，过滤后再截断到调用方要求的 limit。
    fetch_limit = max(10, limit * 5)
    data = _get_json(WIKIDATA, data={
        "action": "wbsearchentities", "search": name,
        "language": "en", "format": "json", "type": "item",
        "limit": fetch_limit})
    raw = data.get("search", [])
    candidates = [{"qid": h.get("id"), "label": h.get("label"),
                   "desc": h.get("description")} for h in raw]
    hits = [h for h in candidates if _looks_like_film(h["desc"])][:limit]
    return {"source": "wikidata", "exists": bool(hits),
            "hits": hits, "filtered_out": len(candidates) - len(hits)}


NON_FILM_MARKERS = ("soundtrack", "album", "book", "novel", "song",
                    "software", "program", "video game", "series")


def _looks_like_film(desc):
    """Wikidata description 里含 film/movie，且不是原声带/书/软件等同名条目。"""
    text = (desc or "").lower()
    if "film" not in text and "movie" not in text:
        return False
    return not any(marker in text for marker in NON_FILM_MARKERS)


def check_show(name, limit=3):
    q = urllib.parse.urlencode({"q": name})
    data = _get_json(f"{TVMAZE}?{q}")
    return {"source": "tvmaze", "exists": bool(data),
            "hits": [{"name": (d.get("show") or {}).get("name"),
                      "premiered": (d.get("show") or {}).get("premiered")}
                     for d in data[:limit]]}


def check_item(mode, name, limit=3):
    """核验单个候选，统一补齐 query/mode/source/status 字段。"""
    source = SOURCES[mode]
    try:
        if mode == "book":
            out = check_book(name, limit)
        elif mode == "music":
            out = check_music(name, limit)
        elif mode == "movie":
            out = check_movie(name, limit)
        else:
            out = check_show(name, limit)
    except Exception as e:
        # 核实失败不阻断推荐流程；同时输出机器可读的 status，
        # 让上层能区分“接口不可用”和“确实查无此作品”。
        return {
            "query": name,
            "mode": mode,
            "source": source,
            "status": "unavailable",
            "exists": None,
            "hits": [],
            "error": {
                "type": type(e).__name__,
                "message": str(e),
                "retryable": _is_retryable(e),
            },
            "hint": "核实接口暂不可达，不能判定作品不存在；请只推高把握知名作品，存疑标待核实",
        }

    out["query"] = name
    out["mode"] = mode
    out["source"] = out.get("source", source)
    out["status"] = "found" if out.get("exists") else "not_found"
    return out


def _read_batch_file(path):
    """读批量候选清单：一行一个，空行和 # 开头行忽略；- 表示 stdin。"""
    try:
        if path == "-":
            text = sys.stdin.read()
        else:
            text = pathlib.Path(path).read_text(encoding="utf-8-sig")
    except OSError as e:
        print(f"[error] 读取批量文件失败: {e}", file=sys.stderr)
        return None
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def _first_hit(item):
    """取第一条命中的可读摘要，供表格/人工自查。"""
    hits = item.get("hits") or []
    if not hits:
        return "-"
    hit = hits[0]
    source = item.get("source")
    if source == "openlibrary":
        parts = [hit.get("title"), hit.get("author"), hit.get("year")]
    elif source == "itunes-music":
        parts = [hit.get("track"), hit.get("artist"), hit.get("album"), hit.get("year")]
    elif source == "wikidata":
        parts = [hit.get("label"), hit.get("desc")]
    else:
        parts = [hit.get("name"), hit.get("premiered")]
    return " / ".join(str(p) for p in parts if p) or "-"


def _escape_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _batch_payload(mode, items):
    statuses = [item.get("status") for item in items]
    return {
        "mode": mode,
        "source": SOURCES[mode],
        "total": len(items),
        "found": statuses.count("found"),
        "not_found": statuses.count("not_found"),
        "unavailable": statuses.count("unavailable"),
        "items": items,
    }


def _format_table(items, mode=None):
    """输出可直接贴进文档/PR 的 Markdown 表，先给汇总再给明细。"""
    statuses = [item.get("status") for item in items]
    prefix = ""
    if mode:
        prefix = f"mode={mode} source={SOURCES[mode]} "
    lines = [
        "SUMMARY {prefix}total={total} found={found} not_found={not_found} unavailable={unavailable}".format(
            prefix=prefix,
            total=len(items),
            found=statuses.count("found"),
            not_found=statuses.count("not_found"),
            unavailable=statuses.count("unavailable"),
        ),
        "",
        "| status | query | source | hit |",
        "|---|---|---|---|",
    ]
    for item in items:
        lines.append("| {status} | {query} | {source} | {hit} |".format(
            status=_escape_cell(item.get("status", "")),
            query=_escape_cell(item.get("query", "")),
            source=_escape_cell(item.get("source", "")),
            hit=_escape_cell(_first_hit(item)),
        ))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", help="book|music|movie|show")
    ap.add_argument("name", nargs="?", help="单个候选名称；与 --batch-file 二选一")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--batch-file", metavar="PATH",
                    help="批量候选文件（一行一个，空行/# 忽略；- 读 stdin）")
    ap.add_argument("--format", choices=("json", "table"), default="json",
                    help="json（默认，机器可读）或 table（Markdown 自查表）")
    a = ap.parse_args(argv)

    if a.mode not in SOURCES:
        print(f"[error] 未知模式: {a.mode}（支持 book|music|movie|show）", file=sys.stderr)
        return 2

    if a.batch_file and a.name:
        print("[error] name 与 --batch-file 只能二选一", file=sys.stderr)
        return 2

    if a.batch_file:
        names = _read_batch_file(a.batch_file)
        if names is None:
            return 2
        if not names:
            print("[error] 批量文件没有有效候选（每行一个）", file=sys.stderr)
            return 2
    else:
        if not a.name or not a.name.strip():
            print("[error] 缺少候选名称（或使用 --batch-file）", file=sys.stderr)
            return 2
        names = [a.name.strip()]

    items = [check_item(a.mode, name, a.limit) for name in names]

    if a.format == "table":
        print(_format_table(items, a.mode))
    elif a.batch_file or len(items) > 1:
        print(json.dumps(_batch_payload(a.mode, items), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(items[0], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
