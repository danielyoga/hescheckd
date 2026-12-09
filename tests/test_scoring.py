"""Pins the verdicts for the 5 calibration tags (docs/calibration.md).
Fixtures are approximations of the owner's pasted pages and the browser-agent run;
they encode behaviour, they are not proof the thresholds generalise."""
from hescheckd.models import Evidence, Account
from hescheckd.scoring import score

A = Account


def ev(tag, source, **kw):
    return Evidence(tag=tag, source=source, origin="collector", **kw)


def free_zero(tag):  # Mastodon/Bluesky are canary-only and blind for these tags
    return [Evidence(tag=tag, source="mastodon", status="empty")]


def test_abcdulugasih_owned_and_saturated():
    t = "abcdulugasih"
    evs = free_zero(t) + [
        ev(t, "tiktok", tagged_items=45, other_accounts=35, last_30d=30,
           top_accounts=[A("Kopi ABC", 8, True, "brand posts 60-74K likes")]),
        ev(t, "youtube", tagged_items=14, other_accounts=1, last_30d=13,
           top_accounts=[A("Kopi ABC", 13, True)])]
    assert score(t, evs).label == "Owned and saturated"


def test_jadiinmaumu_owned_low_traction():
    t = "jadiinmaumu"
    evs = free_zero(t) + [
        ev(t, "tiktok", tagged_items=6, other_accounts=2,
           top_accounts=[A("NCFS", 4, True, "event organizer")]),
        ev(t, "youtube", tagged_items=3, other_accounts=2, last_30d=0),
        ev(t, "instagram", status="login_required")]
    v = score(t, evs)
    assert v.label == "Owned, low traction"
    assert "instagram" in " ".join(v.reasons)  # blind source is reported


def test_lanjutterus_owned_with_collision():
    t = "LanjutTerus"
    evs = free_zero(t) + [
        ev(t, "tiktok", tagged_items=7, other_accounts=5, meaning_collision=True,
           top_accounts=[A("RexonaID", 2, True, "verified brand")]),
        ev(t, "youtube", tagged_items=3, other_accounts=2, last_30d=0, meaning_collision=True)]
    v = score(t, evs)
    assert v.label == "Owned, low traction" and v.collision


def test_lumasukangin_owned_low_traction_even_without_tagged_captions():
    t = "LUMAsukangin"
    evs = free_zero(t) + [
        ev(t, "tiktok", items_viewed=12, tagged_items=0, other_accounts=0,
           top_accounts=[A("laserin.indonesia", 0, True), A("luma.herbal", 0, True)]),
        ev(t, "youtube", status="empty")]
    assert score(t, evs).label == "Owned, low traction"


def test_footlockerday26_owned_event_ended():
    t = "FootLockerDay26"
    evs = free_zero(t) + [
        ev(t, "tiktok", tagged_items=33, other_accounts=25, last_30d=0,
           owner_signals=["captions mention @footlockerid and @adidasindonesia"],
           top_accounts=[A("Bentuk Management", 4, False, "talent agency")]),
        ev(t, "youtube", status="empty", last_30d=0)]
    assert score(t, evs).label == "Owned, event ended"


def test_zero_on_free_sources_only_is_unknown_never_claimable():
    t = "FootLockerDay26"
    evs = free_zero(t) + [Evidence(tag=t, source="youtube", status="empty"),
                          Evidence(tag=t, source="tiktok", status="captcha"),
                          Evidence(tag=t, source="instagram", status="login_required")]
    assert score(t, evs).label == "Unknown"


def test_claimable_needs_two_healthy_sources_including_social():
    t = "madeupxyz"
    ok = [ev(t, "tiktok", status="empty"), Evidence(tag=t, source="youtube", status="empty")]
    assert score(t, ok).label == "Claimable"
    assert score(t, ok[1:]).label == "Unknown"          # YouTube alone is not enough


def test_generic_phrase_with_no_use_is_not_claimable():
    t = "lanjutterus2"
    evs = [ev(t, "tiktok", status="empty", meaning_collision=True),
           Evidence(tag=t, source="youtube", status="empty")]
    assert score(t, evs).label == "Rideable"


def test_youtube_only_never_gives_claimable_saturated_or_rideable():
    t = "x"
    many = [Evidence(tag=t, source="youtube", tagged_items=40, other_accounts=30, last_30d=10)]
    assert score(t, many).label == "Unknown"


def test_youtube_concentration_alone_can_call_an_owner():
    t = "abcdulugasih"
    evs = [Evidence(tag=t, source="youtube", tagged_items=14, other_accounts=1, last_30d=13,
                    top_accounts=[A("Kopi ABC", 13, True)])]
    assert score(t, evs).label == "Owned, low traction"


def test_tiktok_not_found_gives_claimable_but_low_confidence_with_caveats():
    t = "kopisorebandung9x"
    evs = free_zero(t) + [ev(t, "tiktok", status="not_found"),
                          Evidence(tag=t, source="youtube", status="empty")]
    v = score(t, evs)
    assert v.label == "Claimable" and v.confidence == "low"
    assert any("banned or restricted" in r for r in v.reasons)
    assert any("claimable only on: tiktok" in r for r in v.reasons)


def test_claimable_medium_when_two_social_platforms_agree():
    t = "madeupxyz"
    evs = [ev(t, "tiktok", status="not_found"), ev(t, "instagram", status="empty"),
           Evidence(tag=t, source="youtube", status="empty")]
    assert score(t, evs).confidence == "medium"


def test_not_found_on_tiktok_alone_is_still_unknown_without_a_second_source():
    t = "madeupxyz"
    assert score(t, [ev(t, "tiktok", status="not_found")]).label == "Unknown"
