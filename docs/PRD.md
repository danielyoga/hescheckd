# hescheckd — Hashtag Saturation Checker (PRD v0.2)

Status: draft, ground truth for scope decisions. Last updated 2026-12-07.
Evidence labels: **[T]** = tested from a cloud container on 2026-12-07, **[C]** = claim from docs/blogs, untested, **[A]** = assumption to validate.

## 1. Problem
Before building a campaign around a hashtag, marketers (here: Indonesian UMKM / agency campaigns) need to know whether the tag is already saturated or owned by someone, or still unique enough to claim. Manual checking across platforms is slow and subjective.

## 2. Goals
1. Given a tag, return a verdict: **Claimable / Rideable trend / Saturated / Unknown**, with the evidence behind it.
2. If Saturated (or owned), suggest similar tags that are *verified by the same checker*.
3. Very light: one small process, SQLite, no browser by default, answers from cache in <100 ms, fresh checks in a few seconds.
4. Honest: never present "no data" as "safe to claim".

## 3. Non-goals (v1)
- Crawling post history, profile/person analytics, posting or scheduling.
- Evading blocks: no IP rotation, no captcha solving, no request signing reproduction.
- Guaranteed coverage of Instagram, X, TikTok (see §6).
- Frontend beyond a CLI and one HTML page.

## 4. Users and scope
- Primary: the owner and an internal team (decided: internal only for v1). Region Indonesia, languages Indonesian + English.
- If it is later offered to paying clients, the legal basis of any scraped source must be re-reviewed (§9) before launch. This is a gating decision, not a detail.
- Volume target: ≤ 50 checks/day (the light design is valid up to roughly this; 500/day needs re-design).

## 5. Verdict model (v0.2, from the 5-tag calibration set)
Evidence is collected per platform, then aggregated. Every count is reported as a lower bound ("at least N") because tag and search pages are incomplete.

Per-source signals:

| Signal | Definition |
|---|---|
| Tag presence filter | Count only items whose caption/title carries the tag (case-insensitive, variants merged). TikTok tag pages were 6% to 12% tagged items; YouTube lists items with the tag only in the description. |
| Volume | tagged items in view, distinct accounts, and (where exposed) a bucket label, which is a hint only |
| Recency | tagged items in last 7d / 30d / older; an event tag with a year suffix and nothing in 30d is "ended", not fresh |
| Owner | brand detected from: top poster, verified/brand-like handle, "Paid partnership", @mentions of a brand in captions, brand/event names and co-tags. The owner may never post the tag themselves |
| Concentration | top account share of posts and of likes; agencies and talent can carry most engagement even with many accounts |
| Meaning collision | the tag is a generic phrase, slogan or song title; unrelated items in results |
| Outliers | high-engagement items whose captions lack topic words are flagged and excluded from engagement totals |

Verdicts (thresholds uncalibrated until the labeled set is large enough):
- **Claimable**: at least 2 healthy sources including TikTok or Instagram, few or no tagged items, no owner, no collision. TikTok's own "Couldn't find this hashtag" page (`not_found`, observed for the made-up tag #kopisorebandung9x) is the first machine-readable positive signal. Caveats: it can also mean a banned or restricted tag (test known-blocked tags before trusting it), and it covers TikTok only. Confidence is `low` when TikTok is the only social platform checked.
- **Owned, low traction**: one brand or few official accounts, low engagement (example: LUMAsukangin).
- **Owned, event ended**: brand/event tag with a time-bound burst and no recent use (example: FootLockerDay26).
- **Owned and active / Saturated**: brand-owned and many third parties, or recent high engagement (example: abcdulugasih).
- **Owned via partners**: brand slogan spread through partners and events, low direct use (examples: jadiinmaumu, LanjutTerus).
- **Rideable**: mid volume with rising recency and no single owner.
- **Unknown**: fewer than 2 healthy sources or no TikTok/Instagram evidence. Zero results on free sources is never evidence of Claimable (it was zero for all five owned tags).

## 6. Data sources and collection architecture
Tested facts (see `docs/calibration.md`):

| Source | Server-side plain HTTP | In the user's own browser |
|---|---|---|
| Mastodon tag API | works, 7-day counts | n/a |
| Bluesky searchPosts (`api.bsky.app`) | works, sample only | n/a |
| YouTube hashtag page (`hl=en&gl=ID`) | works; needs tag-presence filter; bucket label unreliable | works |
| TikTok tag page | captcha shell, no data | works when signed in; ~100 items per scroll; search results mix unrelated items |
| Instagram | login required, 429 | login required unless signed in |
| Google Trends | 429 from datacenter IP | untested |

Target experience: user enters a tag and gets one aggregated verdict with evidence in seconds. This needs a **hybrid** design:

1. **Server (light):** SQLite cache, scoring, YouTube, Mastodon and Bluesky adapters, health canary. Answers instantly from cache.
2. **Collector in the user's own browser** (extension or local helper): opens the TikTok and Instagram tag pages in the user's already signed-in session, at human pace (a few page loads, short scroll), extracts the visible items, and sends only structured fields to the server. No credentials leave the browser. This is how the calibration data was collected.
3. **Licensed provider (optional)** for TikTok/Instagram/X if the tool is offered to clients.

Latency (measured by the owner in Chrome, 2026-12-09): a TikTok tag page loads about 60 items with no scrolling and is readable after a ~4 s wait, so a TikTok check is about 5 s, not 20-40 s. Cached under 100 ms; server-only sources under 5 s. Instagram and X are still login-walled; TikTok Creative Center is login-free but only lists trending tags for Indonesia, so it cannot answer "is this specific tag free?".
Collector design rules from the browser trial: run it in a separate Chrome profile or dedicated account, never the owner's personal TikTok (a screen-time dialog appeared; its page text was still readable behind it but a collector must not read around a user's own limit). Detect TikTok's "Couldn't find this hashtag" page and report status `not_found`.
Rules: read-only, no captcha or login-wall bypass, no IP rotation; stop and mark the source degraded on a block; respect the user's own account limits (a TikTok screen-time dialog stopped one run and must not be bypassed).

