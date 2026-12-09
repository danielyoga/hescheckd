"""TikTok tag-page collector, run on the OWNER'S machine in a dedicated browser profile.

STATUS: logic tested against synthetic pages only. The DOM heuristics below are written
from the owner's pasted page text and are NOT verified against live TikTok; expect to
adjust EXTRACT_JS on first real run (it is isolated for that reason).

Rules: read-only; one page load per tag, ~4 s wait, no scrolling; stop on screen-time,
captcha, login wall or rate limit; polite pause between tags; hard cap per run.
"""
from __future__ import annotations
import collections, json, random, re, statistics, time
from datetime import date, datetime, timezone
from ..adapters.base import normalize_tag, tag_in_text
from ..models import Evidence, Account
from .pagestate import classify

# Runs inside the page. Finds video links, climbs to the item container, reads poster,
# caption, like text, date text and hashtag anchors. Heuristic by design.
EXTRACT_JS = r"""
() => {
  const out = [], seen = new Set();
  document.querySelectorAll('a[href*="/video/"]').forEach(a => {
    const m = a.getAttribute('href').match(/@([^\/?#]+)\/video\/(\d+)/);
    if (!m || seen.has(m[2])) return;
    seen.add(m[2]);
    let box = a, hops = 0;
    while (box.parentElement && hops < 7) {
      box = box.parentElement; hops++;
      if (box.querySelector('a[href^="https://www.tiktok.com/@"]:not([href*="/video/"]), a[href^="/@"]:not([href*="/video/"])') && box.innerText.length > 5) break;
    }
    const likesTxt = /^[\d.,]+\s*[KMB]?$/i.test(a.innerText.trim()) ? a.innerText.trim() : '';
    const tags = [...box.querySelectorAll('a[href*="/tag/"]')].map(t => t.innerText.trim());
    const lines = box.innerText.split('\n').map(s => s.trim()).filter(Boolean);
    // date text sits at the end of the item; match it even when inline elements join without a newline
    const dm = box.innerText.trim().match(/(\d+\s*[smhdw]\s*ago|\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2})$/);
    out.push({handle: m[1], id: m[2], likes: likesTxt, tags,
              text: box.innerText.slice(0, 600),
              lastLine: dm ? dm[1] : (lines.length ? lines[lines.length - 1] : '')});
  });
  return out;
}
"""

MENTION = re.compile(r"@([\w.]+)")
HASHTAG = re.compile(r"#(\w+)")


def parse_count(s: str):
    s = (s or "").strip().replace(",", "")
    m = re.match(r"^([\d.]+)\s*([KMB]?)$", s, re.I)
    if not m:
        return None
    return float(m.group(1)) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2).upper()]


def age_days(text: str, today: date | None = None):
    """'5h ago' / '1d ago' / '9-24' / '2025-7-11' -> days old, or None."""
    today = today or date.today()
    t = (text or "").strip()
    m = re.fullmatch(r"(\d+)\s*([smhdw])\s*ago", t)
    if m:
        n, u = int(m.group(1)), m.group(2)
        return {"s": 0, "m": 0, "h": 0, "d": n, "w": n * 7}[u]
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return (today - date(int(m[1]), int(m[2]), int(m[3]))).days
    m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", t)
    if m:
        d = date(today.year, int(m[1]), int(m[2]))
        if d > today:
            d = date(today.year - 1, int(m[1]), int(m[2]))
        return (today - d).days
    return None


def build_evidence(tag: str, items: list[dict], status: str, note: str = "", today: date | None = None) -> Evidence:
    ev = Evidence(tag=tag, source="tiktok", status=status, origin="collector", notes=note,
                  collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if status not in ("ok", "empty"):
        return ev
    ev.items_viewed = len(items)
    tagged = [i for i in items
              if tag_in_text(tag, i.get("text", "")) or any(tag_in_text(tag, t) for t in i.get("tags", []))]
    ev.tagged_items = len(tagged)
    by = collections.Counter(i["handle"] for i in tagged)
    total = sum(by.values())
    # owner signals: handles other tagged captions @mention (e.g. "@kopiabc.id"), not the poster
    mentions = collections.Counter()
    for i in tagged:
        for h in set(MENTION.findall(i.get("text", ""))):
            if h.lower() != i["handle"].lower():
                mentions[h.lower()] += 1
    popular = {h for h, n in mentions.items() if n >= 2}
    ev.owner_signals = [f"@{h} mentioned in {mentions[h]} tagged captions" for h in sorted(popular)]
    ev.top_accounts = [
        Account(handle=h, tagged_items=n,
                looks_like_brand=(total >= 3 and n / total >= 0.5) or any(h.lower().startswith(p) or p.startswith(h.lower()) for p in popular),
                evidence=f"{n} of {total} tagged items")
        for h, n in by.most_common(3)]
    ev.other_accounts = max(0, len(by) - 1) if by else 0
    ages = [age_days(i.get("lastLine", ""), today) for i in tagged]
    if tagged and all(a is not None for a in ages):
        ev.last_7d = sum(1 for a in ages if a <= 7)
        ev.last_30d = sum(1 for a in ages if a <= 30)
    likes = sorted(x for x in (parse_count(i.get("likes", "")) for i in tagged) if x is not None)
    if likes:
        ev.likes_max, ev.likes_median = likes[-1], statistics.median(likes)
    cot = collections.Counter(h.lower() for i in tagged for h in HASHTAG.findall(i.get("text", ""))
                              if h.lower() != normalize_tag(tag))
    ev.co_tags = [h for h, _ in cot.most_common(5)]
    ev.notes = (note + f" | {len(tagged)} of {len(items)} items carry the tag").strip(" |")
    return ev


def collect(tags: list[str], profile_dir: str, chromium: str | None = None, headless: bool = False,
            wait_ms: int = 4000, max_tags: int = 15, pause: tuple[float, float] = (4, 8)) -> list[Evidence]:
    """Open each tag page in a persistent, dedicated profile and build Evidence."""
    from playwright.sync_api import sync_playwright   # imported lazily: optional dependency
    out: list[Evidence] = []
    with sync_playwright() as p:
        kw = {"executable_path": chromium} if chromium else {}
        ctx = p.chromium.launch_persistent_context(profile_dir, headless=headless,
                                                   args=["--no-sandbox"] if chromium else [], **kw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for n, tag in enumerate(tags[:max_tags]):
            if n:
                time.sleep(random.uniform(*pause))
            try:
                page.goto(f"https://www.tiktok.com/tag/{normalize_tag(tag)}", wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(wait_ms)
                items = page.evaluate(EXTRACT_JS)
                st, note = classify(page.title(), page.inner_text("body")[:6000], len(items))
                out.append(build_evidence(tag, items, st, note))
                if st in ("blocked", "captcha", "rate_limited", "login_required"):
                    break     # stop the whole run: do not hit more pages while blocked
            except Exception as e:
                out.append(Evidence(tag=tag, source="tiktok", status="error", origin="collector",
                                    notes=f"{type(e).__name__}: {str(e)[:120]}"))
                break
        ctx.close()
    return out
