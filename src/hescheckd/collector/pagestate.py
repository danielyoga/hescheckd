"""Classify what a rendered tag page is showing, before reading any items.

Blocking states win over readable content: a screen-time or captcha dialog means we
stop, even if the page text behind it could still be read (the owner's own limit is
not something a collector reads around)."""
from __future__ import annotations
import re

NOT_FOUND = re.compile(r"couldn[’']?t find this hashtag", re.I)
SCREEN_TIME = re.compile(r"ready to close tiktok|daily screen time|screen time limit|screentime", re.I)
CAPTCHA = re.compile(r"verify to continue|drag the slider|select 2 objects|captcha|puzzle piece", re.I)
RATE = re.compile(r"too many requests|try again later|something went wrong", re.I)
LOGIN = re.compile(r"log in to tiktok|continue with (google|facebook|apple)|log in to follow", re.I)


def classify(title: str, body_text: str, n_items: int) -> tuple[str, str]:
    """Returns (status, note). status uses hescheckd.models.STATUSES."""
    t = f"{title}\n{body_text}"
    if SCREEN_TIME.search(t):
        return "blocked", "screen-time dialog from the account's own limit; not read around, use a dedicated profile"
    if CAPTCHA.search(t):
        return "captcha", "captcha shown; stopped"
    if NOT_FOUND.search(t):
        return "not_found", "TikTok says the hashtag does not exist (may also mean banned/restricted)"
    if RATE.search(t) and n_items == 0:
        return "rate_limited", "rate limit / error page"
    if n_items == 0 and LOGIN.search(t):
        return "login_required", "login wall"
    if n_items == 0:
        return "empty", "page rendered with no items"
    return "ok", ""
