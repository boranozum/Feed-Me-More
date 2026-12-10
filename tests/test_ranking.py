from feedmemore.models import Article
from feedmemore.pipeline.ranking import rank, sanitize_clusters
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
