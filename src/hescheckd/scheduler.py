"""One scheduled run: canaries -> alerts on state change -> optional watchlist refresh.
Started by cron / launchd / Task Scheduler; it runs once and exits (see deploy/)."""
from __future__ import annotations
import asyncio, random, tomllib
from . import audit, cache, health
from .scoring import score


def load_config(path: str | None) -> dict:
    cfg = {"run": {"db": "hescheckd.db", "alert_log": "hescheckd-alerts.log",
                   "pause_seconds": 4, "max_tags_per_run": 10, "cache_hours": 24},
           "watchlist": {"tags": []}}
    if path:
        with open(path, "rb") as f:
            user = tomllib.load(f)
        for k in cfg:
            cfg[k].update(user.get(k, {}))
    return cfg


async def run_scheduled(cfg: dict, gather=None, sleep=asyncio.sleep, adapters=None, controls=None) -> dict:
    from .cli import gather as default_gather
    gather = gather or default_gather
    run = cfg["run"]
    db = cache.connect(run["db"])
    summary = {"changes": [], "alerts": [], "refreshed": [], "skipped": [], "verdicts": {}}

    for ch in await health.run_canaries(db, adapters, controls):
        summary["changes"].append(ch.text())
        summary["alerts"].append(await health.send_alert(ch.text(), run["alert_log"]))

    ttl = run["cache_hours"] * 3600
    done = 0
    for tag in cfg["watchlist"]["tags"]:
        fresh = [e for e in cache.get_all(db, tag, ttl) if e.origin == "server"]
        if fresh or done >= run["max_tags_per_run"]:
            summary["skipped"].append(tag)
            continue
        raw = await gather(tag)
        audit.record(db, tag, raw, "scheduler")
        evs = health.apply_health(db, raw)
        for e in evs:
            if e.usable:
                cache.put(db, e)
        summary["refreshed"].append(tag)
        done += 1
        await sleep(run["pause_seconds"] + random.random() * 2)    # polite pacing
    for tag in cfg["watchlist"]["tags"]:
        summary["verdicts"][tag] = score(tag, cache.get_all(db, tag, ttl)).label
    return summary
