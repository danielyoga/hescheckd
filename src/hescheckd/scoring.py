"""Verdict rules from docs/PRD.md section 5.

Thresholds are calibrated on only 5 labeled tags (docs/calibration.md) and are
therefore guesses; tests/test_scoring.py pins current behaviour, not truth.
"""
from __future__ import annotations
import re
from .models import Evidence, Verdict, WEIGHTED, SOCIAL

SATURATED_THIRD_PARTY = 15     # distinct non-owner accounts using the tag
EVENT_MIN_TAGGED = 10          # tagged items before "event ended" makes sense


def _norm(s: str) -> str:
    return re.sub(r"[\W_]", "", s.lower())


def linked(handle: str, tag: str, expected_owner: str | None = None) -> bool:
    """A concentrated channel only counts as the owner if its name shares a word with the
    tag or the expected owner. Without this, a small unrelated channel that happens to
    dominate 3-19 YouTube items was called "Owned" (2026-12-10 run: 4 of 6 wrong)."""
    targets = [_norm(tag)] + ([_norm(expected_owner)] if expected_owner else [])
    for w in re.findall(r"[a-z0-9]{3,}", handle.lower()):
        if any(w in t or (len(t) >= 3 and t in w) for t in targets if t):
            return True
    return False


def _owner(evs: list[Evidence], tag: str, expected_owner: str | None,
           social: bool) -> tuple[bool, list[str], list[str]]:
    why, doubts = [], []
    for e in evs:
        for a in e.top_accounts:
            if not a.looks_like_brand:
                continue
            if e.source == "youtube" and not social and not linked(a.handle, tag, expected_owner):
                doubts.append(f"youtube: {a.handle} dominates but is not linked to the tag"
                              + (" or expected owner" if expected_owner else "") + "; not called owner")
                continue
            why.append(f"{e.source}: brand-like top account {a.handle}")
        for s in e.owner_signals:
            why.append(f"{e.source}: {s}")
    return bool(why), why[:4], doubts[:2]


def score(tag: str, evidence: list[Evidence], expected_owner: str | None = None) -> Verdict:
    sources = {f"{e.source}:{e.origin}": e.status for e in evidence}
    weighted = [e for e in evidence if e.source in WEIGHTED]
    usable = [e for e in weighted if e.usable]
    social_ok = [e for e in usable if e.source in SOCIAL]
    collision = any(e.meaning_collision for e in usable)
    reasons: list[str] = []

    blind = [e.source for e in weighted if not e.usable]
    if blind:
        reasons.append("no evidence from: " + ", ".join(sorted(set(blind))))

    tagged_total = sum(e.tagged_items for e in usable if e.source != "news")
    owner, owner_why, doubts = _owner(usable, tag, expected_owner, bool(social_ok))
    reasons += owner_why + doubts
    third = sum((e.other_accounts or 0) for e in usable if e.source != "news")

    # recency: only conclude "nothing recent" if EVERY source with tagged items reports it
    with_items = [e for e in usable if e.tagged_items and e.source != "news"]
    if with_items and all(e.last_30d is not None for e in with_items):
        recent: int | None = sum(e.last_30d for e in with_items)
    else:
        recent = None

    # Unknown: without TikTok/Instagram/X we only call an owner (concentration on YouTube);
    # we never call a tag Claimable, Saturated or Rideable from YouTube/news alone.
    if not social_ok and not owner:
        if tagged_total:
            reasons.append(f"only YouTube-type evidence ({tagged_total} tagged items); "
                           "need TikTok/Instagram/X for a verdict")
        else:
            reasons.append("no TikTok/Instagram/X evidence and nothing found elsewhere; "
                           "zero results is not proof the tag is free")
        return Verdict(tag, "Unknown", reasons, sources, collision)

    if owner:
        if third >= SATURATED_THIRD_PARTY and (recent is None or recent > 0):
            label = "Owned and saturated"
        elif tagged_total >= EVENT_MIN_TAGGED and recent == 0:
            label = "Owned, event ended"
        else:
            label = "Owned, low traction"
        reasons.append(f"tagged items {tagged_total}, other accounts {third}, last 30d {recent}")
        return Verdict(tag, label, reasons, sources, collision, "medium" if len(social_ok) else "low")

    if tagged_total >= 30 or third >= SATURATED_THIRD_PARTY:
        reasons.append(f"many tagged items ({tagged_total}) from many accounts ({third}), no clear owner")
        return Verdict(tag, "Saturated", reasons, sources, collision, "medium")

    if tagged_total == 0 and social_ok and len(usable) >= 2:
        if collision:
            reasons.append("tag is a generic phrase/slogan; low use but high collision risk")
            return Verdict(tag, "Rideable", reasons, sources, collision, "low")
        reasons.append("no tagged items and no owner on at least 2 healthy sources incl. a social platform")
        covered = sorted({e.source for e in social_ok})
        reasons.append("claimable only on: " + ", ".join(covered) + "; check the other platforms before launch")
        if any(e.status == "not_found" for e in social_ok):
            reasons.append("platform says the tag does not exist; this can also mean a banned or restricted tag")
        return Verdict(tag, "Claimable", reasons, sources, collision,
                       "medium" if len(covered) >= 2 else "low")

    if tagged_total == 0:
        reasons.append("no tagged items, but fewer than 2 healthy sources: not enough to call it claimable")
        return Verdict(tag, "Unknown", reasons, sources, collision)
    reasons.append(f"some use ({tagged_total} tagged items), no clear owner")
    return Verdict(tag, "Rideable", reasons, sources, collision, "low")
