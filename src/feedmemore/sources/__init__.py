"""Source'lardan aday makaleleri toplar. Bir source'un hatası diğerlerini durdurmaz."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from feedmemore.models import Article
from feedmemore.sources.hn import fetch_hn
from feedmemore.sources.rss import fetch_rss

log = logging.getLogger(__name__)

USER_AGENT = "FeedMeMore/0.1 (+https://github.com/boranozum/Feed-Me-More)"

FETCHERS = {
    "rss": fetch_rss,
    "atom": fetch_rss,
    "hn_algolia": fetch_hn,
}


@dataclass
class FetchResult:
    articles: list[Article] = field(default_factory=list)
    per_source: dict[str, int] = field(default_factory=dict)  # feed health için
    errors: dict[str, str] = field(default_factory=dict)


def fetch_all(sources: list[dict[str, Any]]) -> FetchResult:
    result = FetchResult()
    with httpx.Client(
        timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True
    ) as client:
        for src in sources:
            fetcher = FETCHERS.get(src["type"])
            if fetcher is None:
                log.info("source %s: tip %s henüz desteklenmiyor, atlandı", src["id"], src["type"])
                continue
            try:
                items = fetcher(client, src)
            except Exception as e:  # tek source'un hatası pipeline'ı durdurmamalı
                log.warning("source %s başarısız: %s", src["id"], e)
                result.errors[src["id"]] = str(e)
                continue
            result.per_source[src["id"]] = len(items)
            result.articles.extend(items)

    for i, a in enumerate(result.articles, start=1):
        a.id = f"a{i}"
    return result


def check_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Feed health / doğrulama: her source için içerik sayısı ve en yeni içeriğin tarihi."""
    report = []
    with httpx.Client(
        timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True
    ) as client:
        for src in sources:
            row: dict[str, Any] = {"id": src["id"], "enabled": src.get("enabled", True)}
            fetcher = FETCHERS.get(src["type"])
            if fetcher is None:
                row["status"] = f"desteklenmeyen tip: {src['type']}"
            else:
                try:
                    items = fetcher(client, src)
                    dates = [a.published_at for a in items if a.published_at]
                    row.update(
                        status="ok" if items else "boş",
                        items=len(items),
                        newest=max(dates).isoformat() if dates else None,
                    )
                except Exception as e:
                    row["status"] = f"hata: {e}"
            report.append(row)
    return report
