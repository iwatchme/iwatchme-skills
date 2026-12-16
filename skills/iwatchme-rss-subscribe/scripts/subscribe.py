#!/usr/bin/env python3
"""Discover and verify a feed before copying it or adding it to NetNewsWire."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, parse_qsl, quote, unquote, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

CONFIG_PATH = Path.home() / ".config" / "iwatchme-rss-subscribe" / "config.env"
LEGACY_PATH = Path.home() / ".config" / "rss-subscribe" / "config.env"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
COMMON_PATHS = ("/rss.xml", "/index.xml", "/feed.xml", "/atom.xml", "/feed", "/rss")
READER_TIP = "在 NetNewsWire 中选中订阅，按 ⌘I，勾选 Always Show Reader View。"


def load_config() -> dict:
    cfg = {
        "RSSHUB_BASE": "",
        "RSSHUB_ACCESS_KEY": "",
        "DEFAULT_LIMIT": "20",
        "DEFAULT_FILTEROUT_TITLE": "introducing|announcing|case study|webinar|pricing",
        "NNW_ACCOUNT": "iCloud",
    }
    path = CONFIG_PATH if CONFIG_PATH.exists() else LEGACY_PATH
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() in cfg:
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    return {k: os.environ.get(k, v) for k, v in cfg.items()}


def http_get(url: str, timeout: int = 20) -> tuple[int | None, bytes]:
    try:
        if urlsplit(url).scheme not in ("http", "https"):
            return None, b""
        with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as resp:
            return resp.status, resp.read()
    except HTTPError as exc:
        return exc.code, b""
    except (OSError, HTTPException, ValueError):
        return None, b""


def sample_item(item: ET.Element, atom: bool) -> dict:
    fields = ("{*}content", "{*}summary") if atom else ("{*}encoded", "{*}description")
    body = ""
    for field in fields:
        node = item.find(field)
        if node is not None:
            # Atom XHTML stores the body in child elements, not in node.text.
            body = (node.text or "") + "".join(ET.tostring(c, encoding="unicode") for c in node)
            if body.strip():
                break
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", body, flags=re.I | re.S)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return {
        "title": item.findtext("{*}title", "").strip(),
        "text_len": len(" ".join(text.split())),
        "html_len": len(body),
        "imgs": len(re.findall(r"<(?:\w+:)?img\b", body, re.I)),
    }


def parse_feed_stats(data: bytes) -> dict | None:
    try:
        root = ET.fromstring(data.lstrip())
    except (ET.ParseError, LookupError, ValueError):
        return None
    tag = root.tag.split("}")[-1]
    paths = {"rss": "{*}channel/{*}item", "feed": "{*}entry", "RDF": "{*}item"}
    if tag not in paths:
        return None
    atom = tag == "feed"
    items = root.findall(paths[tag])
    if not items:
        return None
    title = root.findtext("{*}title" if atom else "{*}channel/{*}title", "")
    samples = [sample_item(item, atom) for item in items[:3]]
    return {
        "title": title.strip(),
        "count": len(items),
        "avg_text_len": sum(s["text_len"] for s in samples) // len(samples),
        "avg_html_len": sum(s["html_len"] for s in samples) // len(samples),
        "img_count": sum(s["imgs"] for s in samples),
        "samples": samples,
    }


class FeedLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        attr = dict(attrs)
        rel = (attr.get("rel") or "").lower().split()
        mime = (attr.get("type") or "").lower().partition(";")[0].strip()
        if "alternate" in rel and mime in ("application/rss+xml", "application/atom+xml"):
            if attr.get("href"):
                self.links.append(attr["href"].strip())


def discover_native_feed(url: str):
    status, data = http_get(url)
    if status != 200:
        return status, None, None
    stats = parse_feed_stats(data)
    if stats:
        return status, url, stats
    if not re.search(rb"<(?:html|head|body)\b|<link\s+[^>]*rel\s*=\s*[\"']?alternate", data, re.I):
        return status, None, None
    parser = FeedLinks()
    parser.feed(data.decode("utf-8", errors="replace"))
    seen = {url}
    for path in [*parser.links, *COMMON_PATHS]:
        candidate = urljoin(url, path)
        if candidate in seen:
            continue
        seen.add(candidate)
        code, body = http_get(candidate, timeout=10)
        if code == 200 and (stats := parse_feed_stats(body)):
            return code, candidate, stats
    return status, None, None


def detect_youtube(target: str) -> tuple[str, str] | None:
    if re.fullmatch(r"@[^/\s?#]+", target):
        return "user", target
    if re.fullmatch(r"UC[\w-]{20,}", target):
        return "channel", target
    if re.fullmatch(r"PL[\w-]{10,}", target):
        return "playlist", target

    if "://" not in target:
        target = "https://" + target
    url = urlsplit(target)
    host = url.hostname or ""
    if host not in ("youtube.com", "youtu.be") and not host.endswith((".youtube.com", ".youtu.be")):
        return None
    parts = url.path.strip("/").split("/")
    query = parse_qs(url.query)
    if parts[0] == "playlist" and "list" in query:
        return "playlist", query["list"][0]
    if parts[0].startswith("@"):
        return "user", unquote(parts[0])
    if parts[0] == "channel" and len(parts) > 1:
        return "channel", parts[1]
    if parts[0] == "feeds":
        if "channel_id" in query:
            return "channel", query["channel_id"][0]
        if "playlist_id" in query:
            return "playlist", query["playlist_id"][0]
        return None

    # Resolve a video or custom channel URL to the channel that owns it.
    status, body = http_get(target, timeout=15)
    if status == 200:
        match = re.search(rb'"(?:externalId|channelId)"\s*:\s*"(UC[\w-]+)"', body)
        if match:
            return "channel", match[1].decode()
    raise ValueError("无法从 YouTube 页面识别频道，请提供 @用户名、频道 ID 或播放列表。")


def rsshub_url(cfg: dict, path: str, /, **params) -> str:
    base = cfg["RSSHUB_BASE"].rstrip("/")
    key = cfg["RSSHUB_ACCESS_KEY"]
    if not base or not key:
        raise ValueError(f"请在 {CONFIG_PATH} 设置 RSSHUB_BASE 和 RSSHUB_ACCESS_KEY。")
    if params.get("filterout_title"):
        params.setdefault("filter_case_sensitive", "false")
    params["key"] = key
    return base + quote(path, safe="/@:%") + "?" + urlencode(params, quote_via=quote)


def hub_options(args, cfg: dict, query="", youtube=False) -> dict:
    params = dict(parse_qsl(query, keep_blank_values=True))
    params.pop("key", None)
    if not youtube:
        params.setdefault("limit", cfg["DEFAULT_LIMIT"])
        if cfg["DEFAULT_FILTEROUT_TITLE"]:
            params.setdefault("filterout_title", cfg["DEFAULT_FILTEROUT_TITLE"])
    if args.limit is not None:
        params["limit"] = args.limit
    if "limit" in params and int(params["limit"]) <= 0:
        raise ValueError("limit 必须是正整数。")
    if args.no_filter:
        params.pop("filterout_title", None)
        params.pop("filter_case_sensitive", None)
    elif args.filterout:
        params["filterout_title"] = args.filterout
    return params


def search_rsshub_namespaces(cfg: dict, host: str) -> list[str]:
    if not cfg["RSSHUB_BASE"] or not cfg["RSSHUB_ACCESS_KEY"]:
        return []
    status, data = http_get(rsshub_url(cfg, "/api/namespace"), timeout=10)
    if status != 200:
        return []
    try:
        namespaces = json.loads(data)
    except ValueError:
        return []
    if not isinstance(namespaces, dict):
        return []
    name = host.removeprefix("www.").split(".")[0]
    return [
        k for k, v in namespaces.items()
        if isinstance(v, dict) and name in (k + " " + str(v.get("url", ""))).lower()
    ][:10]


def check_feed(url: str, kind: str, reason: str) -> dict:
    status, data = http_get(url, timeout=45)
    stats = parse_feed_stats(data) if status == 200 else None
    if not stats:
        reason = "未找到有效条目。" if status == 200 else f"请求失败（{status or '网络错误'}）。"
    return dict(kind=kind, final_url=url if stats else None, reason=reason, http_status=status, stats=stats)


def analyze_native(url: str, args, cfg: dict) -> dict:
    status, feed, stats = discover_native_feed(url)
    if not stats:
        reason = "未发现有效的 RSS/Atom 订阅源。" if status == 200 else f"请求失败（{status or '网络错误'}）。"
        return dict(kind="no_native_rss", reason=reason, http_status=status,
                    rsshub_namespace_candidates=search_rsshub_namespaces(cfg, urlsplit(url).hostname))

    avg = stats["avg_text_len"]
    native = dict(kind="native_rss_direct", final_url=feed, native_feed_url=feed,
                  reason="直接订阅原生源。", http_status=status, stats=stats)
    fulltext = args.force_fulltext or (not args.no_fulltext and avg < 1500)
    if not fulltext and not args.filterout:
        return native

    route = "/rss/" + quote(feed, safe="")
    options = hub_options(args, cfg)
    configured = cfg["RSSHUB_BASE"] and cfg["RSSHUB_ACCESS_KEY"]
    if fulltext and (args.force_fulltext or configured):
        proxy = rsshub_url(cfg, route, mode="fulltext", **options)
        result = check_feed(proxy, "rsshub_fulltext_proxy", "通过 RSSHub 提取全文。")
        if result["stats"] and result["stats"]["avg_text_len"] >= max(400, avg + 1):
            return dict(result, native_feed_url=feed, native_avg_text_len=avg)

    if args.filterout:
        proxy = rsshub_url(cfg, route, **options)
        native = check_feed(proxy, "rsshub_filter_proxy", "只过滤标题，保留原文。")
        native.update(native_feed_url=feed, native_avg_text_len=avg)
    if fulltext and native["final_url"]:
        if not args.filterout:
            native["kind"] = "native_rss_with_reader_view"
        native.update(reason="未获得更长的全文，保留原文。", fallback_tip=READER_TIP)
    return native


def analyze_route(route: str, args, cfg: dict) -> dict:
    path, _, query = route.partition("?")
    youtube = path.startswith("/youtube/")
    params = hub_options(args, cfg, query, youtube)
    mode = params.pop("mode", None)
    if youtube:
        url = rsshub_url(cfg, path, **params)
        return check_feed(url, "youtube:" + path.split("/")[2], "YouTube 视频无需提取全文。")

    base = rsshub_url(cfg, path, **params)
    if args.no_fulltext:
        return check_feed(base, "rsshub_route", "按要求关闭全文提取。")
    full = rsshub_url(cfg, path, mode="fulltext", **params)
    if args.force_fulltext or mode == "fulltext":
        return check_feed(full, "rsshub_route", "按要求提取全文。")
    if mode:
        return check_feed(rsshub_url(cfg, path, mode=mode, **params), "rsshub_route", "使用指定模式。")

    original = check_feed(base, "rsshub_route", "保留 RSSHub 路由原文。")
    if not original["stats"] or original["stats"]["avg_text_len"] >= 1200:
        return original
    result = check_feed(full, "rsshub_route", "通过 RSSHub 提取全文。")
    avg = original["stats"]["avg_text_len"]
    if result["stats"] and result["stats"]["avg_text_len"] > avg:
        return dict(result, native_avg_text_len=avg)
    return dict(original, reason="全文未改善，保留路由原文。", fallback_tip=READER_TIP)


def analyze(args, cfg: dict) -> dict:
    target = args.target.strip().split("#", 1)[0]
    if not target or target.startswith("//"):
        raise ValueError("请输入网址、YouTube 标识或以 / 开头的 RSSHub 路由。")
    if target.startswith("/"):
        return analyze_route(target, args, cfg)
    yt = detect_youtube(target)
    if yt:
        route = f"/youtube/{yt[0]}/{quote(yt[1], safe='@')}"
        return analyze_route(route, args, cfg)

    url = target if "://" in target else "https://" + target
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("请输入有效的 HTTP 或 HTTPS 网址。")
    return analyze_native(url, args, cfg)


CHECK_FEED = '''
on run {accountName, feedURL}
    tell application "NetNewsWire"
        repeat with f in allFeeds of account accountName
            considering case
                if (url of f) is feedURL then return (name of f) & " (" & (count of articles of f) & ")"
            end considering
        end repeat
    end tell
    return ""
end run
'''

ADD_FEED = '''
on run {accountName, feedURL}
    tell application "NetNewsWire" to activate
    delay 0.4
    tell application "System Events" to tell process "NetNewsWire"
        if (count of sheets of window 1) > 0 then error "Close the open dialog first."
        click menu item "New Feed…" of menu "File" of menu bar 1
        delay 0.8
        tell sheet 1 of window 1
            set value of text field 1 to feedURL
            click pop up button 1
            delay 0.4
            click menu item accountName of menu 1 of pop up button 1
            delay 0.3
            click button "Add"
        end tell
    end tell
end run
'''


def add_to_netnewswire(url: str, account: str) -> str:
    def run(script):
        result = subprocess.run(["osascript", "-", account, url], input=script,
                                capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"NetNewsWire 操作失败，请检查 {account} 账户、弹窗和辅助功能权限。")
        return result.stdout.strip()

    existing = run(CHECK_FEED)
    if existing:
        return f"{account} 已订阅：{existing}"
    run(ADD_FEED)
    for _ in range(5):
        time.sleep(3)
        added = run(CHECK_FEED)
        if added:
            return f"{account} 已添加：{added}"
    raise RuntimeError(f"已提交，尚未在 {account} 确认。请先检查同步状态，避免重复添加。")


def main() -> int:
    parser = argparse.ArgumentParser(description="查找并验证订阅源，默认只预览。")
    parser.add_argument("target", help="网页、RSS/Atom、YouTube 链接或标识、RSSHub /路由")
    parser.add_argument("--dry-run", action="store_true", help="只预览，不写入")
    parser.add_argument("--add", action="store_true", help="添加到 NetNewsWire")
    parser.add_argument("--copy", action="store_true", help="复制完整订阅地址")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force-fulltext", action="store_true", help="尝试提取全文（YouTube 除外）")
    mode.add_argument("--no-fulltext", action="store_true", help="关闭全文提取")
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--no-filter", action="store_true", help="关闭标题过滤")
    filters.add_argument("--filterout", metavar="REGEX", help="排除标题匹配正则的条目")
    parser.add_argument("--limit", type=int, help="RSSHub 返回的最大条目数")
    args = parser.parse_args()
    if args.dry_run and (args.copy or args.add):
        parser.error("--dry-run 不能与 --copy 或 --add 同用")
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit 必须是正整数")
    result = dict(input=args.target, final_url=None, stats=None, fallback_tip=None)
    try:
        cfg = load_config()
        result.update(analyze(args, cfg))
        url = result["final_url"]
        if url and args.copy:
            subprocess.run(["pbcopy"], input=url, text=True, check=True)
            result["copied"] = True
        if url and args.add:
            result["netnewswire"] = add_to_netnewswire(url, cfg["NNW_ACCOUNT"])
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        result["error"] = str(exc)

    # Only the clipboard and NetNewsWire need the real access key.
    for field in ("input", "final_url", "native_feed_url"):
        if result.get(field):
            url = re.sub(r"([?&]key=)[^&#]*", r"\1***", result[field], flags=re.I)
            result[field] = re.sub(r"(%3F|%26)key%3D.*?(?=%26|\?|$)", r"\1key%3D***", url, flags=re.I)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["final_url"] and "error" not in result else 1


if __name__ == "__main__":
    sys.exit(main())
