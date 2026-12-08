"""Google News RSS for phrase/brand collision (tested 200 on 2026-12-07).

LICENSING FLAG: the feed states it is for personal, non-commercial use. Fine for
an internal tool; revisit before selling the product. Counts are mentions of the
phrase in news, not social volume, so this only feeds `meaning_collision` and
the owner signals.
"""
from __future__ import annotations
import re, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import httpx
from ..models import Evidence
from .base import Adapter, normalize_tag

UA = {"User-Agent": "Mozilla/5.0"}


def split_camel(tag: str) -> str:
    """LanjutTerus -> 'Lanjut Terus' (best effort for quoting a phrase)."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", tag.lstrip("#"))


def parse(tag: str, xml_text: str) -> Evidence:
    ev = Evidence(tag=tag, source="news", origin="server",
                  collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        ev.status, ev.notes = "error", f"bad RSS: {e}"
        return ev
    now = datetime.now(timezone.utc)
    items = root.findall("./channel/item")
    ev.items_viewed = len(items)
    pubs, sources = [], set()
    for it in items:
        s = it.find("source")
        if s is not None and s.text:
            sources.add(s.text)
        d = it.findtext("pubDate")
        if d:
            try:
                pubs.append((now - parsedate_to_datetime(d)).days)
            except Exception:
                pass
    ev.tagged_items = len(items)
    ev.other_accounts = len(sources)
    if pubs:
        ev.last_30d = sum(1 for p in pubs if p <= 30)
        ev.last_7d = sum(1 for p in pubs if p <= 7)
    if not items:
        ev.status = "empty"
    return ev


class NewsRssAdapter(Adapter):
    source = "news"

    async def fetch(self, tag: str) -> Evidence:
        phrase = split_camel(tag)
        q = urllib.parse.quote_plus(f'"{phrase}"')
        url = f"https://news.google.com/rss/search?q={q}&hl=id&gl=ID&ceid=ID:id"
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=UA) as c:
                r = await c.get(url)
        except Exception as e:
            return self.unavailable(tag, f"request failed: {type(e).__name__}", "error")
        if r.status_code != 200:
            return self.unavailable(tag, f"HTTP {r.status_code}", "blocked")
        ev = parse(tag, r.text)
        ev.notes = f'phrase searched: "{phrase}"'
        return ev
