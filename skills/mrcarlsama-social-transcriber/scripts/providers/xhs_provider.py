from __future__ import annotations

from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

from providers.visitor_cookies import PUBLIC_USER_AGENT
from providers.yt_dlp_provider import VideoInfo, download as yt_download, probe as yt_probe

_OG_STAT_KEYS = {
    "og:xhs:note_like": "like_count",
    "og:xhs:note_collect": "favorite_count",
    "og:xhs:note_comment": "comment_count",
    "og:xhs:note_share": "share_count",
}


class _OgMetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        key = (attr_map.get("name") or attr_map.get("property") or "").strip().lower()
        content = attr_map.get("content", "").strip()
        if key in _OG_STAT_KEYS and content:
            self.meta[key] = content


def parse_og_stats(html: str) -> dict[str, int]:
    """Extract Xiaohongshu engagement counts from page og:xhs:* meta tags."""
    parser = _OgMetaParser()
    parser.feed(html)
    stats: dict[str, int] = {}
    for og_key, stat_key in _OG_STAT_KEYS.items():
        raw_val = parser.meta.get(og_key)
        if not raw_val:
            continue
        cleaned = raw_val.replace(",", "").strip()
        if cleaned.isdigit():
            stats[stat_key] = int(cleaned)
    return stats


def _fetch_og_stats(url: str, timeout: int = 10) -> dict[str, int]:
    req = Request(url, headers={"User-Agent": PUBLIC_USER_AGENT})
    try:
        with urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except Exception:
        return {}
    return parse_og_stats(html)


def probe(
    url: str,
    cookie_file: Path | None = None,
    visitor_cookie_dir: Path | None = None,
) -> VideoInfo:
    info = yt_probe(url, cookie_file, visitor_cookie_dir)
    raw = dict(info.raw or {})
    missing = [k for k in _OG_STAT_KEYS.values() if raw.get(k) is None]
    if not missing:
        return info
    og_stats = _fetch_og_stats(info.webpage_url or url)
    updated = False
    for key, value in og_stats.items():
        if raw.get(key) is None:
            raw[key] = value
            updated = True
    return replace(info, raw=raw) if updated else info


def download(
    url: str,
    output_dir: Path,
    cookie_file: Path | None = None,
    visitor_cookie_dir: Path | None = None,
) -> Path:
    return yt_download(url, output_dir, cookie_file, visitor_cookie_dir)
