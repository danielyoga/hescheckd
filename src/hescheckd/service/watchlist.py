"""Watchlist (PRD-service F7): re-check tags on a schedule, alert only on a confirmed change.

Debounce: a flaky source can flip a verdict (e.g. Unknown <-> Owned) for one run. A new
label is only committed and alerted after TWO consecutive checks agree; the confirming
re-check is scheduled after RECHECK_SECONDS instead of the full interval. The first
check of a new entry records a baseline silently."""
from __future__ import annotations
import asyncio, os, time
from .. import health
from . import jobs, worker

MAX_ENTRIES = 100
RECHECK_SECONDS = 3600
MIN_INTERVAL_H, MAX_INTERVAL_H = 1, 168


def connect(db) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS watch(key TEXT PRIMARY KEY, tag TEXT, expected_owner TEXT,"
               " interval_h INT, label TEXT, pending TEXT, last_checked REAL, next_due REAL, created REAL)")
    db.execute("CREATE TABLE IF NOT EXISTS watch_events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL,"
               " tag TEXT, old_label TEXT, new_label TEXT, text TEXT, sent_via TEXT)")
    db.commit()


def add(db, tag: str, expected_owner: str | None = None, interval_h: int = 24) -> dict:
    connect(db)
    tag = tag.strip().lstrip("#")
    if not jobs.TAG_RE.match(tag):
        raise jobs.BadRequest("invalid tag")
    if not MIN_INTERVAL_H <= interval_h <= MAX_INTERVAL_H:
        raise jobs.BadRequest(f"interval_hours must be {MIN_INTERVAL_H}-{MAX_INTERVAL_H}")
    if expected_owner is not None and len(expected_owner) > 80:
        raise jobs.BadRequest("expected_owner too long")
    n = db.execute("SELECT COUNT(*) FROM watch").fetchone()[0]
    exists = db.execute("SELECT 1 FROM watch WHERE key=?", (tag.lower(),)).fetchone()
    if not exists and n >= MAX_ENTRIES:
        raise jobs.BadRequest(f"watchlist is full ({MAX_ENTRIES} tags)")
    now = time.time()
    db.execute("INSERT INTO watch(key,tag,expected_owner,interval_h,created,next_due) VALUES(?,?,?,?,?,?)"
               " ON CONFLICT(key) DO UPDATE SET tag=excluded.tag, expected_owner=excluded.expected_owner,"
               " interval_h=excluded.interval_h", (tag.lower(), tag, expected_owner or None, interval_h, now, now))
    db.commit()
    return get(db, tag)


def get(db, tag: str) -> dict | None:
    connect(db)
    r = db.execute("SELECT tag,expected_owner,interval_h,label,pending,last_checked,next_due,created"
                   " FROM watch WHERE key=?", (tag.strip().lstrip("#").lower(),)).fetchone()
    return _row(r) if r else None


def _row(r) -> dict:
    return {"tag": r[0], "expected_owner": r[1], "interval_hours": r[2], "label": r[3],
            "pending_label": r[4], "last_checked": r[5], "next_due": r[6], "created": r[7]}


def list_all(db) -> list[dict]:
    connect(db)
    return [_row(r) for r in db.execute(
        "SELECT tag,expected_owner,interval_h,label,pending,last_checked,next_due,created FROM watch ORDER BY tag")]


def remove(db, tag: str) -> bool:
    connect(db)
    cur = db.execute("DELETE FROM watch WHERE key=?", (tag.strip().lstrip("#").lower(),))
    db.commit()
    return cur.rowcount > 0


def events(db, limit: int = 50) -> list[dict]:
    connect(db)
    return [{"ts": r[0], "tag": r[1], "old": r[2], "new": r[3], "text": r[4], "sent_via": r[5]}
            for r in db.execute("SELECT ts,tag,old_label,new_label,text,sent_via FROM watch_events"
                                " ORDER BY id DESC LIMIT ?", (limit,))]


def apply_result(db, key: str, new_label: str, now: float, interval_h: int) -> tuple[str, str] | None:
    """Update state for one finished check. Returns (old, new) when a change is CONFIRMED."""
    old, pending = db.execute("SELECT label, pending FROM watch WHERE key=?", (key,)).fetchone()
    change = None
    if old is None:                                    # baseline, silent
        label, pend, due = new_label, None, now + interval_h * 3600
    elif new_label == old:                             # stable (also cancels a pending flip)
        label, pend, due = old, None, now + interval_h * 3600
    elif pending == new_label:                         # second consecutive agreement
        label, pend, due, change = new_label, None, now + interval_h * 3600, (old, new_label)
    else:                                              # first sighting of a different label
        label, pend, due = old, new_label, now + RECHECK_SECONDS
    db.execute("UPDATE watch SET label=?, pending=?, last_checked=?, next_due=? WHERE key=?",
               (label, pend, now, due, key))
    db.commit()
    return change


def run_due(db, evaluate=None, alert=None, max_n: int = 1, now: float | None = None) -> list[dict]:
    """Check up to max_n due entries. alert(text)->str is awaited via asyncio.run (None = log only)."""
    connect(db)
    now = now or time.time()
    due = db.execute("SELECT key,tag,expected_owner,interval_h FROM watch WHERE next_due<=? ORDER BY next_due LIMIT ?",
                     (now, max_n)).fetchall()
    out = []
    for key, tag, owner, interval_h in due:
        try:
            res = worker.check_one(db, {"tag": tag, "expected_owner": owner}, True, evaluate, "watchlist")
        except Exception as e:
            res = {"label": None, "error": f"{type(e).__name__}: {e}"}
        if not res.get("label"):                       # cap reached or adapter crash: retry later, no state change
            db.execute("UPDATE watch SET next_due=? WHERE key=?", (now + RECHECK_SECONDS, key))
            db.commit()
            out.append({"tag": tag, "error": res.get("error")})
            continue
        change = apply_result(db, key, res["label"], now, interval_h)
        item = {"tag": tag, "label": res["label"], "changed": bool(change)}
        if change:
            text = f"#{tag}: {change[0]} -> {change[1]}"
            sent = (alert or _default_alert)(text)
            db.execute("INSERT INTO watch_events(ts,tag,old_label,new_label,text,sent_via) VALUES(?,?,?,?,?,?)",
                       (now, tag, change[0], change[1], text, sent))
            db.commit()
            item["alert"] = sent
        out.append(item)
    return out


def _default_alert(text: str) -> str:
    return asyncio.run(health.send_alert("watchlist " + text, os.environ.get("HESCHECKD_ALERT_LOG", "hescheckd-alerts.log")))
