"""Mastodon is canary-only: zero weight in verdicts. A passing canary means the
pipeline and network work, so an 'empty' result elsewhere is trustworthy."""
from __future__ import annotations
import httpx
from datetime import datetime, timezone
from ..models import Evidence
from .base import Adapter, normalize_tag


class MastodonCanary(Adapter):
    source = "mastodon"

    async def fetch(self, tag: str) -> Evidence:
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.get(f"https://mastodon.social/api/v1/tags/{normalize_tag(tag)}")
            if r.status_code != 200:
                return self.unavailable(tag, f"HTTP {r.status_code}", "blocked")
            h = r.json().get("history", [])
            uses = sum(int(x["uses"]) for x in h)
            return Evidence(tag=tag, source="mastodon", status="ok" if uses else "empty",
                            tagged_items=uses, notes="canary only, zero weight",
                            collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        except Exception as e:
            return self.unavailable(tag, f"request failed: {type(e).__name__}", "error")


async def canary_ok() -> bool:
    ev = await MastodonCanary().fetch("coffee")
    return ev.status == "ok"
