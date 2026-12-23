from hescheckd.models import Evidence, Account
from hescheckd.scoring import score, linked


def yt(tag, handle, n=12):
    return Evidence(tag=tag, source="youtube", tagged_items=n, other_accounts=0, last_30d=None,
                    top_accounts=[Account(handle, n, True)])


def test_unrelated_dominant_channel_is_not_an_owner():
    # 2026-12-10 run: "Tokobagdja" dominated #Mobee on YouTube and was called Owned.
    v = score("Mobee", [yt("Mobee", "Tokobagdja")])
    assert v.label == "Unknown"
    assert any("not linked" in r for r in v.reasons)


def test_ad_channel_is_not_milkow_unless_linked():
    assert score("milkow", [yt("milkow", "IKLAN TV INDONESIA NEW", 5)]).label == "Unknown"
    assert score("milkow", [yt("milkow", "Milkow Official", 5)]).label == "Owned, low traction"


def test_expected_owner_links_a_channel():
    v = score("didimax", [yt("didimax", "Belajar Forex Channel", 19)], expected_owner="Didimax")
    assert v.label == "Unknown"       # no shared word between channel and owner
    v = score("cenliyani", [yt("cenliyani", "Didimax - Belajar Forex", 19)], expected_owner="Didimax")
    assert v.label == "Owned, low traction"


def test_social_evidence_keeps_concentration_owner():
    tt = Evidence(tag="abcdulugasih", source="tiktok", tagged_items=45, other_accounts=35, last_30d=30,
                  top_accounts=[Account("Kopi ABC", 8, True)])
    assert score("abcdulugasih", [tt, yt("abcdulugasih", "Some Other Channel")]).label == "Owned and saturated"


def test_linked_helper():
    assert linked("Kopi ABC", "abcdulugasih")
    assert not linked("Sanzz YT", "WardahEventBlokM")
    assert linked("Wardah Beauty", "WardahEventBlokM")
