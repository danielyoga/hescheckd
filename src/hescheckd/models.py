"""Evidence model shared by every adapter and by the browser collector."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

# Statuses an adapter can report. Anything other than "ok", "empty" and "not_found"
# means the source gave NO evidence. "empty" is only trusted when the canary passed.
# "not_found" = the platform itself says the tag does not exist (TikTok: "Couldn't find
# this hashtag"); stronger than "empty", but it can also mean a banned/restricted tag.
STATUSES = {"ok", "empty", "not_found", "blocked", "login_required", "rate_limited",
            "captcha", "unavailable", "error"}

# Sources that carry an Indonesian audience and may influence a verdict.
# Mastodon/Bluesky are canary-only (zero weight), see docs/PRD.md section 6a.
SOCIAL = {"tiktok", "instagram", "x"}
WEIGHTED = SOCIAL | {"youtube", "news"}


@dataclass
class Account:
    handle: str
    tagged_items: int = 0
    looks_like_brand: bool = False
    evidence: str = ""


@dataclass
class Evidence:
    tag: str
    source: str                      # tiktok | instagram | x | youtube | news | mastodon | bluesky
    status: str = "ok"
    items_viewed: int = 0
    tagged_items: int = 0            # items whose caption/title carries the tag
    other_accounts: Optional[int] = None   # distinct non-top accounts using the tag
    top_accounts: list[Account] = field(default_factory=list)
    owner_signals: list[str] = field(default_factory=list)  # e.g. brand @mentions, event names
    bucket_text: Optional[str] = None
    last_7d: Optional[int] = None
    last_30d: Optional[int] = None
    likes_median: Optional[float] = None
    likes_max: Optional[float] = None
    co_tags: list[str] = field(default_factory=list)
    meaning_collision: bool = False
    notes: str = ""
    collected_at: Optional[str] = None
    origin: str = "server"           # server | collector | token | provider | graph_api

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Evidence":
        d = dict(d)
        d["top_accounts"] = [Account(**a) if not isinstance(a, Account) else a
                             for a in d.get("top_accounts", [])]
        known = {k for k in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})

    @property
    def usable(self) -> bool:
        return self.status in {"ok", "empty", "not_found"}


@dataclass
class Verdict:
    tag: str
    label: str
    reasons: list[str]
    sources: dict[str, str]          # source -> status
    collision: bool = False
    confidence: str = "low"          # low | medium
