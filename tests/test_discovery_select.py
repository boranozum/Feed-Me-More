from datetime import date

import pytest

from feedmemore.config import DEFAULT_CONFIG_DIR, AppConfig
from feedmemore.discovery import RepoCandidate
from feedmemore.discovery_select import build_user_prompt, format_age, select_tools, strip_claims

DAY = date(2026, 12, 25)
CFG = {
    "weights": {"profil_uyumu": 2, "kullanilabilirlik": 1, "ozgunluk": 1},
    "minimums": {"profil_uyumu": 2, "kullanilabilirlik": 2},
    "max_tools": 3,
    "max_per_group": 1,
}


class FakeLLM:
    def __init__(self, raw):
        self.raw, self.calls = raw, 0

    def complete_json(self, system, user, max_tokens=4096):
        self.calls += 1
        return self.raw


def cand(name, group, velocity=100):
    return RepoCandidate(
        repo=f"o/{name}",
        url=f"https://github.com/o/{name}",
        group=group,
        description="desc",
        topics=[],
        stars=1000,
        created_at="2026-12-01T00:00:00Z",
        license="MIT",
        velocity=velocity,
        readme="readme",
    )


def row(i, uyum=3, kullan=3, ozgun=2, **kw):
    return {
        "id": f"r{i}",
        "profil_uyumu": uyum,
        "kullanilabilirlik": kullan,
        "ozgunluk": ozgun,
        "supheli": False,
        "abonelik_havuzu": False,
        "ne_yapar": "Ne yapar.",
        "neden_ilginc": "Neden.",
        **kw,
    }


def run(cands, rows):
    chosen, tools, _ = select_tools(FakeLLM({"araclar": rows}), cands, CFG, "okur", DAY)
    return [t.repo for t in chosen], {t.repo: t.eliminated_reason for t in tools}


def test_quota_velocity_tiebreak_and_max_tools():
    cands = [cand("a", "g1", 10), cand("b", "g1", 50), cand("c", "g2"), cand("d", "g3"),
             cand("e", "g4")]  # fmt: skip
    rows = [row(1), row(2), row(3, ozgun=3), row(4, uyum=2), row(5, uyum=2, ozgun=1)]
    chosen, reasons = run(cands, rows)
    assert chosen == ["o/c", "o/b", "o/d"]  # 12, 11 (velocity), 9
    assert reasons["o/a"] == "grup kotası"
    assert reasons["o/e"] == "max_tools"


def test_eliminations():
    cands = [cand(n, f"g{n}") for n in "abcdef"]
    rows = [
        row(1, supheli=True, supheli_nedeni="installer"),
        row(2, uyum=1),
        row(3, kullan=1),
        row(4, neden_ilginc=None),
        {k: v for k, v in row(5).items() if k != "supheli"},
    ]
    chosen, reasons = run(cands, rows)
    assert chosen == []
    assert reasons == {
        "o/a": "şüpheli: installer",
        "o/b": "profil_uyumu < 2",
        "o/c": "kullanilabilirlik < 2",
        "o/d": "metin yok",
        "o/e": "şüpheli: neden belirtilmedi",
        "o/f": "model döndürmedi",
    }


@pytest.mark.parametrize("bad", [9, -1, "3", None, True, 2.5])
def test_out_of_range_scores_are_not_trusted(bad):
    assert run([cand("a", "g")], [row(1, uyum=bad)])[0] == []


@pytest.mark.parametrize("raw", [[], {}, {"araclar": ["x", {"id": "r99"}]}])
def test_malformed_output_selects_nothing(raw):
    chosen, tools, _ = select_tools(FakeLLM(raw), [cand("a", "g")], CFG, "okur", DAY)
    assert chosen == []
    assert tools[0].eliminated_reason == "model döndürmedi"


def test_url_comes_from_candidate_not_model():
    raw = {"araclar": [row(1, url="https://evil", repo="x/y")]}
    chosen, _, _ = select_tools(FakeLLM(raw), [cand("a", "g")], CFG, "okur", DAY)
    item = chosen[0].to_item(DAY)
    assert (item.title, item.url) == ("a", "https://github.com/o/a")
    assert (item.ne_oldu, item.neden_onemli) == ("Ne yapar.", "Neden.")
    assert item.meta == "3 haftalık · 1.000 star"


@pytest.mark.parametrize(
    ("created", "age"),
    [
        ("2026-12-25", "0 günlük"),
        ("2026-12-12", "13 günlük"),
        ("2026-12-11", "2 haftalık"),
        ("2026-10-26", "2 aylık"),
        ("2024-12-25", "2 yıllık"),
    ],
)
def test_format_age(created, age):
    assert format_age(f"{created}T10:00:00Z", DAY) == age


def test_subscription_pooling_tools_are_eliminated():
    chosen, reasons = run([cand("a", "g")], [row(1, abonelik_havuzu=True)])
    assert (chosen, reasons) == ([], {"o/a": "abonelik havuzu"})


def test_empty_shortlist_skips_llm():
    llm = FakeLLM({})
    assert select_tools(llm, [], CFG, "okur", DAY) == ([], [], {})
    assert llm.calls == 0


def test_claims_are_removed_from_prompt():
    text = "A review tool. It catches 78.9% of bugs. The fastest one. Runs locally."
    text += "\n20x faster than X\nv2.0 for x86"
    assert strip_claims(text) == "A review tool.\nRuns locally.\nv2.0 for x86"
    c = cand("a", "g")
    c.readme = text
    assert "78.9" not in build_user_prompt([c], "okur", DAY)


def test_repo_config_is_valid():
    cfg = AppConfig(DEFAULT_CONFIG_DIR)
    assert set(cfg.discovery["selection"]) == set(CFG)
    assert "Kalibrasyon" in cfg.discovery_profile
