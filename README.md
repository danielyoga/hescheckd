# hescheckd

Hashtag claimability checker for Indonesian campaigns. Given a tag it returns a verdict
(Unknown / Claimable / Rideable / Saturated / Owned, low traction / Owned, event ended /
Owned and saturated) with the evidence behind it. See `docs/PRD.md` and `docs/calibration.md`.

```bash
pip install -e ".[dev]"
hescheckd check jadiinmaumu                       # live server-side sources + cached collector data
hescheckd ingest docs/examples/collector-output.json   # load browser-collector JSON
hescheckd check jadiinmaumu --no-live             # score only cached/ingested evidence
hescheckd canary                                  # quick pipeline check
hescheckd suggest LanjutTerus --brand Foo --verify 3 --export cands.json   # rule-based alternatives
hescheckd run-scheduled --config hescheckd.toml   # canaries + alerts + watchlist refresh (run from cron)
hescheckd health                                  # per-source health state
hescheckd collect --profile ~/.hescheckd-chrome --from cands.json   # TikTok tag pages in YOUR dedicated browser profile (pip install playwright)
pytest
```

Example evidence for the calibration tags: `docs/examples/calibration-evidence.json` (counts for some tags are APPROXIMATIONS written from pasted pages, not exact measurements).

## What is implemented and tested

| Piece | State |
|---|---|
| TikTok collector (`collect`) | implemented; page classifier, parsing and scoring tested on synthetic pages and a mock page in real Chromium (39 tests total). NOT verified against live TikTok: expect to adjust `EXTRACT_JS` on the first real run. Stops on screen-time, captcha, login wall, rate limit. Use a dedicated profile, never your personal TikTok |
| Rule-based alternative tags (`suggest`) | implemented, 5 tests; candidates are only as good as the checker (server-side verification gives mostly Unknown without TikTok/Instagram) |
| Scheduler (`run-scheduled`), health states, alerts | implemented, 7 tests, live run OK; Telegram alert path untested live (needs your bot token); cron/systemd examples in `deploy/` |
| Scoring and verdict rules | implemented, incl. TikTok `not_found` => Claimable (low confidence); thresholds fit only 5 calibration tags |
| YouTube hashtag adapter (plain HTTP) | implemented, live-tested 2026-12-07, tag-presence filter and concentration owner |
| Google News RSS (collision/brand) | implemented, live 200; feed terms are personal/non-commercial |
| Mastodon canary | implemented, zero weight in verdicts |
| Browser-collector ingest (TikTok, Instagram, X) | implemented; collector itself not built (see `docs/agent-prompt-collect-evidence.md`) |
| Instagram Graph API | implemented from docs, UNTESTED (needs Business account and App Review) |
| Session-token adapters (TikTok/X) | skeleton only, safety contract defined, not implemented |
| Paid provider adapter | stub only, provider not chosen |

Without TikTok/Instagram/X evidence the tool returns Unknown unless YouTube shows a clear owner.
Empty results from a source whose canary is not healthy are downgraded to unavailable, so a broken adapter never reads as "free".
That is deliberate: all five calibration tags were empty on free sources and owned on TikTok.
Rules: read-only, no captcha or login-wall bypass, no IP rotation; on a block an adapter stops and the cache is served.
