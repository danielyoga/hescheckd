import os
from datetime import date
import pytest
from hescheckd.collector.pagestate import classify
from hescheckd.collector import tiktok as tk
from hescheckd.scoring import score
from hescheckd.models import Evidence

TODAY = date(2026, 12, 9)


def test_classify_states_and_priority():
    assert classify("TikTok", "Couldn’t find this hashtag", 0)[0] == "not_found"
    assert classify("TikTok", "Couldn't find this hashtag", 0)[0] == "not_found"
    # a screen-time dialog wins even when items are readable behind it
    assert classify("TikTok", "Ready to close TikTok? daily screen time", 60)[0] == "blocked"
    assert classify("TikTok", "Verify to continue drag the slider", 0)[0] == "captcha"
    assert classify("TikTok", "Log in to TikTok", 0)[0] == "login_required"
    assert classify("TikTok", "videos everywhere", 12)[0] == "ok"
    assert classify("TikTok", "", 0)[0] == "empty"


def test_parse_count_and_age():
    assert tk.parse_count("73.7K") == 73700 and tk.parse_count("1226") == 1226
    assert tk.parse_count("2.1M") == 2_100_000 and tk.parse_count("Top liked") is None
    assert tk.age_days("5h ago", TODAY) == 0 and tk.age_days("1d ago", TODAY) == 1
    assert tk.age_days("11-9", TODAY) == 30 and tk.age_days("12-30", TODAY) > 300   # last year
    assert tk.age_days("2025-7-11", TODAY) == (TODAY - date(2025, 7, 11)).days
    assert tk.age_days("Paid partnership", TODAY) is None


def item(handle, text, likes="100", last="1d ago", tags=()):
    return {"handle": handle, "text": text, "likes": likes, "lastLine": last, "tags": list(tags)}


def test_build_evidence_filters_untagged_noise_and_finds_owner_from_mentions():
    items = [item("kopiabc.id", "mood #ABCDuluGaSih 😎", "66.2K", "11-9"),
             item("nikyrputra", "ayo pake sound ini #ABCDuluGaSih nanti kopi @kopiabc.id", "40.5K", "9-24"),
             item("podcastclip", "lanjut #abcdulugasih @kopiabc.id #kopiabc", "178", "1d ago"),
             item("noise1", "Iklan batrai ABC tahun 1995", "6210", "6-9"),
             item("noise2", "The ABCs of Dune", "238.7K", "3d ago")]
    ev = tk.build_evidence("abcdulugasih", items, "ok", today=TODAY)
    assert ev.items_viewed == 5 and ev.tagged_items == 3          # noise excluded
    assert ev.other_accounts == 2
    assert any("@kopiabc.id mentioned in 2" in s for s in ev.owner_signals)
    top = {a.handle: a for a in ev.top_accounts}
    assert top["kopiabc.id"].looks_like_brand                      # poster is the mentioned owner
    assert ev.likes_max == 66200 and "kopiabc" in ev.co_tags
    assert ev.last_30d is not None


def test_build_evidence_not_found_and_blocked_carry_no_items():
    ev = tk.build_evidence("kopisorebandung9x", [], "not_found", "no such tag")
    assert ev.status == "not_found" and ev.usable and ev.tagged_items == 0
    ev = tk.build_evidence("x", [item("a", "#x")], "blocked", "screen time")
    assert ev.status == "blocked" and not ev.usable and ev.items_viewed == 0


def test_collector_evidence_feeds_the_scorer_end_to_end():
    nf = tk.build_evidence("kopisorebandung9x", [], "not_found")
    yt = Evidence(tag="kopisorebandung9x", source="youtube", status="empty")
    mast = Evidence(tag="kopisorebandung9x", source="mastodon", status="empty")
    assert score("kopisorebandung9x", [nf, yt, mast]).label == "Claimable"


CHROMIUM = "/opt/pw-browsers/chromium"
MOCK = """<html><title>TikTok</title><body>
<div class=i><a href="https://www.tiktok.com/@kopiabc.id/video/111">66.2K</a>
 <p>Kalau mood ga asik <a href="https://www.tiktok.com/tag/abcdulugasih">#ABCDuluGaSih</a> 😎</p>
 <a href="https://www.tiktok.com/@kopiabc.id">Kopi ABC</a><span>11-9</span></div>
<div class=i><a href="https://www.tiktok.com/@fan/video/222">178</a>
 <p>lanjut <a href="https://www.tiktok.com/tag/abcdulugasih">#abcdulugasih</a> @kopiabc.id</p>
 <a href="https://www.tiktok.com/@fan">fan</a><span>5h ago</span></div>
<div class=i><a href="https://www.tiktok.com/@other/video/333">6210</a><p>Iklan batrai ABC</p>
 <a href="https://www.tiktok.com/@other">o</a><span>6-9</span></div>
</body></html>"""


@pytest.mark.skipif(not os.path.exists(CHROMIUM), reason="needs preinstalled chromium")
def test_extract_js_runs_in_a_real_browser_against_a_mock_page():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
        pg = b.new_page(); pg.set_content(MOCK)
        items = pg.evaluate(tk.EXTRACT_JS); b.close()
    assert [i["handle"] for i in items] == ["kopiabc.id", "fan", "other"]
    assert items[0]["likes"] == "66.2K" and "abcdulugasih" in " ".join(items[0]["tags"]).lower()
    assert items[0]["lastLine"] == "11-9"
    ev = tk.build_evidence("abcdulugasih", items, "ok", today=TODAY)
    assert ev.tagged_items == 2 and ev.items_viewed == 3
