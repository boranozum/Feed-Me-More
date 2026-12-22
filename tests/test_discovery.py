from datetime import UTC, date, datetime

import httpx
import pytest

from feedmemore import discovery
from feedmemore.config import DEFAULT_CONFIG_DIR, AppConfig
from feedmemore.sources.github import (
    GitHubClient,
    RateLimitError,
    clean_readme,
    repo_from_url,
    stars_in_window,
)

DAY = date(2026, 12, 25)  # Cuma
SUNDAY = int(datetime(2026, 12, 20, tzinfo=UTC).timestamp())
WEEK = 7 * 86400


def history(this_week, last_week):
    return [{"week": SUNDAY, "days": this_week}, {"week": SUNDAY - WEEK, "days": last_week}]


def test_velocity_counts_last_full_days_only():
    # Cuma'dan önceki 7 tam gün: geçen Cuma, Cumartesi + bu Pazar..Perşembe.
    # Bugün (99) yarım gün, Cumartesi henüz gelmedi.
    weeks = history([1, 2, 3, 4, 5, 99, 0], [50, 50, 50, 50, 50, 10, 20])
    assert stars_in_window(weeks, DAY, 7) == 15 + 30


def test_velocity_on_sunday_uses_previous_week():
    weeks = history([99, 0, 0, 0, 0, 0, 0], [1, 1, 1, 1, 1, 1, 1])
    assert stars_in_window(weeks, date(2026, 12, 20), 7) == 7


def test_velocity_of_repo_younger_than_window():
    assert stars_in_window(history([0, 0, 0, 5, 6, 1, 0], [])[:1], DAY, 7) == 11


@pytest.mark.parametrize(
    ("url", "repo"),
    [
        ("https://github.com/o/r", "o/r"),
        ("https://www.github.com/o/r.git", "o/r"),
        ("https://github.com/o/r/tree/main/x?y=1", "o/r"),
        ("https://github.com/o", None),
        ("https://gist.github.com/o/r", None),
        ("https://example.com/github.com/o/r", None),
        (None, None),
    ],
)
def test_repo_from_url(url, repo):
    assert repo_from_url(url) == repo


def test_clean_readme_strips_badges_and_html():
    text = (
        '<!-- gizli\nnot --><p align="center"><img src="x"></p>\n\n# Tool\n'
        "[![CI](https://b/x.svg)](https://ci)\nSee [docs](https://d). a < b\n"
        "&nbsp;&nbsp;\n&lt;id&gt;"
    )
    assert clean_readme(text, 100) == "# Tool\nSee docs. a < b\n<id>"
    assert clean_readme("abcdef", 3) == "abc"


def test_build_query_dates():
    q = discovery.build_query(
        {
            "q": "topic:x",
            "created_within_days": 180,
            "created_before_days": 31,
            "pushed_within_days": 14,
        },
        DAY,
    )
    assert q == "topic:x created:2026-06-28..2026-11-24 pushed:>=2026-12-11"
    assert (
        discovery.build_query({"q": "topic:x", "created_within_days": 30}, DAY)
        == "topic:x created:2026-11-25..*"
    )


def test_exclude_keywords_match_whole_words():
    pat = discovery._exclude_pattern(["game", "3d"])
    assert pat.search("o/my_game-kit")
    assert pat.search("a 3d engine")
    assert not pat.search("gamechanger for teams")
    assert discovery._exclude_pattern([]) is None


def test_topic_spam():
    assert discovery.is_topic_spam(["beginner-navicat-17", "navicat-17-tutorial", "postgresql"])
    # dürüst repo'larda görülen topic'ler
    assert not discovery.is_topic_spam(["code-review", "ai-code-review", "pr-review", "mcp"])
    assert not discovery.is_topic_spam(["product-demo"])


def repo(name, stars=1000, **kw):
    return {
        "full_name": name,
        "html_url": f"https://github.com/{name}",
        "description": "A tool",
        "topics": [],
        "stargazers_count": stars,
        "created_at": "2026-12-01T00:00:00Z",
        "license": {"spdx_id": "MIT"},
        **kw,
    }


