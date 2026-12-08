"""LLM'siz ön eleme: URL normalizasyonu, dedup, tazelik, keyword filtresi, source limiti."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from feedmemore.models import Article

TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src", "cmpid"}


def normalize_url(url: str) -> str:
    """Tracking parametrelerini, fragment'ı, AMP yolunu ve sondaki /'yi temizler."""
    parts = urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    path = parts.path
    if path.endswith("/amp"):
        path = path[: -len("/amp")]
    if path.endswith("/") and len(path) > 1:
        path = path[:-1]
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit((parts.scheme.lower() or "https", host, path, urlencode(query), ""))


def _matches_keywords(article: Article, src: dict[str, Any]) -> bool:
    text = f"{article.title} {article.description}".lower()
    include = [k.lower() for k in src.get("include_keywords", [])]
    exclude = [k.lower() for k in src.get("exclude_keywords", [])]
    if include and not any(k in text for k in include):
        return False
    return not any(k in text for k in exclude)


def prefilter(
    articles: list[Article],
    sources: list[dict[str, Any]],
    known_urls: set[str],
    now: datetime,
    max_age_hours: int = 36,
) -> list[Article]:
    by_id = {s["id"]: s for s in sources}
    cutoff = now - timedelta(hours=max_age_hours)
    seen: set[str] = set()
    per_source: dict[str, int] = defaultdict(int)
    kept: list[Article] = []

    for a in articles:
        src = by_id.get(a.source_id, {})
        a.url = normalize_url(a.url)
        if a.url in seen or a.url in known_urls:
            continue
        if a.published_at and a.published_at < cutoff:
            continue
        if not _matches_keywords(a, src):
            continue
        limit = src.get("max_items_per_day")
        if limit is not None and per_source[a.source_id] >= limit:
            continue
        seen.add(a.url)
        per_source[a.source_id] += 1
        kept.append(a)
    return kept
