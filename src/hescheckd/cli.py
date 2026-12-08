from __future__ import annotations
import argparse, asyncio, sys
from . import cache
from .adapters import ingest
from .adapters.youtube import YouTubeAdapter
from .adapters.news_rss import NewsRssAdapter
from .adapters.canary import MastodonCanary, canary_ok
from .adapters.session_token import SessionTokenAdapter
from .adapters.graph_api import InstagramGraphAdapter
from .adapters.provider import ProviderAdapter
from .scoring import score


async def gather(tag: str):
    adapters = [YouTubeAdapter(), NewsRssAdapter(), MastodonCanary(),
                InstagramGraphAdapter(), SessionTokenAdapter("tiktok"),
                SessionTokenAdapter("x"), ProviderAdapter("tiktok")]
    res = await asyncio.gather(*(a.fetch(tag) for a in adapters), return_exceptions=True)
    out = []
    for a, r in zip(adapters, res):
        out.append(r if not isinstance(r, Exception) else a.unavailable(tag, f"crashed: {r!r}", "error"))
    return out


def merge(fresh, cached):
    """Collector/token/provider evidence from the cache wins over an 'unavailable'
    placeholder for the same source."""
    have = {e.source for e in cached if e.usable}
    return cached + [e for e in fresh if not (e.source in have and not e.usable)]


def main(argv=None):
    p = argparse.ArgumentParser(prog="hescheckd")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check one tag")
    c.add_argument("tag"); c.add_argument("--db", default="hescheckd.db")
    c.add_argument("--no-live", action="store_true", help="score cached/ingested evidence only")
    i = sub.add_parser("ingest", help="load browser-collector JSON into the cache")
    i.add_argument("file"); i.add_argument("--db", default="hescheckd.db")
    sub.add_parser("canary", help="check that the pipeline works")
    a = p.parse_args(argv)

    if a.cmd == "canary":
        ok = asyncio.run(canary_ok()); print("canary", "ok" if ok else "FAILED"); return 0 if ok else 1
    db = cache.connect(a.db)
    if a.cmd == "ingest":
        evs = ingest.load_file(a.file)
        for e in evs: cache.put(db, e)
        print(f"ingested {len(evs)} evidence records"); return 0
    cached = cache.get_all(db, a.tag)
    fresh = [] if a.no_live else asyncio.run(gather(a.tag))
    for e in fresh:
        if e.usable: cache.put(db, e)
    evs = merge(fresh, cached) if fresh else cached
    v = score(a.tag, evs)
    print(f"#{a.tag}: {v.label}  (confidence {v.confidence}{', phrase collision' if v.collision else ''})")
    for r in v.reasons: print("  -", r)
    print("  sources:", ", ".join(f"{k}={s}" for k, s in sorted(v.sources.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