class FakeGitHub:
    """api.github.com + hn.algolia.com. `daily`: repo başına günlük yeni star sayısı."""

    def __init__(self, searches, daily=None, extra=None, hits=(), broken=()):
        self.searches, self.daily = searches, daily or {}
        self.extra, self.hits, self.broken = extra or {}, hits, broken
        self.requests = []

    def __call__(self, request):
        path = request.url.path
        self.requests.append(request)
        if any(b in str(request.url) for b in self.broken):
            return httpx.Response(500)
        if request.url.host == "hn.algolia.com":
            return httpx.Response(200, json={"hits": list(self.hits)})
        if path == "/search/repositories":
            key = request.url.params["q"].split()[0]
            return httpx.Response(200, json={"items": self.searches[key]})
        name = "/".join(path.split("/")[2:4])
        if path.endswith("/history"):
            n = self.daily.get(name, 100)
            return httpx.Response(200, json=history([n] * 7, [n] * 7))
        if path.endswith("/readme"):
            return httpx.Response(200, text=f"# {name}")
        return httpx.Response(200, json=self.extra[name])


CFG = {
    "velocity_window_days": 7,
    "min_velocity": 100,
    "max_history_per_group": 10,
    "shortlist_per_group": 2,
    "readme_chars": 100,
    "exclude_keywords": ["video"],
    "groups": [
        {"id": "g1", "min_velocity": 10, "queries": [{"q": "topic:a"}]},
        {"id": "g2", "queries": [{"q": "topic:b"}]},
    ],
}


def collect(fake, cfg=CFG, shown=()):
    transport = httpx.MockTransport(fake)
    with GitHubClient("tok", transport) as gh, httpx.Client(transport=transport) as hn:
        return discovery.collect_candidates(gh, hn, cfg, DAY, lambda r: r in shown)


def reasons(result):
    return {c.repo: c.eliminated_reason for c in result.candidates}


def test_cheap_elimination_saves_history_calls():
    fake = FakeGitHub(
        {
            "topic:a": [
                repo("o/ok"),
                repo("o/shown"),
                repo("o/fork", fork=True),
                repo("o/old", archived=True),
                repo("o/nolicense", license=None),
                repo("o/clip", topics=["video"]),
            ],
            "topic:b": [],
        }
    )
    result = collect(fake, shown={"o/shown"})
    assert reasons(result) == {
        "o/ok": None,
        "o/shown": "daha önce gösterildi",
        "o/fork": "fork",
        "o/old": "arşivlenmiş",
        "o/nolicense": "lisans yok",
        "o/clip": "exclude keyword: video",
    }
    assert sum(r.url.path.endswith("/history") for r in fake.requests) == 1
    assert result.shortlist[0].readme == "# o/ok"
    assert result.shortlist[0].velocity == 700


def test_group_thresholds_quota_and_first_group_wins():
    fake = FakeGitHub(
        {
            "topic:a": [repo("o/a1"), repo("o/a2"), repo("o/a3"), repo("o/both")],
            "topic:b": [repo("o/both"), repo("o/b1"), repo("o/b2")],
        },
        # g1 eşiği 10, g2 eşiği varsayılan 100 (haftalık)
        daily={"o/a1": 3, "o/a2": 5, "o/a3": 1, "o/both": 4, "o/b1": 3, "o/b2": 50},
    )
    result = collect(fake)
    assert reasons(result) == {
        "o/a1": "grup kotası",
        "o/a2": None,
        "o/a3": "velocity < 10",
        "o/both": None,
        "o/b1": "velocity < 100",
        "o/b2": None,
    }
    assert {c.repo: c.group for c in result.candidates}["o/both"] == "g1"


def test_history_limit_prefers_fast_growing_repos():
    fake = FakeGitHub(
        {
            "topic:a": [
                repo("o/old", 5000, created_at="2025-12-01T00:00:00Z"),
                repo("o/new", 1000),
            ],
            "topic:b": [],
        }
    )
    result = collect(fake, {**CFG, "max_history_per_group": 1})
    assert reasons(result) == {"o/old": "history limiti", "o/new": None}


