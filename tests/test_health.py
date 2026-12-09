import asyncio, os, sqlite3
from hescheckd import health, scheduler
from hescheckd.models import Evidence


def mem():
    return sqlite3.connect(":memory:")


def test_state_machine_degrades_breaks_and_recovers_with_alerts_only_on_change():
    db = mem()
    assert health.record(db, "youtube", True) is None                # unknown -> healthy: silent
    ch = health.record(db, "youtube", False, "layout changed")
    assert ch and (ch.old, ch.new) == ("healthy", "degraded")
    ch = health.record(db, "youtube", False, "layout changed")
    assert ch and ch.new == "broken"
    assert health.record(db, "youtube", False) is None               # still broken: no repeat alert
    ch = health.record(db, "youtube", True)
    assert ch and ch.new == "healthy"


def test_empty_from_unhealthy_source_is_not_trusted():
    db = mem()
    health.record(db, "youtube", True)
    health.record(db, "youtube", False)                               # degraded
    e = Evidence(tag="t", source="youtube", status="empty")
    out = health.apply_health(db, [e])[0]
    assert out.status == "unavailable" and "canary not healthy" in out.notes


def test_empty_from_healthy_source_and_collector_data_are_kept():
    db = mem()
    health.record(db, "youtube", True)
    e1 = Evidence(tag="t", source="youtube", status="empty")
    e2 = Evidence(tag="t", source="tiktok", status="not_found", origin="collector")
    out = health.apply_health(db, [e1, e2])
    assert out[0].status == "empty" and out[1].status == "not_found"


def test_empty_with_unknown_health_is_not_trusted():
    db = mem()                                                        # canary never ran
    out = health.apply_health(db, [Evidence(tag="t", source="news", status="empty")])[0]
    assert out.status == "unavailable"


class FakeAdapter:
    def __init__(self, ev): self.ev = ev
    async def fetch(self, tag): return self.ev


def test_canary_run_flags_broken_adapter_and_survives_crash():
    db = mem()
    good = Evidence(tag="kopi", source="youtube", status="ok", items_viewed=5)
    bad = Evidence(tag="kopi", source="news", status="error", notes="bad RSS")

    class Crash:
        async def fetch(self, tag): raise RuntimeError("boom")

    ctl = {"youtube": ("kopi", lambda e: e.status == "ok" and e.items_viewed > 0),
           "news": ("kopi", lambda e: e.status == "ok"), "mastodon": ("coffee", lambda e: e.status == "ok")}
    ad = {"youtube": lambda: FakeAdapter(good), "news": lambda: FakeAdapter(bad), "mastodon": Crash}
    asyncio.run(health.run_canaries(db, ad, ctl))                    # first run: records fails=1
    changes = asyncio.run(health.run_canaries(db, ad, ctl))
    states = {r[0]: r[1] for r in db.execute("SELECT source,state FROM health")}
    assert states == {"youtube": "healthy", "news": "broken", "mastodon": "broken"}
    assert {c.source for c in changes} == {"news", "mastodon"}


def test_send_alert_writes_log_without_telegram(tmp_path, monkeypatch):
    monkeypatch.delenv("HESCHECKD_TELEGRAM_TOKEN", raising=False)
    log = tmp_path / "a.log"
    where = asyncio.run(health.send_alert("hello", str(log)))
    assert where == "log" and "hello" in log.read_text()


def test_scheduled_run_refreshes_only_stale_tags_respects_cap_and_alerts(tmp_path):
    cfg = scheduler.load_config(None)
    cfg["run"].update(db=str(tmp_path / "t.db"), alert_log=str(tmp_path / "a.log"),
                      pause_seconds=0, max_tags_per_run=1)
    cfg["watchlist"]["tags"] = ["a", "b"]
    calls = []

    async def fake_gather(tag):
        calls.append(tag)
        return [Evidence(tag=tag, source="youtube", status="empty")]

    async def nosleep(_): pass

    good = Evidence(tag="kopi", source="youtube", status="ok", items_viewed=1)
    ctl = {"youtube": ("kopi", lambda e: e.status == "ok")}
    ad = {"youtube": lambda: FakeAdapter(good)}
    s = asyncio.run(scheduler.run_scheduled(cfg, fake_gather, nosleep, ad, ctl))
    assert calls == ["a"] and s["refreshed"] == ["a"] and s["skipped"] == ["b"]
    s2 = asyncio.run(scheduler.run_scheduled(cfg, fake_gather, nosleep, ad, ctl))
    assert calls == ["a", "b"] and s2["skipped"] == ["a"]            # 'a' still fresh, 'b' now refreshed
