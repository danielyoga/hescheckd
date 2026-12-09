# Calibration set (ground truth labels)

Updated 2026-12-07. Evidence comes from the owner's pasted TikTok/YouTube pages and from a browser agent run (`docs/agent-prompt-collect-evidence.md`). Labels marked *provisional* are inferred from that evidence, not confirmed by the campaign owner.

Label values: Saturated / Owned / Fresh / Unknown. "Free sources" = Mastodon 7d uses and Bluesky sample from the 2026-12-07 trial probe.

| # | Tag | Label | TikTok | YouTube | Instagram | Free sources (tool) |
|---|---|---|---|---|---|---|
| 1 | abcdulugasih | Saturated + Owned (Kopi ABC) | Brand posts 60-74K likes; heavy UGC, paid partnerships, podcast clips; active within hours | "< 100 videos and channels"; Kopi ABC 13 of 14 visible items | not checked | 0 / 0 (blind) |
| 2 | jadiinmaumu | Owned, partner/event-driven (BNI "wondr" slogan), low direct use. *provisional* | 6 of 102 items carry the tag (6%). NCFS event account 4 of the 6; 2 others. Likes not shown | Bucket "147 videos • 24 channels" (see lesson 8). 3 of 16 items tagged in title; other 13 on the page via description (ALOKA Media x5, Academy of Pop x5, BNI x2). Views up to 5.1m, 1 item in last 30d | login required | 1 Bluesky post (Oct 2025) |
| 3 | LanjutTerus | Owned (Rexona Indonesia) + strong phrase collision, partner-driven. *provisional* | 7 of 59 items tagged (12%): RexonaID x2, verified creators, a partner. Two Rexona campaigns (Run, Men / Timnas). Many unrelated "lanjut terus" items | Bucket "147 videos • 76 channels" (same 147 as above, distrust). 3 of 4 rendered items tagged, all Rexona-related. Views up to 252K (tagged), 9.9m on an untagged Rexona item | login required | 3 old Bluesky posts |
| 4 | LUMAsukangin | Owned, low traction (LUMA herbal drink, Laserin) | 12 items shown, all from 2 brand accounts (laserin.indonesia, luma.herbal); likes 5 to 5.7K, mostly under 100; none show the tag in caption | no results | not checked | 0 / 0 |
| 5 | FootLockerDay26 | Owned, time-bound event tag (Foot Locker Indonesia x adidas, M Bloc Space Jakarta, 14-28 Oct 2026); event over, moderate third-party use. *provisional* | 33 event posts from 26 accounts (counted by owner from search; lower bound). Top account 4 of 33 (12%): Bentuk Management, talent/agency posts. Likes total ~127K, ~30K without one 97.4K outlier whose caption never mentions the event; median ~480. Latest post 28 Oct, 0 in last 30d. No @footlockerid post in results despite 157.7K followers. Vietnam variant #FootLockerVN | Hashtag page empty; search page has no tag use. Only brand item: Foot Locker Indonesia 'BRING HOME THE HEAT 2026' (13m views, 9 mo ago, channel 190 subs). Rest is sneaker reviews and coupon spam | login required | 0 / 0 |

## Row 6 (negative example)
| 6 | kopisorebandung9x (made-up) | Fresh on TikTok (unverified elsewhere) | TikTok shows a separate "Couldn't find this hashtag" page | not checked | not checked | n/a |
Observed in the owner's Chrome 2026-12-09. Caveats: not_found may also appear for banned/restricted tags (to test), and it says nothing about Instagram or X. Still needed: a real unused-but-plausible tag and a known-blocked tag.

## Row 5 details
Agent/owner view of the 33 posts: Vino (verified) 97.4K likes (tag present, event not mentioned, treat as outlier); Bentuk Management 4 posts about Asha Assuncao x adidas on 18 Oct = ~16.3K likes (over half of non-outlier likes); ashanation.official 3; R I R I 2; Amell 2; 21 accounts with 1 post each, mostly under 500 likes. Dates 14-28 Oct.

## Correction
An earlier note here (and in chat) said #jadiinmaumu was owned by Academy of Pop (26 of 33 mentions). That came from counting everything on the YouTube page. The agent run shows only 3 of 16 items carry the tag in the title, and the slogan belongs to BNI's "wondr" campaign. Academy of Pop items are on the hashtag page but are not tag users by title. Do not use channel counts from the page without a tag-presence filter.

## Lessons so far
1. Zero results from Mastodon/Bluesky are not evidence of a free tag (row 1).
2. Owner share must be computed per platform: row 1 is crowd-driven on TikTok but brand-only on YouTube.
3. Count only items that carry the tag. TikTok tag pages are mostly noise: tagged share was 6% (row 2) and 12% (row 3) of ~100 and ~60 items. YouTube lists items whose tag is only in the description.
4. Owned does not imply saturated: row 4 is brand-only with low traction; row 1 is brand-owned and crowd-driven.
5. Tag spelling variants must be merged before counting.
6. Meaning collision is a separate signal: row 3 is a generic phrase ("keep going") and row 2 is a slogan and song title.
7. Instagram needs login even in a real browser (rows 2, 3, 5): confirmed blocker.
8. The YouTube bucket label is unreliable: plain HTTP showed "< 100 videos and channels" only for row 1, the browser showed "147 videos" for two different tags, and only 4 to 16 items rendered. Treat it as a hint, never as a count.
9. Brand ownership can hide behind sponsors, agencies and event organisers (row 2: BNI slogan used by an event account; row 3: partners and agencies). Owner detection needs co-tags and brand-name matches, not just the top poster.
10. Zero on every free source is the same signal as "unreachable" (row 5): needs TikTok and Instagram evidence to separate fresh from owned.
11. Event tags are time-bound: row 5 had 33 posts in two weeks and nothing in the last 30 days. Recency and a year suffix (`26`) must be part of the verdict (Owned, event ended) instead of reading the low recent volume as Fresh.
12. The owner may never post the tag: @footlockerid (157.7K followers) did not appear, and ownership was inferred from event name, @mentions of the brand, and a brand YouTube item. Detect ownership from mentions, event/brand names and co-tags, not only from the top poster.
13. Reach is often talent or agency driven (row 5: one agency = 12% of posts, over half of non-outlier likes), so author spread can look healthy (26 accounts) while the engagement is concentrated.
14. A tag can be used on unrelated viral content (row 5 outlier, row 1 podcast clips). Flag items whose caption lacks any topic words before counting their engagement.
15. Search and tag pages are incomplete (a known tagged post was missing from results), so counts are lower bounds. Report them as "at least N".
16. YouTube search and hashtag pages differ: the search page for the tag returned only unrelated sneaker and coupon content ("Did you mean footlocker day26"). Use the hashtag page, not search.
17. TikTok tag page loads about 60 items without scrolling and is readable after ~4 s (owner measurement), so the collector needs no scroll loop. A screen-time dialog can overlay it; use a dedicated profile.
18. TikTok Creative Center is login-free but lists trending tags only, so it cannot test a specific tag.
19. `not_found` (TikTok "Couldn't find this hashtag") is the first clean Claimable signal; it needs a banned-tag test and a second platform before it earns high confidence.
