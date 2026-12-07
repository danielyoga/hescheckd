# Calibration set (ground truth labels)

Labels come from the owner viewing the platform pages directly. Source columns are observations, not tool output, unless marked. Updated 2026-12-07.

Label values: Saturated / Owned / Fresh / Unknown. "Free sources" = Mastodon 7d uses, Bluesky sample, from the 2026-12-07 trial probe.

| # | Tag | Label | TikTok (owner view) | YouTube | Free sources (tool) | Notes |
|---|---|---|---|---|---|---|
| 1 | abcdulugasih | Saturated + Owned (Kopi ABC) | Brand posts 60-74K likes; heavy UGC, paid partnerships, podcast clips; active within hours | "< 100 videos and channels"; Kopi ABC is 13 of 14 visible items | 0 / 0 (blind) | Spelling variants ABCDuluGaSih / ABCDuluGasih in use. Co-tags: kopiabc, abceskopigulaaren, abckeluargaartistk1. TikTok tag page also shows unrelated items (ABC battery ad, ABCs of Dune), so count only captions carrying the tag |
| 2 | jadiinmaumu | Owned (Academy of Pop); owner confirmed it as a known campaign | pending | 33 videos, Academy of Pop 26; also a song 'Jadiin Maumu' by Sang Jawara | 1 Bluesky post (Oct 2025) | TikTok view and outcome pending |
| 3 | LanjutTerus | Owned (Rexona Indonesia), also a generic phrase | pending | 8 videos; Rexona Indonesia 3, titles 'Rexona Run 2025: #LanjutTerus' and a case study | 3 old Bluesky posts | Brand campaign tag with phrase collision; TikTok view pending |
| 4 | LUMAsukangin | Owned, low traction (LUMA herbal drink by Laserin) | 12 items shown, all from 2 brand accounts (laserin.indonesia, luma.herbal); likes 5 to 5.7K, mostly under 100; none show the tag in caption | no results | 0 / 0 | No third-party use. Zero results on free sources and YouTube can't tell this from a free tag; only the TikTok view shows the owner |
| 5 | FootLockerDay26 | pending | pending | no results | 0 / 0 | Brand campaign style tag |

## Lessons so far
1. Zero results from Mastodon/Bluesky are not evidence of a free tag (rows 1 above).
2. Owner share must be computed per platform: row 1 is crowd-driven on TikTok but brand-only on YouTube.
3. Count only items that actually carry the tag; TikTok and YouTube pages include unrelated or recommended items.
4. YouTube hashtag page exposes a coarse bucket text ("< 100 videos and channels") over plain HTTP with `hl=en&gl=ID`.
5. Tag spelling variants must be merged before counting.
6. Owned does not imply saturated: #LUMAsukangin is brand-only with low traction (small, owned) while #abcdulugasih is brand-owned and crowd-driven (saturated). Verdict needs both owner share and volume/third-party use.
7. TikTok tag pages can list items whose captions do not show the tag (text match); require tag presence before counting.
