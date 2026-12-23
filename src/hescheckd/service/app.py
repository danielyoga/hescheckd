"""FastAPI app. Internal-team service (docs/PRD-service.md stage S1).

Auth: every /v1 call needs X-API-Key == $HESCHECKD_API_KEY. The app refuses to start without a
key unless HESCHECKD_ALLOW_NO_AUTH=1 (local development only)."""
from __future__ import annotations
import csv, hmac, io, os, threading
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from .. import audit, cache, health
from ..variants import generate
from . import jobs, watchlist, worker


class Item(BaseModel):
    tag: str
    expected_owner: str | None = None


class CheckRequest(BaseModel):
    items: list[Item] = Field(min_length=1)
    refresh: bool = False


class WatchRequest(BaseModel):
    tag: str
    expected_owner: str | None = None
    interval_hours: int = 24


class SuggestRequest(BaseModel):
    tag: str
    brand: str | None = None
    limit: int = Field(default=12, ge=1, le=30)


def create_app(db_path: str | None = None, start_worker: bool | None = None) -> FastAPI:
    db_path = db_path or os.environ.get("HESCHECKD_DB", "hescheckd.db")
    api_key = os.environ.get("HESCHECKD_API_KEY")
    if not api_key and os.environ.get("HESCHECKD_ALLOW_NO_AUTH") != "1":
        raise RuntimeError("set HESCHECKD_API_KEY (or HESCHECKD_ALLOW_NO_AUTH=1 for local development)")
    if start_worker is None:
        start_worker = os.environ.get("HESCHECKD_NO_WORKER") != "1"
    jobs.connect(db_path); cache.connect(db_path)
    stop = threading.Event()

    @asynccontextmanager
    async def lifespan(app):
        if start_worker:
            worker.start_background(db_path, stop)
        yield
        stop.set()

    app = FastAPI(title="hescheckd", version="0.2.0", lifespan=lifespan)

    def auth(x_api_key: str | None = Header(default=None)):
        if api_key and not (x_api_key and hmac.compare_digest(x_api_key, api_key)):
            raise HTTPException(401, "missing or wrong X-API-Key")

    def db():
        return jobs.connect(db_path)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.post("/v1/checks", status_code=202, dependencies=[Depends(auth)])
    def create_check(req: CheckRequest):
        try:
            items = jobs.clean_items([i.model_dump() for i in req.items])
        except jobs.BadRequest as e:
            raise HTTPException(422, str(e))
        d = db()
        jid = jobs.create(d, items, req.refresh)
        return {"id": jid, "status": "queued", "tags": [i["tag"] for i in items],
                "poll": f"/v1/checks/{jid}"}

    @app.get("/v1/checks/{jid}", dependencies=[Depends(auth)])
    def get_check(jid: str, format: str = Query("json", pattern="^(json|csv)$")):
        j = jobs.get(db(), jid)
        if not j:
            raise HTTPException(404, "unknown job")
        if format == "csv":
            buf = io.StringIO(); w = csv.writer(buf)
            w.writerow(["tag", "verdict", "confidence", "collision", "evidence_age_s", "reasons"])
            for r in j["results"]:
                w.writerow([r["tag"], r.get("label") or r.get("error", ""), r.get("confidence", ""),
                            r.get("collision", ""), r.get("evidence_age_s", ""), " | ".join(r.get("reasons", []))])
            return PlainTextResponse(buf.getvalue(), media_type="text/csv")
        return j

    @app.post("/v1/suggestions", dependencies=[Depends(auth)])
    def suggestions(req: SuggestRequest):
        tag = req.tag.strip().lstrip("#")
        if not jobs.TAG_RE.match(tag):
            raise HTTPException(422, "invalid tag")
        return {"tag": tag, "candidates": [{"tag": c.tag, "rule": c.rule, "note": c.note}
                                            for c in generate(tag, brand=req.brand, limit=req.limit)],
                "note": "unverified; submit them to POST /v1/checks to verify"}

    @app.post("/v1/watchlist", status_code=201, dependencies=[Depends(auth)])
    def watch_add(req: WatchRequest):
        try:
            return watchlist.add(db(), req.tag, req.expected_owner, req.interval_hours)
        except jobs.BadRequest as e:
            raise HTTPException(422, str(e))

    @app.get("/v1/watchlist", dependencies=[Depends(auth)])
    def watch_list():
        return {"entries": watchlist.list_all(db())}

    @app.get("/v1/watchlist/events", dependencies=[Depends(auth)])
    def watch_events(limit: int = Query(50, ge=1, le=200)):
        return {"events": watchlist.events(db(), limit)}

    @app.delete("/v1/watchlist/{tag}", status_code=204, dependencies=[Depends(auth)])
    def watch_remove(tag: str):
        if not watchlist.remove(db(), tag):
            raise HTTPException(404, "not on the watchlist")

    @app.get("/v1/audit", dependencies=[Depends(auth)])
    def audit_log(tag: str | None = None, source: str | None = None, limit: int = Query(100, ge=1, le=1000)):
        d = cache.connect(db_path)
        return {"entries": audit.query(d, tag, source, limit), "summary_24h": audit.summary(d)}

    @app.get("/v1/health", dependencies=[Depends(auth)])
    def source_health():
        d = cache.connect(db_path); health.connect(d)
        rows = d.execute("SELECT source,state,fails,note FROM health ORDER BY source").fetchall()
        return {"sources": [{"source": s, "state": st, "fails": f, "note": n} for s, st, f, n in rows],
                "queue_depth": jobs.queue_depth(db())}

    return app
