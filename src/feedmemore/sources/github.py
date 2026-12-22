"""GitHub REST API: repo arama, star geçmişi, README (discovery lane)."""

from __future__ import annotations

import html
import re
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from feedmemore.sources import USER_AGENT

API_URL = "https://api.github.com"
MAX_RETRY_AFTER = 60  # saniye; daha uzun bekleme isteyen rate limit'te vazgeçilir

_REPO_URL_RE = re.compile(r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+)", re.IGNORECASE)


class RateLimitError(RuntimeError):
    """GitHub rate limit'i doldu; kalan call'ları denemenin anlamı yok."""


def repo_from_url(url: str | None) -> str | None:
    """GitHub repo URL'sinden owner/name; repo URL'si değilse None."""
    m = _REPO_URL_RE.match(url or "")
    return f"{m[1]}/{m[2].removesuffix('.git')}" if m else None


def stars_in_window(weeks: list[dict[str, Any]], day: date, window_days: int) -> int:
    """`day`den önceki `window_days` tam günde kazanılan star sayısı.

    History haftalık gruplar döndürür: `week` Pazar gününün timestamp'i, `days` Pazar'dan
    başlayan 7 günlük sayı. Haftanın henüz gelmemiş günleri 0'dır; bu yüzden son N eleman
    değil, tarihler esas alınır. Bugün de yarım gün olduğu için dışarıda kalır.
    """
    start = day - timedelta(days=window_days)
    total = 0
    for w in weeks:
        sunday = datetime.fromtimestamp(w["week"], UTC).date()
        for i, count in enumerate(w["days"]):
            if start <= sunday + timedelta(days=i) < day:
                total += count
    return total


def clean_readme(text: str, limit: int) -> str:
    """Badge, görsel, HTML ve link URL'lerini atar; ilk `limit` karakteri döndürür."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"</?[a-zA-Z][^>]*>", "", text)
    text = html.unescape(text)  # &nbsp; vb.; tag temizliğinden sonra, &lt;x&gt; metin kalsın
    lines = (line.strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)[:limit]


class GitHubClient:
    """Thread-safe (httpx.Client gibi). Token yalnızca api.github.com'a gider."""

    def __init__(self, token: str | None, transport: httpx.BaseTransport | None = None):
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.http = httpx.Client(
            base_url=API_URL,
            timeout=20,
            headers=headers,
            follow_redirects=True,  # adı değişen repo'lar 301 döner
            transport=transport,
        )

    def __enter__(self) -> GitHubClient:
        return self

    def __exit__(self, *exc) -> None:
        self.http.close()

    def _get(self, path: str, **kwargs) -> httpx.Response:
        resp = self.http.get(path, **kwargs)
        if _is_rate_limited(resp):
            wait = int(resp.headers.get("retry-after", MAX_RETRY_AFTER + 1))
            if wait > MAX_RETRY_AFTER:
                raise RateLimitError(f"GitHub rate limit: {path}")
            time.sleep(wait)
            resp = self.http.get(path, **kwargs)
            if _is_rate_limited(resp):
                raise RateLimitError(f"GitHub rate limit: {path}")
        resp.raise_for_status()
        return resp

    def search(self, query: str) -> list[dict[str, Any]]:
        """Star'a göre ilk 100 repo."""
        params = {"q": query, "sort": "stars", "per_page": 100}
        return self._get("/search/repositories", params=params).json()["items"]

    def repo(self, full_name: str) -> dict[str, Any]:
        return self._get(f"/repos/{full_name}").json()

    def star_history(self, full_name: str, weeks: int) -> list[dict[str, Any]]:
        return self._get(
            f"/repos/{full_name}/stargazers/history", params={"per_page": weeks}
        ).json()

    def readme(self, full_name: str) -> str:
        return self._get(
            f"/repos/{full_name}/readme", headers={"Accept": "application/vnd.github.raw+json"}
        ).text


def _is_rate_limited(resp: httpx.Response) -> bool:
    return resp.status_code == 429 or (
        resp.status_code == 403
        and ("retry-after" in resp.headers or resp.headers.get("x-ratelimit-remaining") == "0")
    )
