from datetime import UTC, datetime, timedelta

from feedmemore.models import Article
from feedmemore.pipeline.prefilter import normalize_url, prefilter

NOW = datetime(2026, 12, 8, 7, 30, tzinfo=UTC)


def test_normalize_url():
    assert (
        normalize_url("https://www.Example.com/post/amp?utm_source=x&id=3&fbclid=z#top")
        == "https://example.com/post?id=3"
    )
    assert normalize_url("https://example.com/a/") == "https://example.com/a"


def art(i, url, src="s", age_h=1, title="Django 6.1 released", desc=""):
    return Article(f"a{i}", src, title, url, desc, NOW - timedelta(hours=age_h))


def test_prefilter_dedup_age_keywords_and_limit():
    sources = [
        {"id": "s", "max_items_per_day": 2, "exclude_keywords": ["deal"]},
        {"id": "k", "include_keywords": ["postgres"]},
    ]
    articles = [
        art(1, "https://x.com/1"),
        art(2, "https://www.x.com/1/?utm_source=rss"),  # aynı URL
        art(3, "https://x.com/old", age_h=100),  # eski
        art(4, "https://x.com/deal", title="Best laptop deal"),  # exclude
        art(5, "https://x.com/known"),  # daha önce gönderilmiş
        art(6, "https://x.com/2"),
        art(7, "https://x.com/3"),  # source limiti (2) aşıldı
        art(8, "https://k.com/a", src="k", title="Redis 8"),  # include eşleşmedi
        art(9, "https://k.com/b", src="k", title="PostgreSQL 18"),
    ]
    kept = prefilter(articles, sources, {"https://x.com/known"}, NOW)
    assert [a.url for a in kept] == ["https://x.com/1", "https://x.com/2", "https://k.com/b"]
