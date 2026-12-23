import os, time
os.environ["HESCHECKD_NO_PACE"] = "1"
import pytest
from fastapi.testclient import TestClient
from hescheckd import cache
from hescheckd.models import Verdict, Evidence
from hescheckd.service import app as appmod, jobs, watchlist

H = {"X-API-Key": "k"}


def evaluator(labels):
    """Returns the next label from the list on every call."""
    it = iter(labels)
    def ev(db, tag, live, owner):
        e = Evidence(tag=tag, source="youtube", tagged_items=1)
        cache.put(db, e)
        return Verdict(tag, next(it), [], {"youtube:server": "ok"}), [e]
    return ev


@pytest.fixture
def db(tmp_path):
    d = jobs.connect(str(tmp_path / "w.db")); cache.connect(str(tmp_path / "w.db")); watchlist.connect(d)
    return d


def run(db, labels, steps):
    sent, ev = [], evaluator(labels)
    t = time.time() + 10      # entries are due from creation time
    for dt in steps:
        t += dt
        watchlist.run_due(db, ev, alert=lambda x: sent.append(x) or "test", now=t)
    return sent


H1, H24 = 3600, 24 * 3600


def test_baseline_is_silent_then_confirmed_change_alerts_once(db):
    watchlist.add(db, "#Foo")
    # baseline, then a different label twice in a row (rechecked after 1h) -> one alert
    sent = run(db, ["Unknown", "Saturated", "Saturated", "Saturated"], [0, H24, H1, H24])
    assert sent == ["#Foo: Unknown -> Saturated"]
    assert watchlist.get(db, "Foo")["label"] == "Saturated"
    assert watchlist.events(db)[0]["new"] == "Saturated"


def test_single_flap_is_ignored(db):
    watchlist.add(db, "Foo")
    sent = run(db, ["Unknown", "Owned, low traction", "Unknown", "Unknown"], [0, H24, H1, H24])
    assert sent == [] and watchlist.get(db, "Foo")["label"] == "Unknown"
    assert watchlist.get(db, "Foo")["pending_label"] is None


def test_not_due_entries_are_not_checked(db):
    watchlist.add(db, "Foo")
    sent = run(db, ["Unknown", "Saturated"], [0, 60])      # second step only 60 s later
    assert sent == [] and watchlist.get(db, "Foo")["pending_label"] is None


def test_failed_check_changes_nothing(db):
    watchlist.add(db, "Foo")
    def failing(db_, tag, live, owner):
        raise RuntimeError("x")
    out = watchlist.run_due(db, failing, now=time.time() + 10)
    assert out[0]["error"] and watchlist.get(db, "Foo")["label"] is None


def test_validation_and_limits(db):
    with pytest.raises(jobs.BadRequest):
        watchlist.add(db, "a b")
    with pytest.raises(jobs.BadRequest):
        watchlist.add(db, "ok", interval_h=0)
    for i in range(watchlist.MAX_ENTRIES):
        watchlist.add(db, f"tag{i}")
    with pytest.raises(jobs.BadRequest):
        watchlist.add(db, "onemore")
    watchlist.add(db, "tag1", "Brand")          # updating an existing entry is still allowed
    assert watchlist.get(db, "tag1")["expected_owner"] == "Brand"


def test_api_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("HESCHECKD_API_KEY", "k")
    c = TestClient(appmod.create_app(str(tmp_path / "a.db"), start_worker=False))
    assert c.post("/v1/watchlist", json={"tag": "#Foo", "interval_hours": 12}).status_code == 401
    r = c.post("/v1/watchlist", json={"tag": "#Foo", "expected_owner": "Bar", "interval_hours": 12}, headers=H)
    assert r.status_code == 201 and r.json()["interval_hours"] == 12
    assert c.post("/v1/watchlist", json={"tag": "x y"}, headers=H).status_code == 422
    assert [e["tag"] for e in c.get("/v1/watchlist", headers=H).json()["entries"]] == ["Foo"]
    assert c.get("/v1/watchlist/events", headers=H).json() == {"events": []}
    assert c.delete("/v1/watchlist/foo", headers=H).status_code == 204
    assert c.delete("/v1/watchlist/foo", headers=H).status_code == 404
