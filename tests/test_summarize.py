import logging

from feedmemore.models import ScoredEvent
from feedmemore.pipeline.summarize import summarize


class FakeLLM:
    def __init__(self):
        self.user = None

    def complete_json(self, system, user, max_tokens=4096):
        self.user = user
        return {
            "haberler": [
                {"id": "e1", "drop": False, "ne_oldu": "Oldu.", "neden_onemli": "Önemli."},
                {"id": "e2", "drop": True, "drop_nedeni": "metin yetersiz"},
            ]
        }


def _event(title):
    return ScoredEvent(
        article_ids=["a1"],
        title=title,
        sektorel_etki=2,
        kisisel_etki=2,
        yenilik=2,
        somutluk=2,
        hype=False,
        alt_konu="dev_tools",
        best_source="a1",
        gerekce="",
    )


def test_drop_is_filtered_and_reason_logged(caplog):
    events = [_event("Kalan"), _event("Düşen")]
    urls = {"e1": "https://x/1", "e2": "https://x/2"}
    with caplog.at_level(logging.INFO, logger="feedmemore.pipeline.summarize"):
        items, raw = summarize(FakeLLM(), events, {}, urls, "profil", "2026-12-09")

    assert [i.title for i in items] == ["Kalan"]
    assert "Düşen" in caplog.text and "metin yetersiz" in caplog.text
    assert raw["haberler"][1]["drop_nedeni"] == "metin yetersiz"  # artifact'e de geçer


def test_prompt_carries_profile_and_ranking_context():
    llm = FakeLLM()
    e = _event("Django 6.1 çıktı")
    e.kisisel_etki = 3
    e.gerekce = "stack'teki framework"
    summarize(
        llm,
        [e],
        {"e1": "Tam metin"},
        {"e1": "https://x/1"},
        "Backend team lead, Django",
        "2026-12-09",
    )

    assert "## BUGÜN\n2026-12-09" in llm.user
    assert '"okur_profili": "Backend team lead, Django"' in llm.user
    assert '"odak": "okur"' in llm.user
    assert '"secim_gerekcesi": "stack\'teki framework"' in llm.user
    assert '"metin": "Tam metin"' in llm.user


def test_low_personal_impact_gets_sector_focus():
    llm = FakeLLM()
    e = _event("Chrome post-kuantum imzaya geçti")
    e.kisisel_etki = 1
    summarize(llm, [e], {}, {"e1": "https://x/1"}, "Gizli profil", "2026-12-09")
    assert '"odak": "sektor"' in llm.user
    assert "Gizli profil" not in llm.user  # sektör haberine profil gitmez
    assert "secim_gerekcesi" not in llm.user  # gerekçe de profile atıf yapabilir
