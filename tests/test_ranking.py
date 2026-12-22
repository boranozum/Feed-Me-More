from feedmemore.models import Article
from feedmemore.pipeline.ranking import popular_omitted, rank, sanitize_clusters
from feedmemore.sources.rss import apply_title_prefix


def _olay(baslik, ids, **kw):
    return {
        "makale_idleri": ids,
        "baslik": baslik,
        "sektorel_etki": 1,
        "kisisel_etki": 2,
        "yenilik": 2,
        "somutluk": 3,
        "hype": False,
        "alt_konu": "dev_tools",
        "en_iyi_kaynak": ids[0],
        "gerekce": "",
        **kw,
    }


class FakeLLM:
    def __init__(self, olaylar):
        self.olaylar = olaylar

    def complete_json(self, system, user, max_tokens=4096):
        return {"olaylar": self.olaylar}


ARTS = [Article(f"a{i}", "verge", f"Haber {i}", f"https://x/{i}") for i in range(1, 5)]
TAX = {"core": [{"id": "dev_tools"}], "edge": []}


def _rank(olaylar, profile="Stack: Django, Celery. İlgi: home lab."):
    return rank(FakeLLM(olaylar), ARTS, profile, TAX, [])


def test_article_in_multiple_events_stays_in_smallest():
    events, raw = _rank(
        [
            _olay("Büyük cluster", ["a2", "a3", "a1"]),
            _olay("Claude Code release", ["a1"]),
            _olay("Orta cluster", ["a4", "a1"], en_iyi_kaynak="a1"),
        ]
    )
    by_title = {e.title: e for e in events}
    assert by_title["Claude Code release"].article_ids == ["a1"]
    assert by_title["Büyük cluster"].article_ids == ["a2", "a3"]
    assert by_title["Orta cluster"].article_ids == ["a4"]
    assert by_title["Orta cluster"].best_source is None  # a1 artık bu olayda değil
    assert len(raw["_dogrulama"]["ihlaller"]) == 2


def test_unknown_and_duplicate_ids_removed_and_empty_event_dropped():
    events, raw = _rank([_olay("Tekrar", ["a1", "a1", "a99"]), _olay("Hayalet", ["a77"])])
    assert [(e.title, e.article_ids) for e in events] == [("Tekrar", ["a1"])]
    assert len(raw["_dogrulama"]["ihlaller"]) == 3


def test_clean_clusters_have_no_violations():
    events = [ev for ev in _rank([_olay("A", ["a1"]), _olay("B", ["a2", "a3"])])[0]]
    assert sanitize_clusters(events, {"a1", "a2", "a3"}) == []


def test_profile_match_must_appear_in_profile():
    events, _ = _rank(
        [
            _olay("Celery 6", ["a1"], profil_eslesme="celery"),  # büyük/küçük harf önemsiz
            _olay("Rails 9", ["a2"], profil_eslesme="Ruby on Rails"),  # profilde yok
            _olay("Bir şey", ["a3"], profil_eslesme=""),
        ]
    )
    assert [e.profil_eslesme for e in events] == ["celery", None, None]


def test_title_prefix():
    src = {"title_prefix": "Claude Code"}
    assert apply_title_prefix("v2.1.340", src) == "Claude Code v2.1.340"
    assert apply_title_prefix("Claude Code v2.1.340", src) == "Claude Code v2.1.340"
    assert apply_title_prefix("v2.1.340", {}) == "v2.1.340"


def test_omitted_candidates_are_recorded_and_popular_ones_logged(caplog):
    arts = [
        Article("a1", "hn", "Alınan", "https://x/1", community_score=900),
        Article("a2", "verge", "Puansız", "https://x/2"),
        Article("a3", "hn", "Az puanlı", "https://x/3", community_score=120),
        Article("a4", "hn", "Çok konuşulan", "https://x/4", community_score=2171),
    ]
    with caplog.at_level("INFO"):
        _, raw = rank(FakeLLM([_olay("A", ["a1"])]), arts, "", TAX, [])
    assert [a["id"] for a in raw["_dogrulama"]["atlanan"]] == ["a4", "a3", "a2"]
    assert "3/4 aday" in caplog.text
    assert "2171 Çok konuşulan" in caplog.text
    assert "Az puanlı" not in caplog.text


def test_popular_omitted_applies_threshold_and_limit():
    omitted = [{"id": f"a{s}", "community_score": s} for s in (2000, 1500, 1000, 999)]
    omitted.append({"id": "x", "community_score": None})
    top = popular_omitted(omitted, {"min_score": 1000, "max_items": 2})
    assert [a["community_score"] for a in top] == [2000, 1500]
    assert len(popular_omitted(omitted, {"min_score": 1000, "max_items": 9})) == 3
    assert popular_omitted(omitted, None) == []
