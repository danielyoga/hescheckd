"""YouTube hashtag page over plain HTTP (tested 2026-12-07 from a datacenter IP).

Notes from calibration: the page also lists items whose tag is only in the
description, and the bucket label ("147 videos") is unreliable. So we count
tagged items by title/snippet only and treat the bucket as a hint.
"""
from __future__ import annotations
import json, re, collections
from datetime import datetime, timezone
import httpx
from ..models import Evidence, Account
from .base import Adapter, normalize_tag, tag_in_text

UA = {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"}
OWNER_SHARE = 0.6   # top channel share of tagged items that suggests an owner
OWNER_MIN_TAGGED = 3


def _runs(x) -> str:
    if not isinstance(x, dict):
        return ""
    if "simpleText" in x:
        return x["simpleText"]
    return "".join(r.get("text", "") for r in x.get("runs", []))


def _walk(o, out):
    if isinstance(o, dict):
        if "videoRenderer" in o:
            v = o["videoRenderer"]
            snippet = ""
            for k in ("descriptionSnippet", "detailedMetadataSnippets"):
                if k in v:
                    snippet += json.dumps(v[k], ensure_ascii=False)
            out.append({"title": _runs(v.get("title")),
                        "owner": _runs(v.get("ownerText")),
                        "snippet": snippet,
                        "age": _runs(v.get("publishedTimeText"))})
        for x in o.values():
            _walk(x, out)
    elif isinstance(o, list):
        for x in o:
            _walk(x, out)


def parse(tag: str, html: str) -> Evidence:
    ev = Evidence(tag=tag, source="youtube", origin="server",
                  collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    m = re.search(r"[<\\u003c ]*\s*\d[\d,.]*[KM]?\+? videos and channels|\d[\d,.]* videos\s*[•·]\s*\d[\d,.]* channels", html)
    ev.bucket_text = m.group(0).replace("\\u003c", "<") if m else None
    i = html.find("var ytInitialData = ")
    if i < 0:
        ev.status, ev.notes = "error", "ytInitialData not found (page layout changed or blocked)"
        return ev
    try:
        data, _ = json.JSONDecoder().raw_decode(html[i + len("var ytInitialData = "):])
    except Exception as e:
        ev.status, ev.notes = "error", f"cannot parse ytInitialData: {e}"
        return ev
    items: list[dict] = []
    _walk(data, items)
    ev.items_viewed = len(items)
    tagged = [x for x in items if tag_in_text(tag, x["title"]) or tag_in_text(tag, x["snippet"])]
    ev.tagged_items = len(tagged)
    c = collections.Counter(x["owner"] for x in tagged if x["owner"])
    total = sum(c.values())
    # Owner = concentration, not name guessing ("Kopi ABC" has no brand-like word;
    # "Human Connection Studio" does but is an agency). Owner can still be wrong:
    # a fan channel could dominate a small tag, so confidence stays low without social evidence.
    ev.top_accounts = [Account(handle=h, tagged_items=n,
                               looks_like_brand=total >= OWNER_MIN_TAGGED and n / total >= OWNER_SHARE,
                               evidence=f"{n} of {total} tagged items" if total else "")
                       for h, n in c.most_common(3)]
    ev.other_accounts = max(0, len(c) - 1) if c else 0
    # recency: relative age text like "2 mo ago", "3 days ago"
    def days(a: str):
        m = re.match(r"(\d+)\s*(hour|day|week|month|mo|year|yr)", a or "")
        if not m:
            return None
        n, u = int(m.group(1)), m.group(2)
        return n * {"hour": 0, "day": 1, "week": 7, "month": 30, "mo": 30, "year": 365, "yr": 365}[u]
    ages = [days(x["age"]) for x in tagged]
    if ages and all(a is not None for a in ages):
        ev.last_30d = sum(1 for a in ages if a <= 30)
        ev.last_7d = sum(1 for a in ages if a <= 7)
    if "Not much to see right now" in html and not items:
        ev.status = "empty"
    elif ev.tagged_items == 0 and items:
        ev.notes = "items present but none carry the tag in title/snippet"
    return ev


class YouTubeAdapter(Adapter):
    source = "youtube"

    async def fetch(self, tag: str) -> Evidence:
        url = f"https://www.youtube.com/hashtag/{normalize_tag(tag)}?hl=en&gl=ID"
        try:
            async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers=UA) as c:
                r = await c.get(url)
        except Exception as e:
            return self.unavailable(tag, f"request failed: {type(e).__name__}", "error")
        if r.status_code == 429:
            return self.unavailable(tag, "429 rate limited", "rate_limited")
        if r.status_code >= 400:
            return self.unavailable(tag, f"HTTP {r.status_code}", "blocked")
        return parse(tag, r.text)
