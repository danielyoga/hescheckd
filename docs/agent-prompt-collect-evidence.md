# Agent prompt: collect hashtag evidence in a browser

Use with an agent that controls a real browser (Claude in Chrome, or a local Claude session with a browser). Paste everything below the line as the task.

---

## Task

You are collecting read-only evidence about how some hashtags are used on TikTok, YouTube and Instagram, to build a labeled calibration set for a hashtag checker (repo: `danielyoga/hescheckd`, see `docs/PRD.md` and `docs/calibration.md`). Region: Indonesia, languages Indonesian and English.

Tags to check (without the #): `jadiinmaumu`, `LanjutTerus`, `FootLockerDay26`, plus any I add. Already done, skip: `abcdulugasih`, `LUMAsukangin`.

## Rules (hard)

- Read-only. Do not like, follow, comment, post, DM, or change any setting.
- Use the browser as a normal viewer, scrolling like a person. Do not run scripts that mass-load pages, do not use proxies/VPN switching, and do not try to get around captchas, login walls, rate limits, or "unusual traffic" pages. If you hit one, stop that platform, record `blocked: <what you saw>`, and continue with the next one.
- At most about 3 page loads per tag per platform. TikTok tag pages load about 60 items without scrolling and are readable after a ~4 s wait; do not scroll unless fewer items show. Wait a few seconds between page loads.
- Privacy: record only public post info (account handle of the poster, caption, like/view count, relative date, "Paid partnership" label). Do NOT record the signed-in user's own profile, follow list, messages, notifications, or any sidebar content. Do not collect personal details of private individuals beyond the public handle.
- Use a separate Chrome profile or dedicated account, not the owner's personal TikTok. If a screen-time or similar dialog covers the page, stop that platform and record `blocked`; do not read around it.
- If TikTok shows a page titled "Couldn't find this hashtag", set `status` to `not_found` (not `empty`).
- Do not guess. If a number is not visible, write `not shown`.

## Steps per tag

For each tag, on each platform below, open the tag page and observe:

1. TikTok: `https://www.tiktok.com/tag/<tag-lowercase>`
2. YouTube: `https://www.youtube.com/hashtag/<tag-lowercase>?hl=en&gl=ID`
3. Instagram: `https://www.instagram.com/explore/tags/<tag-lowercase>/` (only if already signed in; never log in on my behalf)

Then record:

- **Bucket text**: any count/size label shown for the tag (for example "< 100 videos and channels"). Quote it exactly, or `not shown`.
- **Items viewed**: how many items you scrolled through.
- **Tagged items**: of those, how many actually show the tag in the caption/title (case-insensitive; also note spelling variants such as `ABCDuluGaSih` vs `abcdulugasih`). Count only these for volume. List separately the items that appear in the results but do NOT show the tag.
- **Owner share**: the top 3 posting accounts by number of tagged items, with counts. Say whether any account looks like a brand/official account, and the evidence (name, verified badge, "Paid partnership").
- **Third-party use**: number of distinct accounts that are not the top owner and used the tag.
- **Engagement**: highest and median visible likes/views among tagged items.
- **Recency**: how many tagged items are from the last 7 days, last 30 days, older (use relative dates shown).
- **Co-occurring tags**: the 5 most frequent other hashtags seen in tagged captions.
- **Meaning collision**: does the tag also mean something unrelated (a generic phrase, a song, a person)? One line with examples.
- **Block status**: `ok`, `login required`, `captcha`, `rate limited`, or `empty`.

## Output

Return one JSON object per tag per platform, in this shape, then a short markdown table summarising all of them. No extra commentary before the data.

```json
{
  "tag": "jadiinmaumu",
  "platform": "tiktok",
  "status": "ok",
  "bucket_text": "not shown",
  "items_viewed": 45,
  "tagged_items": 30,
  "untagged_items_in_results": 15,
  "spelling_variants": ["jadiinmaumu", "JadiinMaumu"],
  "top_accounts": [{"handle": "@example", "tagged_items": 12, "looks_like_brand": true, "evidence": "verified badge, paid partnership"}],
  "other_accounts_using_tag": 18,
  "likes_max": 74100,
  "likes_median": 800,
  "recency": {"last_7d": 14, "last_30d": 25, "older": 5},
  "co_tags": ["kopiabc", "fyp"],
  "meaning_collision": "none | description",
  "notes": "anything unusual, such as unrelated items mixed in"
}
```

Finally, give your own provisional label per tag using these definitions, and say how confident you are and why:

- **Fresh**: little or no use, no brand owner.
- **Owned, low traction**: used almost only by one brand or a few official accounts, low engagement.
- **Owned and saturated**: a brand owns it and many third parties also use it, high or recent engagement.
- **Saturated (not owned)**: many unrelated accounts, no clear owner, generic phrase.
- **Unknown**: blocked or too little evidence.

If any step could not be done as written, say which and why instead of improvising.
