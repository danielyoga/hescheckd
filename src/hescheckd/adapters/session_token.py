"""Optional session-token adapters for TikTok / Instagram / X.

STATUS: skeleton, NOT implemented, NOT tested (these hosts are captcha/login
walled from this environment). It defines the safety contract so a real
implementation cannot skip it:

* token comes only from an environment variable (never logged, never committed)
* use a throwaway account on your own network, never a client's account
* hard per-source daily request budget and per-tag page-load cap
* on captcha / 401 / 403 / 429 the adapter STOPS, marks itself degraded and the
  caller serves cache. No retries with new IPs, no captcha solving.
"""
from __future__ import annotations
import os, time, sqlite3
from ..models import Evidence
from .base import Adapter

ENV = {"tiktok": "HESCHECKD_TIKTOK_SESSION", "instagram": "HESCHECKD_IG_SESSION",
       "x": "HESCHECKD_X_SESSION"}


class Budget:
    def __init__(self, db: sqlite3.Connection, source: str, daily_cap: int = 20):
        self.db, self.source, self.cap = db, source, daily_cap
        db.execute("CREATE TABLE IF NOT EXISTS budget(source TEXT, day TEXT, n INT, PRIMARY KEY(source,day))")

    def take(self) -> bool:
        day = time.strftime("%Y-%m-%d")
        row = self.db.execute("SELECT n FROM budget WHERE source=? AND day=?", (self.source, day)).fetchone()
        n = row[0] if row else 0
        if n >= self.cap:
            return False
        self.db.execute("INSERT OR REPLACE INTO budget VALUES(?,?,?)", (self.source, day, n + 1))
        self.db.commit()
        return True


class SessionTokenAdapter(Adapter):
    origin = "token"

    def __init__(self, source: str):
        self.source = source

    async def fetch(self, tag: str) -> Evidence:
        if not os.environ.get(ENV[self.source]):
            return self.unavailable(tag, f"{ENV[self.source]} not set (adapter disabled)")
        return self.unavailable(tag, "session-token extraction not implemented yet; "
                                     "needs testing from the owner's own network")
