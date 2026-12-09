"""Evidence from the browser collector (user's own signed-in browser).

The collector (extension, local helper or agent run) emits JSON in the shape of
docs/agent-prompt-collect-evidence.md. This module validates it and converts it
to Evidence. No credentials ever pass through: only public post fields."""
from __future__ import annotations
import json
from typing import Any
from ..models import Evidence, Account, STATUSES

_MAP = {"login required": "login_required", "rate limited": "rate_limited",
        "not found": "not_found", "hashtag not found": "not_found",
        "couldn't find this hashtag": "not_found"}


def _num(v):
    return v if isinstance(v, (int, float)) else None


def from_collector(d: dict[str, Any]) -> Evidence:
    status = _MAP.get(d.get("status", ""), d.get("status", "error"))
    if status not in STATUSES:
        status = "error"
    rec = d.get("recency") or {}
    accts = [Account(handle=a.get("handle", ""), tagged_items=int(a.get("tagged_items", 0)),
                     looks_like_brand=bool(a.get("looks_like_brand")), evidence=a.get("evidence", ""))
             for a in d.get("top_accounts", [])]
    coll = str(d.get("meaning_collision", "none")).strip().lower()
    return Evidence(
        tag=d["tag"], source=d["platform"], status=status, origin="collector",
        items_viewed=int(_num(d.get("items_viewed")) or 0),
        tagged_items=int(_num(d.get("tagged_items")) or 0),
        other_accounts=_num(d.get("other_accounts_using_tag")),
        top_accounts=accts, owner_signals=list(d.get("owner_signals", [])),
        bucket_text=None if d.get("bucket_text") in (None, "not shown") else d["bucket_text"],
        last_7d=_num(rec.get("last_7d")), last_30d=_num(rec.get("last_30d")),
        likes_median=_num(d.get("likes_median")), likes_max=_num(d.get("likes_max")),
        co_tags=list(d.get("co_tags", [])),
        meaning_collision=not (coll.startswith("none") or coll in ("", "not checked")),
        notes=d.get("notes", ""), collected_at=d.get("collected_at"))


def load_file(path: str) -> list[Evidence]:
    data = json.load(open(path, encoding="utf-8"))
    return [from_collector(x) for x in (data if isinstance(data, list) else [data])]
