"""Processes queued jobs one tag at a time with pacing and a daily cap."""
from __future__ import annotations
import os, threading, time
from dataclasses import asdict
from .. import cache, cli
from . import jobs

PACE_SECONDS = float(os.environ.get("HESCHECKD_PACE", "2"))
DAILY_CAP = int(os.environ.get("HESCHECKD_DAILY_CAP", "500"))
WATCH_POLL_SECONDS = float(os.environ.get("HESCHECKD_WATCH_POLL", "60"))


def check_one(db, item: dict, refresh: bool, evaluate=None, trigger: str = "api") -> dict:
    """One tag -> result dict. Uses cached evidence (<24h) unless refresh is set."""
    evaluate = evaluate or (lambda d, t, lv, ow: cli.evaluate_full(d, t, lv, ow, trigger=trigger))
    tag, owner = item["tag"], item.get("expected_owner")
    age = cache.newest_age(db, tag)
    use_cache = (not refresh) and age is not None and age <= cache.TTL
    live = not use_cache
    if live and not jobs.take_live_budget(db, DAILY_CAP):
        return {"tag": tag, "error": "daily live-check cap reached; try tomorrow or use cached results",
                "label": None}
    verdict, evs = evaluate(db, tag, live, owner)
    newest = cache.newest_age(db, tag)
    return {"tag": tag, "label": verdict.label, "confidence": verdict.confidence,
            "collision": verdict.collision, "reasons": verdict.reasons, "sources": verdict.sources,
            "expected_owner": owner, "from_cache": use_cache,
            "evidence_age_s": None if newest is None else round(newest),
            "evidence": [e.to_dict() for e in evs]}


def run_once(db, evaluate=None, sleep=time.sleep) -> bool:
    job = jobs.claim_next(db)
    if not job:
        return False
    results, err = [], None
    try:
        for n, item in enumerate(job["items"]):
            if n and not os.environ.get("HESCHECKD_NO_PACE"):
                sleep(PACE_SECONDS)
            try:
                results.append(check_one(db, item, job["refresh"], evaluate))
            except Exception as e:           # one bad tag must not sink the batch
                results.append({"tag": item["tag"], "label": None, "error": f"{type(e).__name__}: {e}"})
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
    jobs.finish(db, job["id"], results, err)
    return True


def start_background(db_path: str, stop: threading.Event) -> threading.Thread:
    def loop():
        db = jobs.connect(db_path)
        cache.connect(db_path)
        from . import watchlist
        last_watch = 0.0
        while not stop.is_set():
            if run_once(db):
                continue
            if time.time() - last_watch >= WATCH_POLL_SECONDS:     # one due tag per pass, paced
                last_watch = time.time()
                try:
                    watchlist.run_due(db, max_n=1)
                except Exception as e:           # never let the watcher kill the worker
                    print(f"watchlist error: {type(e).__name__}: {e}")
            stop.wait(1.0)
    t = threading.Thread(target=loop, name="hescheckd-worker", daemon=True)
    t.start()
    return t
