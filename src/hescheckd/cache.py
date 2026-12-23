from __future__ import annotations
import json, sqlite3, time
from .models import Evidence

TTL = 24 * 3600


def connect(path: str = "hescheckd.db") -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS evidence(tag TEXT, source TEXT, origin TEXT, ts REAL, body TEXT,"
               " PRIMARY KEY(tag, source, origin))")
    return db


def put(db, ev: Evidence) -> None:
    db.execute("INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?)",
               (ev.tag.lower(), ev.source, ev.origin, time.time(), json.dumps(ev.to_dict(), ensure_ascii=False)))
    db.commit()


def get_all(db, tag: str, ttl: float = TTL) -> list[Evidence]:
    rows = db.execute("SELECT body, ts FROM evidence WHERE tag=?", (tag.lower(),)).fetchall()
    return [Evidence.from_dict(json.loads(b)) for b, ts in rows if time.time() - ts <= ttl]


def newest_age(db, tag: str) -> float | None:
    """Seconds since the freshest cached evidence for this tag (None if nothing cached)."""
    row = db.execute("SELECT MAX(ts) FROM evidence WHERE tag=?", (tag.lower(),)).fetchone()
    return None if not row or row[0] is None else time.time() - row[0]
