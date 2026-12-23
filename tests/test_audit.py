import os, time
os.environ["HESCHECKD_NO_PACE"] = "1"
import pytest
from fastapi.testclient import TestClient
from hescheckd import audit, cache, cli
from hescheckd.models import Evidence
from hescheckd.service import app as appmod, jobs, worker


@pytest.fixture
def db(tmp_path):
    return cache.connect(str(tmp_path / "a.db"))


def test_record_query_and_no_secret_fields(db):
    evs = [Evidence(tag="Foo", source="youtube", status="ok", notes="x" * 500),
           Evidence(tag="Foo", source="news", status="blocked", notes="HTTP 403")]
    assert audit.record(db, "Foo", evs, "check", {"youtube:server": 840}) == 2
    rows = audit.query(db, "#foo")
    assert {r["source"] for r in rows} == {"youtube", "news"}
    yt = next(r for r in rows if r["source"] == "youtube")
    assert yt["duration_ms"] == 840 and len(yt["note"]) == audit.NOTE_MAX and yt["trigger"] == "check"
    assert set(rows[0]) == {"ts", "tag", "source", "origin", "status", "duration_ms", "note", "trigger"}


def test_summary_counts_usable_and_blocks(db):
    audit.record(db, "a", [Evidence(tag="a", source="youtube", status="ok"),
                           Evidence(tag="a", source="youtube", status="error"),
                           Evidence(tag="a", source="tiktok", status="captcha", origin="collector")], "check")
    s = {(r["source"], r["origin"]): r for r in audit.summary(db)}
    assert s[("youtube", "server")]["attempts"] == 2 and s[("youtube", "server")]["success_rate"] == 0.5
    assert s[("tiktok", "collector")]["blocks"] == 1


def test_purge_removes_only_old_rows(db):
    audit.record(db, "old", [Evidence(tag="old", source="news")], "check")
    db.execute("UPDATE audit SET ts=?", (time.time() - 100 * 86400,)); db.commit()
    audit.record(db, "new", [Evidence(tag="new", source="news")], "check")
    assert audit.purge(db) == 1 and [r["tag"] for r in audit.query(db)] == ["new"]


def test_live_evaluation_is_audited_with_timings_and_raw_status(db, monkeypatch):
    async def fake_gather(tag, timings=None):
        if timings is not None:
            timings["youtube:server"] = 12
        return [Evidence(tag=tag, source="youtube", status="empty")]
    monkeypatch.setattr(cli, "gather", fake_gather)
    cli.evaluate_full(db, "Foo", True, None, trigger="api")
    r = audit.query(db, "foo")[0]
    # raw status is logged; the health rewrite ("empty" -> "unavailable") must not hide what the source said
    assert r["status"] == "empty" and r["duration_ms"] == 12 and r["trigger"] == "api"
    cli.evaluate_full(db, "Foo", False)              # cached-only evaluation collects nothing
    assert len(audit.query(db, "foo")) == 1


def test_api_exposes_audit(tmp_path, monkeypatch):
    monkeypatch.setenv("HESCHECKD_API_KEY", "k")
    path = str(tmp_path / "s.db")
    c = TestClient(appmod.create_app(path, start_worker=False))
    audit.record(cache.connect(path), "foo", [Evidence(tag="foo", source="youtube", status="ok")], "api")
    assert c.get("/v1/audit").status_code == 401
    j = c.get("/v1/audit?tag=foo", headers={"X-API-Key": "k"}).json()
    assert j["entries"][0]["source"] == "youtube" and j["summary_24h"][0]["attempts"] == 1


def test_unconfigured_adapters_are_not_logged(db):
    evs = [Evidence(tag="a", source="x", origin="token", status="unavailable", notes="HESCHECKD_X_SESSION not set (adapter disabled)"),
           Evidence(tag="a", source="youtube", status="unavailable", notes="HTTP 503")]
    assert audit.record(db, "a", evs, "check") == 1