### 6a. Source weighting for Indonesia
Mastodon and Bluesky have very low Indonesian usage: all five calibration tags returned 0 (Mastodon) or a few old posts (Bluesky) while TikTok showed active campaigns. Decision:
- Mastodon and Bluesky are **health/canary sources only**, with zero weight in verdicts. They may add an optional "global usage" note.
- Google News RSS works over plain HTTP (200, tested 2026-12-07) but its feed terms say personal, non-commercial use: fine internally, a licensing question before selling the product.
- Verdict weight comes from sources with Indonesian audience: YouTube (server-side), TikTok, Instagram, X (collector, session-token adapter or provider), plus Google News RSS for phrase/brand collision (untested).
- Consequence: v1 cannot be free and fully server-side for Indonesian campaigns; the TikTok/Instagram collection route (section 6, open decision 0) is the main product decision.

## 7. LLM-assisted alternative suggestions
Purpose: when verdict is Saturated, propose variants and similar tags.

Design principles:
- **LLM proposes, checker disposes.** The model only generates candidates; each candidate is run through the same cached checker and only returned if it scores Claimable/Rideable. This stops hallucinated or already-saturated suggestions.
- **Deterministic first**: generate cheap variants without any model (casing/underscore forms, ID↔EN pairs, prefix/suffix with city or brand, year). Use the LLM for semantic/Bahasa-slang alternatives only.
- Model options: (a) small local model (1–3B class, GGUF via llama.cpp, CPU, ~2–4 GB RAM) for zero marginal cost and privacy; (b) a small hosted model by API for quality with per-call cost. Choose after a 30-tag Bahasa quality test **[A]**. Local is "light" in cost but not in RAM; this contradicts "very light" if the host is tiny, so make it optional and off by default.
- Input to the model is only the tag, the campaign topic and the verdict evidence. No user or client data.
- Budget: ≤ 10 candidates per request, ≤ 1 LLM call, candidates checked in parallel with per-source request budget.

## 8. Validation (ground truth plan)
- Build a labeled set of ~40 Indonesian tags (e.g. known saturated: very common generic tags; known owned: current brand campaign tags; known unique: made-up strings). Labels by a human marketer.
- Success: verdict matches label ≥ 80% on tags where ≥ 2 sources were healthy; **zero** "Claimable" verdicts when sources were blind.
- Calibrate thresholds from this set; record results in the repo.

## 9. Risks and constraints
- ToS: IG/X/TikTok forbid automated collection **[C]**; low risk internal, high if sold. Use throwaway accounts only, never client accounts.
- Law: ID UU PDP (store aggregates and hashed author IDs only, no raw profiles), UU ITE Art. 30 (no circumventing access controls). Not legal advice; confirm with counsel before client use.
- Policy decision already made: on 401/403/429 the adapter backs off, honors `Retry-After`, marks itself degraded and serves cache with an "as of" time. No IP rotation.
- Maintenance: unofficial endpoints break every few weeks **[C]**; endpoint config lives in YAML, a canary runs every 6h and alerts on state change.
- Datacenter IPs are flagged faster **[T]**; hosting location may matter.

## 10. Architecture (light)
One Python process (httpx, SQLite). Adapter per source, config-driven (URL template, extract paths, canary tags). Parallel fan-out with timeouts. SQLite: 24h result cache, per-source daily request budget, health history. Cron-run canary. CLI first, one HTML page second. Optional module: candidate generator + LLM.

## 11. Milestones
1. M0 Spike on owner's own machine: replay IG/X/TikTok/Trends requests from a home IP (answers T1 facts).
2. M1 Core: Mastodon + Bluesky + YouTube adapters, scoring, cache, CLI.
3. M2 Canary + health states + alerts.
4. M3 Labeled set + threshold calibration.
5. M4 Candidate generator (deterministic), then optional LLM.
6. M5 Platform adapters for IG/X/TikTok per decision on provider.

## 12. Decisions
Decided 2026-12-09 (owner):
1. **Audience: internal only for v1.** Gray-area sources (own-browser collector, Google News personal-use RSS) are acceptable at human pace. Before any client/commercial use: legal review, replace gray-area sources with official or licensed ones, re-check Google News feed terms.
2. **Hosting: owner's own machine or home server** (residential IP, own browser for the collector, secrets stay local). No multi-user access or always-on guarantee in v1.
3. **LLM: none in v1.** Alternative-tag suggestions use deterministic variants (casing, underscore/spacing, ID/EN pairs, city or year suffixes), each verified by the same checker. Revisit an LLM only after the checker is trusted (needs a Bahasa quality test first).

Parked on purpose (technical, resolved later): the TikTok / Instagram / X collection route (section 6).

Still open:
4. **Maintenance owner**: who fixes adapters when pages change (expected every few weeks) and who receives alerts. Not answered; without an owner the canary still runs but breakages go unnoticed.
5. Who validates the labels (campaign owners) and who is the first social media manager to try it.

## 13. Implementation status (2026-12-08)
Server core, scoring, YouTube/news/canary adapters, collector ingest and Graph API adapter are in `src/hescheckd` (see README for tested vs untested). Also built (2026-12-09): rule-based alternative tags (`suggest`), source health state machine with canaries, alert log and optional Telegram alert, and `run-scheduled` for cron. TikTok browser collector built (`hescheckd collect`, dedicated Playwright profile) but unverified on live TikTok. Session-token adapters and a paid provider are not built.
