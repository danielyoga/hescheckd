# hescheckd — Hashtag Saturation Checker (PRD v0.1)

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
- Primary: the owner and an internal team (assumed **[A]**). Region Indonesia, languages Indonesian + English.
- If it is later offered to paying clients, the legal basis of any scraped source must be re-reviewed (§9) before launch. This is a gating decision, not a detail.
- Volume target: ≤ 50 checks/day (the light design is valid up to roughly this; 500/day needs re-design).

## 5. Verdict model
Signals per source (each optional; missing ≠ zero):

| Signal | Meaning |
|---|---|
| Volume | uses in last 7d (exact where the source gives it, else sample-based estimate) |
| Velocity | this week vs previous week |
| Author spread | distinct authors / posts in a ~40-post sample; low = owned by few accounts |
| Owner flag | one account or brand dominates top posts |
| Search collision (Trends, optional) | people already search the phrase |

Verdict rules (thresholds are **uncalibrated guesses** until §8 calibration):
- **Claimable**: low volume AND no owner AND no collision, from ≥ 2 healthy sources.
- **Rideable**: mid volume AND positive velocity.
- **Saturated**: high flat volume, or dominated by few authors.
- **Unknown**: fewer than 2 healthy sources, or any source whose result is ambiguous. Always show which sources were healthy.

Rule: a source returning zero results counts as evidence only if its canary passed in the last 6h.

## 6. Data sources (tested facts)

| Source | Access | Status |
|---|---|---|
| Mastodon `/api/v1/tags/{tag}` and tag timeline | plain HTTP, no login; 7-day daily uses/accounts | **[T] works**; best data, but few Indonesian users |
| Bluesky `api.bsky.app` searchPosts | plain HTTP, no login (`public.api.bsky.app` gave 403) | **[T] works**; sample only |
| YouTube `/hashtag/{tag}` page | plain HTTP, ~90 video IDs in embedded JSON, no total count | **[T] partial**; parser needed |
| Google Trends (pytrends) | 429 from datacenter IP | **[T] blocked here**; retest from home IP or use alpha API |
| Instagram | `instaloader` anon → 404; popular page has no counts | **[T] needs login**; official API: 30 tags/7d/account **[C]** |
| X | `twscrape` needs accounts; web search redirects to login | **[T] needs login**; official count API is paid **[C]** |
| TikTok | Creative Center "no permission"; web tag page captcha; yt-dlp fails | **[T] blocked**; only paid third-party providers **[C]** |

Consequence: v1 ships with Mastodon, Bluesky, YouTube working. IG/X/TikTok are adapter slots reporting `unavailable` until a licensed provider or throwaway-account session is chosen. This is the largest product risk: the platforms that matter most for Indonesia are the ones without free access.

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

## 12. Open decisions (need owner input)
1. Internal tool only, or sold to clients? (gates legal posture and source choice)
2. Paid/licensed provider for TikTok/IG/X, throwaway accounts, or ship without them?
3. Where it runs: home machine/server vs cloud VPS.
4. LLM: local small model vs hosted API vs deterministic variants only.
5. Who maintains endpoint configs and owns the alert channel.
