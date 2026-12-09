"""RSS / Atom feed'leri."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from typing import Any

import feedparser
import httpx

from feedmemore.models import Article

_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str, limit: int = 500) -> str:
    text = html.unescape(_TAG_RE.sub(" ", text or ""))
    text = " ".join(text.split())
    return text[:limit]


def _published(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime(*parsed[:6], tzinfo=UTC)


def apply_title_prefix(title: str, src: dict[str, Any]) -> str:
    """`title_prefix` olan source'larda başlığın başına ürün adını ekler.

    GitHub releases.atom gibi feed'lerde başlık yalnızca "v2.1.340" olur; ürün adı olmadan
    ranking modeli haberi profildeki araçla eşleştiremiyor.
    """
    prefix = src.get("title_prefix")
    if not prefix or title.lower().startswith(prefix.lower()):
        return title
    return f"{prefix} {title}"


def fetch_rss(client: httpx.Client, src: dict[str, Any]) -> list[Article]:
    resp = client.get(src["url"])
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    articles = []
    for entry in feed.entries:
        link = entry.get("link")
        title = entry.get("title")
        if not link or not title:
            continue
        articles.append(
            Article(
                id="",
                source_id=src["id"],
                title=apply_title_prefix(_clean(title, 300), src),
                url=link,
                description=_clean(entry.get("summary", "")),
                published_at=_published(entry),
                role=src.get("role", "text"),
            )
        )
    return articles
