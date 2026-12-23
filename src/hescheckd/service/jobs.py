"""SQLite job queue for async bulk checks. One row per request, results stored as JSON."""
from __future__ import annotations
import json, re, secrets, sqlite3, time
from datetime import date

MAX_ITEMS = 20
TAG_RE = re.compile(r"^[\w]{2,60}$", re.UNICODE)


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=30)
    db.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, status TEXT, items TEXT, refresh INT,"
               " created REAL, started REAL, finished REAL, results TEXT, error TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS usage(day TEXT PRIMARY KEY, live_checks INT)")
    db.commit()
    return db


class BadRequest(ValueError):
    pass


def clean_items(raw) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise BadRequest("items must be a non-empty list")
    if len(raw) > MAX_ITEMS:
        raise BadRequest(f"at most {MAX_ITEMS} tags per request")
    out, seen = [], set()
    for it in raw:
        tag = (it.get("tag") if isinstance(it, dict) else it)
        if not isinstance(tag, str):
            raise BadRequest("each item needs a tag string")
        tag = tag.strip().lstrip("#")
        if not TAG_RE.match(tag):
            raise BadRequest(f"invalid tag: {tag[:40]!r} (letters, digits, underscore; 2-60 chars)")
        if tag.lower() in seen:
            continue
        seen.add(tag.lower())
        owner = it.get("expected_owner") if isinstance(it, dict) else None
        if owner is not None and (not isinstance(owner, str) or len(owner) > 80):
            raise BadRequest("expected_owner must be a string up to 80 chars")
        out.append({"tag": tag, "expected_owner": owner or None})
    return out


def create(db, items: list[dict], refresh: bool = False) -> str:
    jid = secrets.token_urlsafe(9)
    db.execute("INSERT INTO jobs(id,status,items,refresh,created) VALUES(?,?,?,?,?)",
               (jid, "queued", json.dumps(items), int(refresh), time.time()))
    db.commit()
    return jid


def claim_next(db) -> dict | None:
    row = db.execute("SELECT id, items, refresh FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
    if not row:
        return None
    cur = db.execute("UPDATE jobs SET status='running', started=? WHERE id=? AND status='queued'", (time.time(), row[0]))
    db.commit()
    if cur.rowcount != 1:      # another worker took it
        return None
    return {"id": row[0], "items": json.loads(row[1]), "refresh": bool(row[2])}


def finish(db, jid: str, results: list[dict], error: str | None = None) -> None:
    db.execute("UPDATE jobs SET status=?, finished=?, results=?, error=? WHERE id=?",
               ("failed" if error else "done", time.time(), json.dumps(results, ensure_ascii=False), error, jid))
    db.commit()


def get(db, jid: str) -> dict | None:
    r = db.execute("SELECT id,status,items,refresh,created,started,finished,results,error FROM jobs WHERE id=?",
                   (jid,)).fetchone()
    if not r:
        return None
    return {"id": r[0], "status": r[1], "items": json.loads(r[2]), "refresh": bool(r[3]), "created": r[4],
            "started": r[5], "finished": r[6], "results": json.loads(r[7]) if r[7] else [], "error": r[8]}


def queue_depth(db) -> int:
    return db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]


def take_live_budget(db, cap: int) -> bool:
    """Daily cap on live collections (human pace is enforced here, not left to callers)."""
    day = date.today().isoformat()
    db.execute("INSERT OR IGNORE INTO usage VALUES(?,0)", (day,))
    n = db.execute("SELECT live_checks FROM usage WHERE day=?", (day,)).fetchone()[0]
    if n >= cap:
        return False
    db.execute("UPDATE usage SET live_checks=live_checks+1 WHERE day=?", (day,))
    db.commit()
    return True
