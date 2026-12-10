"""Hacker News, Algolia API üzerinden (`front_page` + points threshold).

HN bir community signal'dir: puanı pre-filter'a girer, ama gündem hesabında
ayrı bir source sayılmaz (link verdiği yayın sayılır).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from feedmemore.models import Article

ALGOLIA_URL = "https://hn.algolia.com/api/v1/search"


def fetch_hn(client: httpx.Client, src: dict[str, Any]) -> list[Article]:
    params = {
        "tags": src.get("tags", "front_page"),
        "numericFilters": f"points>={src.get('min_points', 100)}",
        "hitsPerPage": src.get("max_items_per_day", 30),
    }
    resp = client.get(ALGOLIA_URL, params=params)
    resp.raise_for_status()
    articles = []
    for hit in resp.json().get("hits", []):
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}"
        created = hit.get("created_at_i")
        articles.append(
            Article(
                id="",
                source_id=src["id"],
                title=hit.get("title", ""),
                url=url,
                description="",
                published_at=datetime.fromtimestamp(created, UTC) if created else None,
                role="signal",
                community_score=hit.get("points"),
            )
        )
    return articles
