import logging

from feedmemore.models import ScoredEvent
from feedmemore.pipeline.summarize import summarize


class FakeLLM:
    def complete_json(self, system, user, max_tokens=4096):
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
        items, raw = summarize(FakeLLM(), events, {}, urls)

    assert [i.title for i in items] == ["Kalan"]
    assert "Düşen" in caplog.text and "metin yetersiz" in caplog.text
    assert raw["haberler"][1]["drop_nedeni"] == "metin yetersiz"  # artifact'e de geçer
