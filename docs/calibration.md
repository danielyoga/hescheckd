# Calibration set (ground truth labels)

Labels come from the owner viewing the platform pages directly. Source columns are observations, not tool output, unless marked. Updated 2026-12-07.

Label values: Saturated / Owned / Fresh / Unknown. "Free sources" = Mastodon 7d uses, Bluesky sample, from the 2026-12-07 trial probe.

| # | Tag | Label | TikTok (owner view) | YouTube | Free sources (tool) | Notes |
|---|---|---|---|---|---|---|
| 1 | abcdulugasih | Saturated + Owned (Kopi ABC) | Brand posts 60-74K likes; heavy UGC, paid partnerships, podcast clips; active within hours | "< 100 videos and channels"; Kopi ABC is 13 of 14 visible items | 0 / 0 (blind) | Spelling variants ABCDuluGaSih / ABCDuluGasih in use. Co-tags: kopiabc, abceskopigulaaren, abckeluargaartistk1. TikTok tag page also shows unrelated items (ABC battery ad, ABCs of Dune), so count only captions carrying the tag |
| 2 | jadiinmaumu | Known campaign tag (owner confirmed it as known); details pending | pending | parse suggests one account dominates (Academy of Pop 26 of 33 mentions, unverified) | 1 Bluesky post (Oct 2025) | Need owner/brand and outcome |
| 3 | LanjutTerus | pending | pending | parse suggests Rexona Indonesia 3 of 7, unverified | 3 old Bluesky posts | Generic phrase; likely collision |
| 4 | LUMAsukangin | pending | pending | no results | 0 / 0 | |
| 5 | FootLockerDay26 | pending | pending | no results | 0 / 0 | Brand campaign style tag |

## Lessons so far
1. Zero results from Mastodon/Bluesky are not evidence of a free tag (rows 1 above).
2. Owner share must be computed per platform: row 1 is crowd-driven on TikTok but brand-only on YouTube.
3. Count only items that actually carry the tag; TikTok and YouTube pages include unrelated or recommended items.
4. YouTube hashtag page exposes a coarse bucket text ("< 100 videos and channels") over plain HTTP with `hl=en&gl=ID`.
5. Tag spelling variants must be merged before counting.
