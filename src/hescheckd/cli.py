from __future__ import annotations
import argparse, asyncio, json, sys
import time
from . import audit, cache, health
from .adapters import ingest
from .adapters.youtube import YouTubeAdapter
from .adapters.news_rss import NewsRssAdapter
from .adapters.canary import MastodonCanary, canary_ok
from .adapters.session_token import SessionTokenAdapter
from .adapters.graph_api import InstagramGraphAdapter
from .adapters.provider import ProviderAdapter
from .scoring import score
from .variants import generate


async def gather(tag: str, timings: dict | None = None):
    adapters = [YouTubeAdapter(), NewsRssAdapter(), MastodonCanary(),
                InstagramGraphAdapter(), SessionTokenAdapter("tiktok"),
                SessionTokenAdapter("x"), ProviderAdapter("tiktok")]
    async def timed(a):
        t0 = time.perf_counter()
        try:
            return await a.fetch(tag)
        finally:
            if timings is not None:
                timings[f"{a.source}:{a.origin}"] = round((time.perf_counter() - t0) * 1000)

    res = await asyncio.gather(*(timed(a) for a in adapters), return_exceptions=True)
    out = []
    for a, r in zip(adapters, res):
        out.append(r if not isinstance(r, Exception) else a.unavailable(tag, f"crashed: {r!r}", "error"))
    return out


def merge(fresh, cached):
    """Collector/token/provider evidence from the cache wins over an 'unavailable'
    placeholder for the same source."""
    have = {e.source for e in cached if e.usable}
    return cached + [e for e in fresh if not (e.source in have and not e.usable)]


def evaluate_full(db, tag: str, live: bool = True, expected_owner: str | None = None, trigger: str = "check"):
    """Return (verdict, evidence list used for it). Every live collection is audited."""
    cached = cache.get_all(db, tag)
    fresh = []
    if live:
        timings: dict = {}
        raw = asyncio.run(gather(tag, timings))
        audit.record(db, tag, raw, trigger, timings)          # log what the source said, before health rewrites it
        fresh = health.apply_health(db, raw)
    for e in fresh:
        if e.usable:
            cache.put(db, e)
    evs = merge(fresh, cached) if fresh else cached
    return score(tag, evs, expected_owner), evs


def evaluate(db, tag: str, live: bool = True, expected_owner: str | None = None):
    return evaluate_full(db, tag, live, expected_owner)[0]


def print_verdict(v):
    print(f"#{v.tag}: {v.label}  (confidence {v.confidence}{', phrase collision' if v.collision else ''})")
    for r in v.reasons:
        print("  -", r)
    print("  sources:", ", ".join(f"{k}={s}" for k, s in sorted(v.sources.items())))


