from hescheckd.adapters.base import normalize_tag
from hescheckd.variants import generate, split_words


def tags(**kw):
    return [c.tag for c in generate(**kw)]


def test_split_words():
    assert split_words("LanjutTerus") == ["Lanjut", "Terus"]
    assert split_words("segar_bareng") == ["segar", "bareng"]
    assert split_words("FootLockerDay26") == ["Foot", "Locker", "Day", "26"]


def test_casing_variants_are_never_suggested_and_original_is_excluded():
    out = generate("ABCDuluGaSih", brand="Kopi")
    keys = [normalize_tag(c.tag) for c in out]
    assert "abcdulugasih" not in keys
    assert len(keys) == len(set(keys))


def test_brand_prefix_first_and_id_en_pair():
    out = generate("LanjutTerus", brand="Rexona")
    assert out[0].rule == "brand-prefix" and out[0].tag == "RexonaLanjutTerus"
    assert any(c.rule == "id-en-pair" and c.tag == "continuekeepgoing" for c in out)


def test_year_rollover():
    out = {c.rule: c.tag for c in generate("FootLockerDay26")}
    assert out["year-rollover"] == "FootLockerDay27"
    assert "year-rollover" not in {c.rule for c in generate("abc2")}   # not a year


def test_limit_and_dedupe_and_no_empty():
    out = generate("x", limit=5)
    assert len(out) <= 5 and all(normalize_tag(c.tag) for c in out)
