# hescheckd as a service — PRD (v0.1 draft, 2026-12-16)

Extends `docs/PRD.md` (the checker's verdict model, sources and calibration). That document stays the ground truth for *how a verdict is made*. This one defines *how it is delivered as a service* and what must change from the v1 decisions.

## 0. What changed, and what it overturns

PRD.md section 12 decided: internal use only, hosted on the owner's own machine, no LLM. A service breaks the first two as soon as anyone outside the owner uses it. This draft therefore proposes **staged exposure** rather than a straight jump:

| Stage | Who uses it | Hosting | Gray-area sources |
|---|---|---|---|
| S0 (today) | owner, CLI | own machine | allowed |
| S1 Internal service | owner's team (a handful of people) | one always-on box (home server or small VPS) | allowed, human pace |
| S2 Closed beta | invited agencies / social media managers | cloud VM + one residential collector node | **only with legal review**; official or licensed sources preferred |
| S3 Public / paid | anyone | cloud | gray-area sources removed or replaced; terms reviewed |

Decision needed: confirm S1 as the first target. Everything below is written for S1 with S2 noted where it changes the design.

## 1. Problem and value

Campaign teams pick a hashtag, and cannot tell in minutes whether it is free, already owned by a brand, or saturated. The check today is manual: open TikTok, YouTube, Instagram, X, news, read captions, guess ownership.

Evidence that this matters, from the Konten data pulled on 2026-12-10 (70 active campaigns, 132 unique brand-declared tags): many are generic words (`MLBB`, `affiliate`, `trading`, `inherit`, `wicker`, `fjord`, `sasa`, `josephine`) that carry phrase-collision risk, and several brands reuse the same tags across campaigns (`bigbangfestival2026`, `CushionWardah`, `ANOA`). Nobody is checking these before launch.

**Service promise:** give a tag, get a verdict with evidence in seconds, and a list of verified alternatives if it is not claimable.

## 2. Users and jobs

1. **Social media manager / campaign planner** — "Is `#X` safe to launch?" Needs a verdict, the reason, and 3 alternatives. Wants a bulk check of a whole campaign's tag set.
2. **Campaign owner / agency lead** — "Are our declared tags still ours, or has someone taken them?" Needs monitoring and an alert when a tag turns saturated or gets owned by someone else.
3. **Operator (the owner)** — needs source health, alerts when a collector breaks, and cost/rate visibility.

Not users in S1: creators/clippers, brands buying analytics.

## 3. Scope

### In scope (S1)
- Single and bulk tag check (up to 20 tags per request).
- Verdict classes unchanged from PRD.md section 5, plus per-source evidence and confidence.
- Rule-based alternative suggestions, each re-checked (PRD.md section 7, no LLM).
- Watchlist: a tag set re-checked on a schedule, alert on verdict change.
- Campaign import: paste a campaign brief or a list of tags. A Konten adapter (token from an env var, never logged) is **optional** and only for the owner's own account.
- Health page and canary alerts (already built: `health.py`, `scheduler.py`).
- Small web UI + JSON API + CLI.

### Out of scope (S1)
- Public sign-up, billing, multi-tenant isolation.
- Posting, scheduling or engagement automation. Read-only, always.
- Any bypass of blocks: no IP rotation, no captcha or login-wall circumvention.
- LLM-generated suggestions (revisit after trust is established).

## 4. Functional requirements

| ID | Requirement | Notes |
|---|---|---|
| F1 | `POST /v1/checks` with 1–20 tags returns a job id; `GET /v1/checks/{id}` returns results | Async because TikTok collection takes about 5 s per tag and may queue |
| F2 | Each result: verdict, confidence, per-source status, tagged-item counts ("at least N"), top accounts, owner signals, co-tags, collection time, evidence age | Mirrors `Verdict` and `Evidence` in the code |
| F3 | Results cached 24 h; the response states the evidence age; `refresh=true` forces recollection, rate-limited per user | Existing `cache.py` |
| F4 | A source with unhealthy canary is reported "unavailable", never as empty | Already implemented in `apply_health` |
| F5 | Zero results never yields Claimable on its own: needs at least 2 healthy sources including a social platform, or TikTok `not_found` flagged low confidence | Already implemented |
| F6 | `POST /v1/suggestions` returns up to N variants, each verified, ranked by verdict | Existing `variants.py` and `suggest --verify` |
| F7 | Watchlist: add tag set, interval (daily default), alert channel (Telegram first); alert only on verdict or health state change | Existing alert dedupe logic |
| F8 | Owner rule requires a link to a declared brand or event name, not merely a concentrated small account | **New, from the 2026-12-10 run:** 4 of 6 "Owned" verdicts on thin YouTube-only evidence named unrelated channels |
| F9 | Optional input `expected_owner` (brand, event) improves owner detection and returns "owned by expected owner" vs "owned by someone else" | Konten gives brand per campaign |
| F10 | Export results as CSV/JSON | |
| F11 | Audit log of every collection request (source, time, outcome) | Needed for ToS review and debugging |

## 5. Non-functional requirements

- **Latency:** cached tag under 1 s; fresh tag with server-side sources only under 10 s; with TikTok collector under 30 s p95 for a single tag. Bulk is async.
- **Pace:** collector keeps human pace (about 1 tag per 4 s, daily caps per source). Cap is enforced in the service, not left to callers.
- **Availability:** best effort in S1. A broken source degrades the verdict and is stated; the service does not guess.
- **Cost:** S1 target near zero marginal cost (own hardware, plain HTTP). Paid provider and Instagram Graph API are optional adapters, off by default.
- **Privacy / security:** no user data in outbound requests; tokens only in env or secret store; the Konten token and any session cookie never in logs, DB or repo. Collected public captions stored only as aggregates plus the minimum evidence needed (account handles, counts), retention 30 days.
- **Observability:** per-source success rate, canary state, queue depth, cache hit ratio.

## 6. Architecture (service)

```
UI / API  ->  job queue  ->  collectors
                |              |- server adapters: YouTube page, Google News RSS, canary
                |              |- browser collector node (TikTok, later Instagram) in a dedicated profile
                |              '- optional adapters: session token, provider, Graph API
                v
          evidence store (SQLite -> Postgres at S2)  ->  scorer  ->  verdict
                ^
          scheduler (canaries, watchlist)  ->  alerts (Telegram)
```

- Keep the existing Python core (`scoring`, `adapters`, `health`, `variants`). Add a thin API layer (FastAPI) and a worker; SQLite is fine for S1.
- The **collector node must stay on a residential IP with a real browser profile**; it pulls jobs from the queue. A cloud-only deployment would not work for TikTok, which is why S2 needs a split.
- Collector protocol is the existing JSON evidence schema (`docs/examples/collector-output.json`), so the node can be swapped without touching the scorer.

## 7. Verdicts: known gaps to close before anyone relies on it

1. **No TikTok evidence in the cloud runs.** The 132-tag batch gave 126 Unknown and 6 Owned, because only YouTube and news worked (YouTube answered for 102 tags, news for 67, after retries). The service is not useful until the TikTok collector is run live and its extractor tuned.
2. **Owner rule over-fires on thin evidence** (F8).
3. **Calibration is circular and small:** 5 hand-labelled tags whose thresholds were tuned on themselves. Need a labelled set of at least 50 tags (the 132 Konten tags give declared owners; labels still need a person).
4. **No Claimable validation:** no fresh, banned or made-up tag has been checked live.
5. **Adapter flakiness:** YouTube and news dropped out intermittently from the cloud container. Add retry with backoff and a per-source circuit breaker.

## 8. Success metrics

- **Accuracy:** on a labelled set of at least 50 tags, at least 80 % of verdicts match human labels, and zero "Claimable" on a tag a human judged owned or saturated (false Claimable is the costly error).
- **Coverage:** at least 90 % of checks have at least one healthy social-platform source.
- **Speed:** median bulk check of 20 tags done in under 3 minutes.
- **Reliability:** canary detects a broken adapter within 24 h; no silent bad verdicts.
- **Adoption (S1):** at least 3 real campaigns pre-checked before launch within the first month; user rates the verdict "useful" in at least 70 % of cases.

## 9. Legal, ToS and risk

- Collector reads public pages in the owner's own logged-in profile at human pace; this is a ToS gray area for TikTok, Instagram and X. Acceptable for internal S1 only. **S2 and S3 need legal review** (Indonesian UU PDP and UU ITE Pasal 30 notes in PRD.md) and a move to official APIs or licensed data.
- Google News RSS terms are personal, non-commercial: not usable in S2/S3 as is.
- The Konten adapter uses the owner's own account token. Do not offer it to other users; their access is theirs to grant. Check Konten's terms before scheduling it.
- Platform change risk: pages change every few weeks. Mitigation: canary, tests with mock pages, and a named maintainer (the project owner, decided 2026-12-16; see section 11).
- Account risk: a flagged collector profile can be restricted. Mitigation: dedicated profile, daily caps, stop on any block, never retry around a block.
- Reputational: a wrong "Claimable" on a live campaign. Mitigation: confidence labels, evidence shown, "at least N" wording, human-readable caveats.

## 10. Milestones

| M | Deliverable | Exit criterion |
|---|---|---|
| M1 | Run TikTok collector live on the owner's machine; tune extractor; fix owner rule (F8) | 20 labelled tags checked, results reviewed by the owner |
| M2 | Label set of at least 50 tags (use the 132 Konten tags + a few made-up/banned ones); measure accuracy | Accuracy and false-Claimable numbers recorded in `calibration.md` |
| M3 | API + worker + queue + bulk check + CSV export | F1–F6, F10 pass in tests |
| M4 | Watchlist, Telegram alerts, health page, audit log | F7, F11 pass; a forced breakage raises one alert |
| M5 | Small UI; deploy on the always-on box; first campaign team uses it | S1 adoption metric started |
| M6 | Decide on S2: legal review, official-API path, hosting split | Written go/no-go |

## 11. Open decisions

1. **Maintenance owner: decided 2026-12-16 — the project owner** fixes adapters and receives canary/Telegram alerts. Revisit if a second maintainer joins or before S2.
2. **Confirm staging** (section 0): is S1 internal-team the right first target, and is S2 even wanted?
3. **First user:** which social media manager tries it, and on which live campaign?
4. **Label authority:** who confirms the owner of a tag when campaign owners cannot be asked.
5. **Konten integration:** keep it as a personal import helper only, or approach Konten for an official data feed.
6. **Business model**, only if S3 is ever pursued: per-check, subscription or agency licence. Not needed for S1.

## 12. Implementation status (2026-12-23, drafted in the cloud, not yet run on the owner's machine)

Built and covered by tests (55 pass):
- **F8 owner rule:** a YouTube-concentrated channel is only called owner when its name shares a word with the tag or the `expected_owner`, or a social platform is also present. Live re-check: `milkow` and `Mobee` no longer come back Owned; `didimax` still does (channel name matches). (`scoring.py`, `tests/test_owner_linkage.py`)
- **F9 `expected_owner`:** accepted by `hescheckd check --expected-owner`, and per item by the API.
- **Retry/backoff** for YouTube and news (429/5xx/network only; a 403 is never retried). (`retry.py`)
- **F1–F3, F6, F10 service:** `hescheckd serve` runs a FastAPI app + background worker. `POST /v1/checks` (1–20 tags, async), `GET /v1/checks/{id}` (JSON or `?format=csv`), `POST /v1/suggestions`, `GET /v1/health`. Auth by `X-API-Key` (`HESCHECKD_API_KEY`); the app refuses to start without one. Cache (24 h) with `refresh`, results state evidence age, per-tag failures do not sink a batch, and a daily cap on live checks (`HESCHECKD_DAILY_CAP`, default 500) plus pacing (`HESCHECKD_PACE`, default 2 s).

- **F7 watchlist (2026-12-23):** `POST/GET /v1/watchlist`, `DELETE /v1/watchlist/{tag}`, `GET /v1/watchlist/events`. Interval 1-168 h (default 24), max 100 entries, optional `expected_owner`. The worker checks one due tag per pass (always live, so it counts against the daily cap). The first check is a silent baseline. **Alerts fire only on a confirmed change**: a new label must appear on two consecutive checks (the confirming re-check runs after 1 h), so one flaky source cannot spam. A failed or capped check changes nothing and retries in 1 h. Alerts go to the log and Telegram (`HESCHECKD_TELEGRAM_TOKEN/CHAT`, `HESCHECKD_ALERT_LOG`); each is also stored in `watch_events`. Live smoke test: watching `didimax` recorded the baseline "Owned, low traction" and scheduled the next check 24 h later. Telegram delivery from the service is untested live.

- **F11 audit log (2026-12-23):** every live collection attempt (API checks, watchlist, scheduler, collector, ingest) writes one row per source: tag, source, origin, **raw** status (before the health downgrade), duration, a note capped at 200 chars, and what triggered it. No credentials, URLs or page content are stored. Unconfigured adapters are not logged. 90-day retention (`hescheckd audit --purge`). Read it with `hescheckd audit [--tag T] [--source S] [--summary]` or `GET /v1/audit` (entries plus a 24 h success-rate summary per source).

Not built yet: web UI, TikTok live run (M1), 50-tag label set (M2), Postgres/queue split (S2). Install with `pip install -e '.[service]'`.
