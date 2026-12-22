from feedmemore.models import Article, ScoredEvent
from feedmemore.pipeline.scoring import (
    elimination_reason,
    gundem_score,
    score_and_select,
    source_count,
    total_score,
)

CFG = {
    "weights": {"etki": 3, "yenilik": 2, "somutluk": 1},
    "etki_min_bonus": 0.25,
    "gundem_buckets": [{"min_sources": 4, "value": 2}, {"min_sources": 2, "value": 1}],
    "threshold": 10,
    "max_items": 7,
    "per_category_quota": 2,
    "hype_quota": None,
}
KNOWN = {"ai_llm", "security", "dev_tools", "gaming"}
EDGE = {"gaming"}


def ev(**kw) -> ScoredEvent:
    base = dict(
        article_ids=["a1"],
        title="t",
        sektorel_etki=2,
        kisisel_etki=1,
        yenilik=2,
        somutluk=3,
        hype=False,
        alt_konu="ai_llm",
        best_source="a1",
        gerekce="",
    )
    base.update(kw)
    return ScoredEvent(**base)


def test_etki_uses_max_plus_min_bonus():
    # "veya" mantığı: sektörel 3, kişisel 0 -> etki 3
    e = ev(sektorel_etki=3, kisisel_etki=0, yenilik=0, somutluk=0)
    assert total_score(e, CFG) == 9
    # iki eksende yüksek olan bir adım öne çıkar: 3 + 0.25*2 = 3.5
    e = ev(sektorel_etki=3, kisisel_etki=2, yenilik=0, somutluk=0)
    assert total_score(e, CFG) == 10.5


def test_gundem_buckets():
    b = CFG["gundem_buckets"]
    assert [gundem_score(n, b) for n in (0, 1, 2, 3, 4, 9)] == [0, 0, 1, 1, 2, 2]


def test_source_count_ignores_aggregators_and_merges_owners():
    sources = {
        "hn": {"counts_for_gundem": False},
        "verge": {"owner": "vox"},
        "polygon": {"owner": "vox"},
        "ars": {},
    }
    arts = {
        "a1": Article("a1", "hn", "t", "u1"),
        "a2": Article("a2", "verge", "t", "u2"),
        "a3": Article("a3", "polygon", "t", "u3"),
        "a4": Article("a4", "ars", "t", "u4"),
    }
    e = ev(article_ids=["a1", "a2", "a3", "a4"])
    assert source_count(e, arts, sources) == 2  # vox + ars


def test_elimination_rules():
    assert elimination_reason(ev(alt_konu="x"), EDGE, KNOWN).startswith("bilinmeyen")
    assert elimination_reason(ev(devam_eden_hikaye="s1", yeni_gelisme=False), EDGE, KNOWN)
    assert elimination_reason(ev(devam_eden_hikaye="s1", yeni_gelisme=True), EDGE, KNOWN) is None
    assert elimination_reason(ev(somutluk=0), EDGE, KNOWN)  # gündem 0
    assert elimination_reason(ev(alt_konu="gaming", sektorel_etki=2), EDGE, KNOWN)
    assert elimination_reason(ev(alt_konu="gaming", sektorel_etki=3), EDGE, KNOWN) is None


def test_selection_threshold_quota_and_max():
    events = [ev(title=f"ai{i}", yenilik=3) for i in range(3)]  # 3 ai_llm
    events += [ev(title="sec", alt_konu="security", yenilik=3)]
    events += [ev(title="low", alt_konu="dev_tools", sektorel_etki=0, kisisel_etki=0, yenilik=0)]
    arts = {"a1": Article("a1", "s", "t", "u")}
    selected, all_events = score_and_select(events, arts, {"s": {}}, CFG, EDGE, KNOWN)
    titles = [e.title for e in selected]
    assert titles.count("ai0") + titles.count("ai1") + titles.count("ai2") == 2  # kota
    assert "sec" in titles
    assert "low" not in titles
    reasons = {e.title: e.eliminated_reason for e in all_events}
    assert reasons["low"] == "threshold altı"
    assert "alt_konu kotası dolu" in reasons.values()


def test_category_quota_override():
    cfg = {**CFG, "category_quota_overrides": {"security": 3}}
    events = [ev(title=f"s{i}", alt_konu="security") for i in range(4)]
    events += [ev(title=f"a{i}", alt_konu="ai_llm") for i in range(3)]
    selected, _ = score_and_select(events, {}, {}, cfg, EDGE, KNOWN)
    cats = [e.alt_konu for e in selected]
    assert cats.count("security") == 3  # istisna
    assert cats.count("ai_llm") == 2  # genel kota


def test_hype_quota():
    cfg = {**CFG, "hype_quota": 1}
    events = [
        ev(title="h1", hype=True, alt_konu="ai_llm"),
        ev(title="h2", hype=True, alt_konu="security"),
    ]
    selected, _ = score_and_select(events, {}, {}, cfg, EDGE, KNOWN)
    assert len(selected) == 1


def test_kisisel_etki_capped_without_profile_match():
    cfg = {**CFG, "kisisel_etki_eslesmesiz_max": 1}
    bos = ev(kisisel_etki=3, profil_eslesme=None)
    dolu = ev(kisisel_etki=3, profil_eslesme="Django")
    score_and_select([bos, dolu], {}, {}, cfg, EDGE, KNOWN)
    assert bos.kisisel_etki == 1
    assert dolu.kisisel_etki == 3


def test_kisisel_etki_cap_disabled_by_default():
    e = ev(kisisel_etki=3, profil_eslesme=None)
    score_and_select([e], {}, {}, CFG, EDGE, KNOWN)
    assert e.kisisel_etki == 3
