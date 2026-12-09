# hescheckd

Hashtag claimability checker for Indonesian campaigns. Given a tag it returns a verdict
(Unknown / Claimable / Rideable / Saturated / Owned, low traction / Owned, event ended /
Owned and saturated) with the evidence behind it. See `docs/PRD.md` and `docs/calibration.md`.

```bash
pip install -e ".[dev]"
hescheckd check jadiinmaumu                       # live server-side sources + cached collector data
hescheckd ingest docs/examples/collector-output.json   # load browser-collector JSON
hescheckd check jadiinmaumu --no-live             # score only cached/ingested evidence
hescheckd canary                                  # pipeline health check
pytest
```

## What is implemented and tested

| Piece | State |
|---|---|
| Scoring and verdict rules | implemented, 21 tests, incl. TikTok `not_found` => Claimable (low confidence); thresholds fit only 5 calibration tags |
| YouTube hashtag adapter (plain HTTP) | implemented, live-tested 2026-12-07, tag-presence filter and concentration owner |
| Google News RSS (collision/brand) | implemented, live 200; feed terms are personal/non-commercial |
| Mastodon canary | implemented, zero weight in verdicts |
| Browser-collector ingest (TikTok, Instagram, X) | implemented; collector itself not built (see `docs/agent-prompt-collect-evidence.md`) |
| Instagram Graph API | implemented from docs, UNTESTED (needs Business account and App Review) |
| Session-token adapters (TikTok/X) | skeleton only, safety contract defined, not implemented |
| Paid provider adapter | stub only, provider not chosen |

Without TikTok/Instagram/X evidence the tool returns Unknown unless YouTube shows a clear owner.
That is deliberate: all five calibration tags were empty on free sources and owned on TikTok.
Rules: read-only, no captcha or login-wall bypass, no IP rotation; on a block an adapter stops and the cache is served.
