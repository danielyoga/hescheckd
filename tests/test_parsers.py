import json
from hescheckd.adapters.base import tag_in_text, normalize_tag
from hescheckd.adapters import youtube, ingest
from hescheckd.adapters.news_rss import split_camel, parse as news_parse


def test_tag_presence_and_variants():
    assert tag_in_text("abcdulugasih", "mood #ABCDuluGaSih 😎")
    assert tag_in_text("#ABCDuluGasih", "x #abcdulugasih y")
    assert not tag_in_text("abc", "#abcdulugasih")      # substring must not match
    assert normalize_tag("#Foot_Locker Day26") == "footlockerday26"


def _page(videos):
    data = {"contents": [{"videoRenderer": v} for v in videos]}
    return "<html>var ytInitialData = " + json.dumps(data) + ";</script></html>"


def v(title, owner, age="2 days ago"):
    return {"title": {"runs": [{"text": title}]}, "ownerText": {"runs": [{"text": owner}]},
            "publishedTimeText": {"simpleText": age}}


def test_youtube_counts_only_tagged_titles():
    html = _page([v("ABC dulu #ABCDuluGaSih", "Kopi ABC"), v("Revisi #abcdulugasih", "Kopi ABC", "3 weeks ago"),
                  v("random sneaker review", "Someone")])
    ev = youtube.parse("abcdulugasih", html)
    assert ev.items_viewed == 3 and ev.tagged_items == 2
    assert ev.top_accounts[0].handle == "Kopi ABC" and ev.top_accounts[0].tagged_items == 2
    assert ev.last_30d == 2


def test_youtube_layout_change_is_an_error_not_empty():
    ev = youtube.parse("x", "<html>nothing here</html>")
    assert ev.status == "error"


def test_youtube_empty_page():
    ev = youtube.parse("x", "<html>var ytInitialData = {};</script> Not much to see right now</html>")
    assert ev.status == "empty"


def test_collector_ingest_maps_agent_json():
    ev = ingest.from_collector({
        "tag": "jadiinmaumu", "platform": "instagram", "status": "login required",
        "bucket_text": "not shown", "items_viewed": 0, "tagged_items": 0,
        "recency": {"last_7d": "not shown", "last_30d": "not shown"},
        "top_accounts": [], "meaning_collision": "not checked"})
    assert ev.status == "login_required" and not ev.usable
    assert ev.last_30d is None and ev.bucket_text is None and not ev.meaning_collision
    ev2 = ingest.from_collector({"tag": "t", "platform": "tiktok", "status": "ok", "tagged_items": 6,
                                 "other_accounts_using_tag": 2, "meaning_collision": "yes: lyrics",
                                 "top_accounts": [{"handle": "NCFS", "tagged_items": 4, "looks_like_brand": True}]})
    assert ev2.meaning_collision and ev2.top_accounts[0].looks_like_brand


def test_news_split_and_parse():
    assert split_camel("LanjutTerus") == "Lanjut Terus"
    rss = ("<rss><channel><item><title>a</title><source>Kompas</source>"
           "<pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item></channel></rss>")
    ev = news_parse("x", rss)
    assert ev.tagged_items == 1 and ev.other_accounts == 1 and ev.last_30d == 0


def test_youtube_owner_from_concentration_not_name():
    html = _page([v("a #abcdulugasih", "Kopi ABC") for _ in range(4)] + [v("b #abcdulugasih", "Fan")])
    ev = youtube.parse("abcdulugasih", html)
    assert ev.top_accounts[0].looks_like_brand and not ev.top_accounts[1].looks_like_brand


def test_collector_not_found_status():
    ev = ingest.from_collector({"tag": "kopisorebandung9x", "platform": "tiktok",
                                "status": "hashtag not found", "tagged_items": 0})
    assert ev.status == "not_found" and ev.usable