def test_show_hn_adds_repos_and_points():
    fake = FakeGitHub(
        {"topic:a": [repo("Org/Known")], "topic:b": []},
        extra={"o/fromhn": repo("o/fromhn"), "o/oldname": repo("o/renamed")},
        hits=[
            {"url": "https://github.com/org/known", "points": 40},
            {"url": "https://github.com/o/fromhn", "points": 90},
            {"url": "https://github.com/o/oldname", "points": 30},
            {"url": "https://example.com", "points": 500},
        ],
    )
    hn = {"group": "show_hn", "min_points": 20, "window_days": 8, "min_velocity": 50}
    result = collect(fake, {**CFG, "show_hn": hn, "shortlist_per_group": 5})
    assert {c.repo: (c.group, c.hn_points) for c in result.shortlist} == {
        "Org/Known": ("g1", 40),
        "o/fromhn": ("show_hn", 90),
        "o/renamed": ("show_hn", 30),
    }
    # token HN'e gitmemeli
    for r in fake.requests:
        assert ("authorization" in r.headers) == (r.url.host == "api.github.com")


def test_partial_failures_are_recorded_not_raised():
    fake = FakeGitHub(
        {"topic:a": [repo("o/ok"), repo("o/bad")], "topic:b": []},
        broken=["topic%3Ab", "o/bad/stargazers", "o/ok/readme", "hn.algolia"],
    )
    hn = {"group": "show_hn", "min_points": 20, "window_days": 8}
    result = collect(fake, {**CFG, "show_hn": hn})
    assert reasons(result) == {"o/ok": None, "o/bad": "velocity okunamadı"}
    assert sorted(result.errors) == [
        "history:o/bad",
        "readme:o/ok",
        "search:topic:b",
        "show_hn",
    ]


def test_all_searches_failing_raises():
    with pytest.raises(RuntimeError, match="hepsi başarısız"):
        collect(FakeGitHub({}, broken=["/search/"]))


def test_rate_limit_stops_remaining_calls(monkeypatch):
    monkeypatch.setattr(discovery, "WORKERS", 1)
    calls = []

    def limited(key):
        calls.append(key)
        raise RateLimitError("dolu")

    errors = {}
    assert discovery._parallel(["a", "b", "c"], limited, "x", errors) == {}
    assert calls == ["a"]
    assert set(errors) == {"x:a", "x:b", "x:c"}


@pytest.mark.parametrize(
    ("status", "headers", "limited"),
    [
        (403, {"x-ratelimit-remaining": "0"}, True),
        (429, {"retry-after": "3600"}, True),
        (403, {"x-ratelimit-remaining": "10"}, False),
    ],
)
def test_rate_limit_detection(status, headers, limited):
    transport = httpx.MockTransport(lambda r: httpx.Response(status, headers=headers))
    expected = RateLimitError if limited else httpx.HTTPStatusError
    with GitHubClient(None, transport) as gh, pytest.raises(expected):
        gh.repo("o/r")


def test_short_retry_after_is_retried(monkeypatch):
    monkeypatch.setattr("feedmemore.sources.github.time.sleep", lambda s: None)
    responses = iter(
        [httpx.Response(429, headers={"retry-after": "1"}), httpx.Response(200, json={"ok": 1})]
    )
    with GitHubClient(None, httpx.MockTransport(lambda r: next(responses))) as gh:
        assert gh.repo("o/r") == {"ok": 1}


def test_repo_config_is_valid():
    cfg = AppConfig(DEFAULT_CONFIG_DIR).discovery
    ids = [g["id"] for g in cfg["groups"]]
    assert len(ids) == len(set(ids))
    assert cfg["show_hn"]["group"] not in ids
    for g in cfg["groups"]:
        for spec in g["queries"]:
            assert "created:" in discovery.build_query(spec, DAY)
