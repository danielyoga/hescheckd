"""Audit log (PRD-service F11): one row per collection attempt on a source.

Records what was asked, of which source, when, and how it ended, so a ToS review or a
"why did this verdict change" question can be answered later. It stores NO credentials,
URLs or captured page content: only tag, source, origin, status, duration and a short
note. Rows older than RETENTION_DAYS are purged."""
from __future__ import annotations
import sqlite3, time

RETENTION_DAYS = 90
NOTE_MAX = 200


def connect(db: sqlite3.Connection) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, tag TEXT,"
               " source TEXT, origin TEXT, status TEXT, duration_ms INT, note TEXT, trigger TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS audit_ts ON audit(ts)")
    db.commit()


def record(db, tag: str, evidence, trigger: str, timings: dict | None = None) -> int:
    """Log each Evidence of one collection. timings maps "source:origin" -> milliseconds."""
    connect(db)
    now, timings = time.time(), timings or {}
    # adapters that are not configured made no request; logging them would only dilute success rates
    evidence = [e for e in evidence if not (e.status == "unavailable" and "not set" in (e.notes or ""))]
    rows = [(now, tag.lower(), e.source, e.origin, e.status, timings.get(f"{e.source}:{e.origin}"),
             (e.notes or "")[:NOTE_MAX], trigger) for e in evidence]
    db.executemany("INSERT INTO audit(ts,tag,source,origin,status,duration_ms,note,trigger) VALUES(?,?,?,?,?,?,?,?)", rows)
    db.commit()
    return len(rows)


def purge(db, days: int = RETENTION_DAYS, now: float | None = None) -> int:
    connect(db)
    cur = db.execute("DELETE FROM audit WHERE ts < ?", ((now or time.time()) - days * 86400,))
    db.commit()
    return cur.rowcount


def query(db, tag: str | None = None, source: str | None = None, limit: int = 100) -> list[dict]:
    connect(db)
    sql, args = "SELECT ts,tag,source,origin,status,duration_ms,note,trigger FROM audit WHERE 1=1", []
    if tag:
        sql += " AND tag=?"; args.append(tag.strip().lstrip("#").lower())
    if source:
        sql += " AND source=?"; args.append(source)
    sql += " ORDER BY id DESC LIMIT ?"; args.append(max(1, min(limit, 1000)))
    return [dict(zip(("ts", "tag", "source", "origin", "status", "duration_ms", "note", "trigger"), r))
            for r in db.execute(sql, args)]


def summary(db, hours: int = 24, now: float | None = None) -> list[dict]:
    """Per source: attempts and how many gave usable evidence (ok/empty/not_found)."""
    connect(db)
    since = (now or time.time()) - hours * 3600
    out = []
    for src, org, n, good, blocked in db.execute(
            "SELECT source, origin, COUNT(*), SUM(status IN ('ok','empty','not_found')),"
            " SUM(status IN ('blocked','captcha','rate_limited','login_required'))"
            " FROM audit WHERE ts>=? GROUP BY source, origin ORDER BY source", (since,)):
        out.append({"source": src, "origin": org, "attempts": n, "usable": good or 0, "blocks": blocked or 0,
                    "success_rate": round((good or 0) / n, 3)})
    return out