def main(argv=None):
    p = argparse.ArgumentParser(prog="hescheckd")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check one tag")
    c.add_argument("tag"); c.add_argument("--db", default="hescheckd.db")
    c.add_argument("--no-live", action="store_true", help="score cached/ingested evidence only")
    c.add_argument("--expected-owner", help="brand/event expected to own the tag (improves owner detection)")
    sv = sub.add_parser("serve", help="run the HTTP API + worker (needs: pip install -e .[service])")
    sv.add_argument("--host", default="127.0.0.1"); sv.add_argument("--port", type=int, default=8080)
    sv.add_argument("--db", default="hescheckd.db")
    i = sub.add_parser("ingest", help="load browser-collector JSON into the cache")
    i.add_argument("file"); i.add_argument("--db", default="hescheckd.db")
    sg = sub.add_parser("suggest", help="rule-based alternative tags")
    sg.add_argument("tag"); sg.add_argument("--brand"); sg.add_argument("--limit", type=int, default=12)
    sg.add_argument("--verify", type=int, default=0, metavar="N", help="check the top N candidates with live sources")
    sg.add_argument("--export", metavar="FILE", help="write candidates as a list for the browser collector")
    sg.add_argument("--db", default="hescheckd.db")
    co = sub.add_parser("collect", help="read TikTok tag pages in YOUR dedicated browser profile")
    co.add_argument("tags", nargs="*"); co.add_argument("--from", dest="from_file", help="candidates JSON from `suggest --export`")
    co.add_argument("--profile", required=True, help="dedicated Chrome profile dir (not your personal profile)")
    co.add_argument("--chromium", default=None); co.add_argument("--headless", action="store_true")
    co.add_argument("--db", default="hescheckd.db"); co.add_argument("--out", help="also write the JSON here")
    au = sub.add_parser("audit", help="show the collection audit log")
    au.add_argument("--db", default="hescheckd.db"); au.add_argument("--tag"); au.add_argument("--source")
    au.add_argument("--limit", type=int, default=30); au.add_argument("--summary", action="store_true")
    au.add_argument("--purge", action="store_true", help=f"delete rows older than {audit.RETENTION_DAYS} days")
    sub.add_parser("canary", help="check that the pipeline works")
    h = sub.add_parser("health", help="show source health"); h.add_argument("--db", default="hescheckd.db")
    r = sub.add_parser("run-scheduled", help="canaries + alerts + watchlist refresh (run from cron)")
    r.add_argument("--config", default=None)
    a = p.parse_args(argv)

    if a.cmd == "canary":
        ok = asyncio.run(canary_ok()); print("canary", "ok" if ok else "FAILED"); return 0 if ok else 1
    if a.cmd == "serve":
        import os, uvicorn
        os.environ["HESCHECKD_DB"] = a.db
        uvicorn.run("hescheckd.service.app:create_app", factory=True, host=a.host, port=a.port)
        return 0
    if a.cmd == "run-scheduled":
        from .scheduler import load_config, run_scheduled
        s = asyncio.run(run_scheduled(load_config(a.config)))
        print(json.dumps(s, ensure_ascii=False, indent=1)); return 0
    if a.cmd == "collect":
        from .collector.tiktok import collect
        tags = list(a.tags)
        if a.from_file:
            tags += [c["tag"] for c in json.load(open(a.from_file))]
        evs = collect(tags, a.profile, a.chromium, a.headless)
        db = cache.connect(a.db)
        for e in evs:
            audit.record(db, e.tag, [e], "collector")
            cache.put(db, e)
            print(f"#{e.tag}: tiktok={e.status} tagged={e.tagged_items}/{e.items_viewed} {e.notes}")
        if a.out:
            json.dump([e.to_dict() for e in evs], open(a.out, "w"), ensure_ascii=False, indent=1)
        return 0
    if a.cmd == "suggest":
        cands = generate(a.tag, brand=a.brand, limit=a.limit)
        if a.export:
            json.dump([{"tag": c.tag, "rule": c.rule} for c in cands], open(a.export, "w"), indent=1)
            print(f"wrote {len(cands)} candidates to {a.export}")
        db = cache.connect(a.db)
        for n, c in enumerate(cands):
            line = f"  #{c.tag:<28} {c.rule:<16} {c.note}"
            if n < a.verify:
                line += f"\n      -> {evaluate(db, c.tag).label} (server-side sources only; confirm on TikTok/Instagram)"
            print(line)
        return 0
    db = cache.connect(a.db)
    if a.cmd == "audit":
        if a.purge:
            print(f"purged {audit.purge(db)} rows"); return 0
        if a.summary:
            for r in audit.summary(db):
                print(f"{r['source']:<10} {r['origin']:<10} attempts={r['attempts']} usable={r['usable']} "
                      f"blocks={r['blocks']} success={r['success_rate']:.0%}")
            return 0
        for r in audit.query(db, a.tag, a.source, a.limit):
            print(f"{time.strftime('%m-%d %H:%M:%S', time.localtime(r['ts']))} {r['trigger']:<9} #{r['tag']:<22} "
                  f"{r['source']}:{r['origin']:<9} {r['status']:<13} {r['duration_ms'] if r['duration_ms'] is not None else '-'}ms {r['note']}")
        return 0
    if a.cmd == "health":
        health.connect(db)
        for src, st, fails, since, note in db.execute("SELECT * FROM health ORDER BY source"):
            print(f"{src:<10} {st:<9} fails={fails} {note}")
        return 0
    if a.cmd == "ingest":
        evs = ingest.load_file(a.file)
        for e in evs:
            audit.record(db, e.tag, [e], "ingest")
            cache.put(db, e)
        print(f"ingested {len(evs)} evidence records"); return 0
    print_verdict(evaluate(db, a.tag, live=not a.no_live, expected_owner=a.expected_owner))
    return 0


if __name__ == "__main__":
    sys.exit(main())
