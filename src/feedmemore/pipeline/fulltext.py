"""Seçilen haberlerin tam metnini çeker. Yalnızca huninin dar ucunda çalışır."""

from __future__ import annotations

import logging

import httpx
import trafilatura

log = logging.getLogger(__name__)

MAX_CHARS = 6000  # summarization prompt'unu küçük tutmak için


def fetch_fulltext(client: httpx.Client, url: str) -> str | None:
    try:
        resp = client.get(url)
        resp.raise_for_status()
    except httpx.HTTPError as e:
        log.warning("full-text alınamadı %s: %s", url, e)
        return None
    text = trafilatura.extract(resp.text, include_comments=False, include_tables=False)
    return text[:MAX_CHARS] if text else None
