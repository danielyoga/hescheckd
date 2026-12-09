"""Source health: canary checks against control tags, state machine, alerts.

A source returning zero results only counts as 'empty' evidence while its canary is
healthy; otherwise an empty result is downgraded to 'unavailable' so a broken adapter
can never read as 'safe to claim'."""
from __future__ import annotations
import os, sqlite3, time, asyncio
from dataclasses import dataclass
import httpx
from .models import Evidence
from .adapters.youtube import YouTubeAdapter
from .adapters.news_rss import NewsRssAdapter
from .adapters.canary import MastodonCanary

# control tags that always have results in a working adapter
CONTROLS = {"youtube": ("kopi", lambda e: e.status == "ok" and e.items_viewed > 0),
            "news": ("kopi", lambda e: e.status == "ok" and e.items_viewed > 0),
            "mastodon": ("coffee", lambda e: e.status == "ok")}
ADAPTERS = {"youtube": YouTubeAdapter, "news": NewsRssAdapter, "mastodon": MastodonCanary}
DEGRADED_AFTER, BROKEN_AFTER = 1, 2     # consecutive failures


def connect(db: sqlite3.Connection) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS health(source TEXT PRIMARY KEY, state TEXT, fails INT, since REAL, note TEXT)")


def get_state(db, source: str) -> str:
    connect(db)
    row = db.execute("SELECT state FROM health WHERE source=?", (source,)).fetchone()
    return row[0] if row else "unknown"


def next_state(fails: int) -> str:
    return "broken" if fails >= BROKEN_AFTER else "degraded" if fails >= DEGRADED_AFTER else "healthy"


@dataclass
class Change:
    source: str
    old: str
    new: str
    note: str

    def text(self) -> str:
        return f"hescheckd: source '{self.source}' {self.old} -> {self.new}. {self.note}".strip()


def record(db, source: str, ok: bool, note: str = "") -> Change | None:
    """Apply one canary result. Returns a Change only when the state changed."""
    connect(db)
    row = db.execute("SELECT state, fails FROM health WHERE source=?", (source,)).fetchone()
    old, fails = (row[0], row[1]) if row else ("unknown", 0)
    fails = 0 if ok else fails + 1
    new = next_state(fails)
    db.execute("INSERT OR REPLACE INTO health VALUES(?,?,?,?,?)",
               (source, new, fails, time.time() if new != old else (db.execute("SELECT since FROM health WHERE source=?", (source,)).fetchone() or [time.time()])[0], note))
    db.commit()
    # first-ever healthy result is not worth an alert
    if new != old and not (old == "unknown" and new == "healthy"):
        return Change(source, old, new, note)
    return None


async def run_canaries(db, adapters=None, controls=None) -> list[Change]:
    adapters = adapters or ADAPTERS
    controls = controls or CONTROLS
    changes = []
    for src, cls in adapters.items():
        tag, check = controls[src]
        try:
            ev = await cls().fetch(tag)
            ok, note = check(ev), ev.notes or ev.status
        except Exception as e:           # a crash is a failed canary, not a crash
            ok, note = False, f"crashed: {type(e).__name__}"
        ch = record(db, src, ok, "" if ok else note)
        if ch:
            changes.append(ch)
    return changes


def apply_health(db, evidence: list[Evidence]) -> list[Evidence]:
    """Downgrade 'empty' from sources whose canary is not healthy. Collector evidence
    (own browser) is not covered by server canaries and is left alone."""
    out = []
    for e in evidence:
        if e.status == "empty" and e.origin == "server" and e.source in CONTROLS \
                and get_state(db, e.source) not in ("healthy",):
            e.status, e.notes = "unavailable", (e.notes + " | empty not trusted: canary not healthy").strip(" |")
        out.append(e)
    return out


async def send_alert(text: str, log_path: str = "hescheckd-alerts.log") -> str:
    """Telegram if configured, always append to a local log. Returns where it went."""
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    tok, chat = os.environ.get("HESCHECKD_TELEGRAM_TOKEN"), os.environ.get("HESCHECKD_TELEGRAM_CHAT")
    if not (tok and chat):
        return "log"
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text})
        return "telegram" if r.status_code == 200 else f"log (telegram HTTP {r.status_code})"
    except Exception as e:
        return f"log (telegram {type(e).__name__})"
