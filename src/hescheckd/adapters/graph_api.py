"""Instagram official Graph API hashtag search.

Implemented from Meta's docs (ig_hashtag_search + recent_media), NOT tested
(needs a Business/Creator account and App Review for Instagram Public Content
Access). Limit: 30 unique hashtags per account per rolling 7 days, and
recent_media/top_media also count against it, so results must be cached.
From 2027-02-16 top_media may return related posts that lack the tag, hence the
tag-presence filter. Env: HESCHECKD_IG_TOKEN, HESCHECKD_IG_USER_ID.
"""
from __future__ import annotations
import os, collections
from datetime import datetime, timezone
import httpx
from ..models import Evidence, Account
from .base import Adapter, normalize_tag, tag_in_text

BASE = "https://graph.facebook.com/v25.0"


class InstagramGraphAdapter(Adapter):
    source = "instagram"
    origin = "graph_api"

    async def fetch(self, tag: str) -> Evidence:
        tok, uid = os.environ.get("HESCHECKD_IG_TOKEN"), os.environ.get("HESCHECKD_IG_USER_ID")
        if not tok or not uid:
            return self.unavailable(tag, "HESCHECKD_IG_TOKEN / HESCHECKD_IG_USER_ID not set")
        t = normalize_tag(tag)
        async with httpx.AsyncClient(timeout=25) as c:
            r = await c.get(f"{BASE}/ig_hashtag_search", params={"user_id": uid, "q": t, "access_token": tok})
            if r.status_code != 200 or not r.json().get("data"):
                return self.unavailable(tag, f"hashtag search failed: HTTP {r.status_code}", "blocked")
            hid = r.json()["data"][0]["id"]
            r = await c.get(f"{BASE}/{hid}/recent_media", params={
                "user_id": uid, "limit": 50, "access_token": tok,
                "fields": "id,caption,like_count,comments_count,timestamp,permalink"})
        if r.status_code != 200:
            return self.unavailable(tag, f"recent_media failed: HTTP {r.status_code}", "blocked")
        media = r.json().get("data", [])
        tagged = [m for m in media if tag_in_text(tag, m.get("caption", ""))]
        now = datetime.now(timezone.utc)
        ages = []
        for m in tagged:
            try:
                ages.append((now - datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00"))).days)
            except Exception:
                pass
        likes = sorted(m.get("like_count", 0) for m in tagged)
        ev = Evidence(tag=tag, source="instagram", origin="graph_api", items_viewed=len(media),
                      tagged_items=len(tagged), status="ok" if media else "empty",
                      last_7d=sum(1 for a in ages if a <= 7), last_30d=sum(1 for a in ages if a <= 30),
                      likes_max=likes[-1] if likes else None,
                      likes_median=likes[len(likes) // 2] if likes else None,
                      collected_at=now.isoformat(timespec="seconds"),
                      notes="Graph API hides usernames, so owner/author spread is unavailable")
        return ev
