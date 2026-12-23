import os
os.environ["HESCHECKD_NO_PACE"] = "1"
import pytest
from fastapi.testclient import TestClient
from hescheckd.models import Verdict, Evidence
from hescheckd.service import app as appmod, jobs, worker


def fake_eval(db, tag, live, owner):
    from hescheckd import cache
    ev = Evidence(tag=tag, source="youtube", tagged_items=1)
    if live:
        cache.put(db, ev)
    return Verdict(tag, "Unknown", ["fake"], {"youtube:server": "ok"}), [ev]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HESCHECKD_API_KEY", "k")
    db = str(tmp_path / "t.db")
    app = appmod.create_app(db, start_worker=False)
    return TestClient(app), db


H = {"X-API-Key": "k"}


def test_requires_key_and_refuses_to_start_without_one(client, monkeypatch):
    c, _ = client
    assert c.post("/v1/checks", json={"items": [{"tag": "abc"}]}).status_code == 401
    monkeypatch.delenv("HESCHECKD_API_KEY"); monkeypatch.delenv("HESCHECKD_ALLOW_NO_AUTH", raising=False)
    with pytest.raises(RuntimeError):
        appmod.create_app(":memory:", start_worker=False)


def test_bulk_check_roundtrip_and_cache(client):
    c, db = client
    r = c.post("/v1/checks", json={"items": [{"tag": "#Foo", "expected_owner": "Bar"}, {"tag": "foo"}, {"tag": "baz"}]}, headers=H)
    assert r.status_code == 202 and r.json()["tags"] == ["Foo", "baz"]      # deduped, '#' stripped
    jid = r.json()["id"]
    assert c.get(f"/v1/checks/{jid}", headers=H).json()["status"] == "queued"
    d = jobs.connect(db)
    assert worker.run_once(d, evaluate=fake_eval, sleep=lambda s: None)
    j = c.get(f"/v1/checks/{jid}", headers=H).json()
    assert j["status"] == "done" and [x["tag"] for x in j["results"]] == ["Foo", "baz"]
    assert j["results"][0]["from_cache"] is False and j["results"][0]["expected_owner"] == "Bar"
    # second request: served from cache; refresh=true forces live
    jid2 = c.post("/v1/checks", json={"items": [{"tag": "Foo"}]}, headers=H).json()["id"]
    worker.run_once(d, evaluate=fake_eval)
    assert c.get(f"/v1/checks/{jid2}", headers=H).json()["results"][0]["from_cache"] is True
    jid3 = c.post("/v1/checks", json={"items": [{"tag": "Foo"}], "refresh": True}, headers=H).json()["id"]
    worker.run_once(d, evaluate=fake_eval)
    assert c.get(f"/v1/checks/{jid3}", headers=H).json()["results"][0]["from_cache"] is False


def test_csv_export(client):
    c, db = client
    jid = c.post("/v1/checks", json={"items": [{"tag": "foo"}]}, headers=H).json()["id"]
    worker.run_once(jobs.connect(db), evaluate=fake_eval)
    r = c.get(f"/v1/checks/{jid}?format=csv", headers=H)
    assert r.status_code == 200 and r.text.splitlines()[0].startswith("tag,verdict") and "foo,Unknown" in r.text


def test_validation(client):
    c, _ = client
    assert c.post("/v1/checks", json={"items": []}, headers=H).status_code == 422
    assert c.post("/v1/checks", json={"items": [{"tag": "a b"}]}, headers=H).status_code == 422
    too_many = [{"tag": f"tag{i}"} for i in range(21)]
    assert c.post("/v1/checks", json={"items": too_many}, headers=H).status_code == 422
    assert c.get("/v1/checks/nope", headers=H).status_code == 404


def test_one_failing_tag_does_not_sink_the_batch(client):
    c, db = client
    def flaky(db_, tag, live, owner):
        if tag == "bad":
            raise RuntimeError("adapter exploded")
        return fake_eval(db_, tag, live, owner)
    jid = c.post("/v1/checks", json={"items": [{"tag": "bad"}, {"tag": "good"}]}, headers=H).json()["id"]
    worker.run_once(jobs.connect(db), evaluate=flaky)
    res = c.get(f"/v1/checks/{jid}", headers=H).json()["results"]
    assert "exploded" in res[0]["error"] and res[1]["label"] == "Unknown"


def test_daily_cap_blocks_live_checks_but_not_cached(client, monkeypatch):
    c, db = client
    monkeypatch.setattr(worker, "DAILY_CAP", 1)
    jid = c.post("/v1/checks", json={"items": [{"tag": "one"}, {"tag": "two"}]}, headers=H).json()["id"]
    worker.run_once(jobs.connect(db), evaluate=fake_eval)
    res = c.get(f"/v1/checks/{jid}", headers=H).json()["results"]
    assert res[0]["label"] == "Unknown" and "cap" in res[1]["error"]


def test_suggestions_and_health(client):
    c, _ = client
    r = c.post("/v1/suggestions", json={"tag": "kopisore", "brand": "Kopi"}, headers=H)
    assert r.status_code == 200 and r.json()["candidates"]
    assert "queue_depth" in c.get("/v1/health", headers=H).json()
