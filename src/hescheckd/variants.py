"""Rule-based alternative tags (v1 has no LLM, see docs/PRD.md section 12).

Rules only generate CANDIDATES. They are worthless until the checker verifies them,
so `suggest --verify` scores the top few and `--export` writes the rest for the
browser collector. Casing variants are NOT alternatives: platforms treat
#ABCDuluGaSih and #abcdulugasih as the same tag, so they are merged, never suggested.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from .adapters.base import normalize_tag

CITIES = ["jakarta", "bandung", "surabaya", "yogya", "medan", "bali", "semarang", "makassar"]

# Small, hand-made ID<->EN pairs. Word-by-word and crude on purpose: it only ever
# produces candidates, and the checker decides. Extend from real campaign work.
ID_EN = {
    "terus": "keepgoing", "lanjut": "continue", "bareng": "together", "dulu": "first",
    "jadiin": "make", "mau": "want", "sukangin": "windlover", "kopi": "coffee",
    "sore": "afternoon", "pagi": "morning", "malam": "night", "semangat": "spirit",
    "ayo": "letsgo", "yuk": "letsgo", "seru": "fun", "hari": "day", "bersama": "together",
    "sehat": "healthy", "jajan": "snack", "mantap": "awesome", "gaskeun": "letsgo",
}
EN_ID = {v: k for k, v in ID_EN.items() if v not in ("letsgo",)}


@dataclass(frozen=True)
class Candidate:
    tag: str
    rule: str
    note: str = ""


def split_words(tag: str) -> list[str]:
    t = tag.lstrip("#")
    parts = re.split(r"[_\s]+", t)
    out: list[str] = []
    for p in parts:
        out += re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", p) or [p]
    return [w for w in out if w]


def _year_swap(tag: str) -> list[Candidate]:
    m = re.search(r"(20)?(\d{2})$", tag)
    if not m:
        return []
    yy = int(m.group(2))
    if not 20 <= yy <= 40:
        return []
    base = tag[: m.start()]
    full = m.group(1) is not None
    nxt = f"20{yy + 1}" if full else f"{yy + 1}"
    return [Candidate(base + nxt, "year-rollover", "event/year tags expire; next year's tag is usually free but may belong to the same brand")]


def generate(tag: str, brand: str | None = None, years: tuple[str, ...] = ("2026", "26"),
             cities: list[str] | None = None, limit: int = 12) -> list[Candidate]:
    original = normalize_tag(tag)
    words = split_words(tag)
    low = [w.lower() for w in words]
    cands: list[Candidate] = []

    # 1. brand-prefixed (distinct from whoever owns the bare phrase)
    if brand:
        b = re.sub(r"\W", "", brand)
        cands.append(Candidate(b + "".join(words), "brand-prefix", "ties the phrase to your brand"))
        cands.append(Candidate("".join(words) + b, "brand-suffix"))
    # 2. spelling forms that are DIFFERENT tags on TikTok/Instagram (underscore vs joined)
    if len(words) > 1:
        cands.append(Candidate("_".join(w.lower() for w in words), "underscore-form", "same meaning; shares the original's owner and collision risk"))
    # 3. ID <-> EN pairs
    tr = [ID_EN.get(w) or EN_ID.get(w) for w in low]
    if any(tr):
        mixed = [t or w for t, w in zip(tr, low)]
        cands.append(Candidate("".join(mixed), "id-en-pair", "crude word-by-word translation, review by a human"))
    # 4. year / city modifiers on the base phrase
    base = "".join(words)
    for y in years:
        cands.append(Candidate(base + y, "year-suffix"))
    for c in (cities or CITIES[:4]):
        cands.append(Candidate(base + c.capitalize(), "city-suffix"))
    cands.append(Candidate(base + "id", "country-suffix"))
    cands += _year_swap(tag.lstrip("#"))
    # 5. drop a generic leading/trailing word to find the distinctive core
    if len(words) >= 3:
        cands.append(Candidate("".join(words[1:]), "drop-first-word", "shorter core; likely MORE crowded"))

    seen = {original}
    out: list[Candidate] = []
    for c in cands:
        k = normalize_tag(c.tag)
        if not k or k in seen or len(k) > 40:
            continue
        seen.add(k)
        out.append(c)
    # brand-ties and year rollovers first: they are the most likely to be unclaimed
    order = {"brand-prefix": 0, "brand-suffix": 1, "year-rollover": 2, "city-suffix": 3, "year-suffix": 4,
             "id-en-pair": 5, "country-suffix": 6, "underscore-form": 7, "drop-first-word": 8}
    out.sort(key=lambda c: order.get(c.rule, 9))
    return out[:limit]
