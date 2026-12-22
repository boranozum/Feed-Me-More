"""Discovery lane — "Haftanın araçları" (skill'ler, MCP server'lar, agent araçları).

Tasarım: docs/discovery-yol-haritasi.md. Yalnızca Cuma günü çalışır.
- `collect_candidates` (LLM'siz): GitHub Search + HN Show HN → ucuz eleme → star velocity →
  grup kotasıyla kısa liste → README. `feedmemore discover` ile tek başına çalıştırılabilir.
- `weekly_tools`: kısa listeden tek LLM call ile 2-3 araç. Henüz implemente edilmedi.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx

from feedmemore.models import BulletinItem
from feedmemore.sources import USER_AGENT
from feedmemore.sources.github import (
    GitHubClient,
    RateLimitError,
    clean_readme,
    repo_from_url,
    stars_in_window,
)
from feedmemore.store.db import Queries

log = logging.getLogger(__name__)

HN_URL = "https://hn.algolia.com/api/v1/search_by_date"
WORKERS = 8  # GitHub'ın secondary rate limit'inin (100 eşzamanlı istek) çok altında


@dataclass
class RepoCandidate:
    repo: str  # owner/name
    url: str
    group: str
    description: str
    topics: list[str]
    stars: int
    created_at: str
    license: str | None
    fork: bool = False
    archived: bool = False
    hn_points: int | None = None
    velocity: int | None = None  # penceredeki yeni star sayısı
    readme: str = ""
    eliminated_reason: str | None = None

    @classmethod
    def from_api(cls, r: dict[str, Any], group: str) -> RepoCandidate:
        return cls(
            repo=r["full_name"],
            url=r["html_url"],
            group=group,
            description=r.get("description") or "",
            topics=r.get("topics") or [],
            stars=r["stargazers_count"],
            created_at=r["created_at"],
            license=(r.get("license") or {}).get("spdx_id"),
            fork=r.get("fork", False),
            archived=r.get("archived", False),
        )

    def stars_per_day(self, day: date) -> float:
        age = (day - datetime.fromisoformat(self.created_at).date()).days
        return self.stars / max(age, 1)


@dataclass
class DiscoveryResult:
    candidates: list[RepoCandidate] = field(default_factory=list)  # elenenler dahil
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def shortlist(self) -> list[RepoCandidate]:
        return [c for c in self.candidates if c.eliminated_reason is None]

    def to_dict(self) -> dict[str, Any]:
        return {
            "errors": self.errors,
            "shortlist": [asdict(c) for c in self.shortlist],
            "eliminated": [asdict(c) for c in self.candidates if c.eliminated_reason],
        }


def build_query(spec: dict[str, Any], day: date) -> str:
    """Config'teki göreli gün alanlarını created:/pushed: qualifier'larına çevirir."""

    def ago(key: str) -> str:
        return (day - timedelta(days=spec[key])).isoformat()

    parts = [spec["q"]]
    if "created_within_days" in spec:
        until = ago("created_before_days") if "created_before_days" in spec else "*"
        parts.append(f"created:{ago('created_within_days')}..{until}")
    if "pushed_within_days" in spec:
        parts.append(f"pushed:>={ago('pushed_within_days')}")
    return " ".join(parts)


def fetch_show_hn(http: httpx.Client, cfg: dict[str, Any], day: date) -> dict[str, int]:
    """Show HN'deki GitHub repo'ları: owner/name -> puan."""
    since = datetime.combine(day - timedelta(days=cfg["window_days"]), time(), UTC)
    resp = http.get(
        HN_URL,
        params={
            "tags": "show_hn",
            "numericFilters": f"points>={cfg['min_points']},created_at_i>={int(since.timestamp())}",
            "hitsPerPage": 100,
        },
    )
    resp.raise_for_status()
    repos: dict[str, int] = {}
    for hit in resp.json()["hits"]:
        if repo := repo_from_url(hit.get("url")):
            repos[repo] = max(repos.get(repo, 0), hit.get("points") or 0)
    return repos


def _parallel(
    keys: Iterable[str], fn: Callable[[str], Any], label: str, errors: dict[str, str]
) -> dict[str, Any]:
    """`fn`i eşzamanlı çalıştırır. Hata veren key `errors`a yazılır ve sonuçta yer almaz;
    rate limit dolduysa henüz başlamamış call'lar yapılmaz."""
    keys = list(keys)
    limited = False

    def run(key: str) -> tuple[str, Any, str | None]:
        nonlocal limited
        if limited:
            return key, None, "rate limit nedeniyle atlandı"
        try:
            return key, fn(key), None
        except RateLimitError as e:
            limited = True
            return key, None, str(e)
        except Exception as e:  # tek repo'nun hatası diğerlerini durdurmamalı
            return key, None, f"{type(e).__name__}: {e}"

    results = {}
    with ThreadPoolExecutor(WORKERS) as pool:
        for key, value, error in pool.map(run, keys):
            if error is None:
                results[key] = value
            else:
                errors[f"{label}:{key}"] = error
    return results


# Sahte yazılım dalgası: tanınmış ürün adları (Navicat, DBeaver, Cinema 4D...), satın alınmış
# star ve arama için üretilmiş topic'ler ("beginner-x", "x-tutorial", "x-windows-11").
_SEO_TOPIC_RE = re.compile(
    r"^(?:beginner|install)-|-(?:basics|beginners|course|demo|tutorial|windows-11|20\d\d)$"
)
SEO_TOPIC_LIMIT = 2


def is_topic_spam(topics: list[str]) -> bool:
    return sum(bool(_SEO_TOPIC_RE.search(t)) for t in topics) >= SEO_TOPIC_LIMIT


def _exclude_pattern(keywords: list[str]) -> re.Pattern[str] | None:
    if not keywords:
        return None
    # '_' de kelime sınırı sayılır (repo adlarında ayraç)
    words = "|".join(re.escape(k.lower()) for k in keywords)
    return re.compile(rf"(?<![^\W_])(?:{words})(?![^\W_])")


def _cheap_elimination(
    c: RepoCandidate, shown: Callable[[str], bool], exclude: re.Pattern[str] | None
) -> str | None:
    if shown(c.repo):
        return "daha önce gösterildi"
    if c.fork:
        return "fork"
    if c.archived:
        return "arşivlenmiş"
    if not c.license:
        return "lisans yok"
    if is_topic_spam(c.topics):
        return "topic spam'i"
    text = " ".join([c.repo, c.description, *c.topics]).lower()
    if exclude and (m := exclude.search(text)):
        return f"exclude keyword: {m[0]}"
    return None


def collect_candidates(
    gh: GitHubClient,
    hn: httpx.Client,
    cfg: dict[str, Any],
    day: date,
    shown: Callable[[str], bool],
) -> DiscoveryResult:
    """Aday repo'ları toplar, eler ve README'leriyle birlikte kısa listeyi döndürür."""
    result = DiscoveryResult()
    errors = result.errors
    hn_cfg = cfg.get("show_hn")

    # 1. Fetch. Repo'yu ilk gören grup alır (config sırası).
    pool: dict[str, RepoCandidate] = {}
    queries = [(g["id"], build_query(spec, day)) for g in cfg["groups"] for spec in g["queries"]]
    found = _parallel(dict.fromkeys(q for _, q in queries), gh.search, "search", errors)
    if queries and not found:
        raise RuntimeError(f"GitHub Search sorgularının hepsi başarısız: {errors}")
    for group, q in queries:
        for r in found.get(q, []):
            pool.setdefault(r["full_name"].lower(), RepoCandidate.from_api(r, group))
    if hn_cfg:
        try:
            points = fetch_show_hn(hn, hn_cfg, day)
        except Exception as e:  # HN yan kaynak; GitHub adaylarıyla devam edilir
            errors["show_hn"] = f"{type(e).__name__}: {e}"
            points = {}
        missing = [r for r in points if r.lower() not in pool]
        canonical = {}  # adı değişen repo'larda HN linki eski adı taşır
        for name, r in _parallel(missing, gh.repo, "repo", errors).items():
            canonical[name] = r["full_name"]
            pool.setdefault(r["full_name"].lower(), RepoCandidate.from_api(r, hn_cfg["group"]))
        for name, p in points.items():
            if c := pool.get(canonical.get(name, name).lower()):
                c.hn_points = max(c.hn_points or 0, p)
    result.candidates = list(pool.values())

    # 2. Ucuz eleme
    exclude = _exclude_pattern(cfg.get("exclude_keywords", []))
    for c in result.candidates:
        c.eliminated_reason = _cheap_elimination(c, shown, exclude)

    # 3. Velocity. History call'u repo başına bir istek: grup başına stars/yaş sırasıyla sınırlı.
    settings = {g["id"]: g for g in cfg["groups"]}
    if hn_cfg:
        settings.setdefault(hn_cfg["group"], hn_cfg)
    window = cfg["velocity_window_days"]
    for group in settings:
        ranked = sorted(
            (c for c in result.shortlist if c.group == group),
            key=lambda c: c.stars_per_day(day),
            reverse=True,
        )
        for c in ranked[cfg["max_history_per_group"] :]:
            c.eliminated_reason = "history limiti"
    weeks = window // 7 + 2  # pencere hafta ortasında başlayabilir
    velocities = _parallel(
        [c.repo for c in result.shortlist],
        lambda repo: stars_in_window(gh.star_history(repo, weeks), day, window),
        "history",
        errors,
    )
    for c in result.shortlist:
        c.velocity = velocities.get(c.repo)
        minimum = settings[c.group].get("min_velocity", cfg["min_velocity"])
        if c.velocity is None:
            c.eliminated_reason = "velocity okunamadı"
        elif c.velocity < minimum:
            c.eliminated_reason = f"velocity < {minimum}"

    # 4. Grup kotası
    for group in settings:
        ranked = sorted(
            (c for c in result.shortlist if c.group == group),
            key=lambda c: c.velocity or 0,
            reverse=True,
        )
        for c in ranked[cfg["shortlist_per_group"] :]:
            c.eliminated_reason = "grup kotası"

    # 5. README. Okunamazsa repo açıklamasıyla listede kalır.
    readmes = _parallel([c.repo for c in result.shortlist], gh.readme, "readme", errors)
    for c in result.shortlist:
        c.readme = clean_readme(readmes.get(c.repo, ""), cfg["readme_chars"])

    log.info(
        "discovery: %d aday, %d kısa listede, %d hata",
        len(result.candidates),
        len(result.shortlist),
        len(errors),
    )
    return result


def run_collect(
    q: Queries, cfg: dict[str, Any], day: date, github_token: str | None
) -> DiscoveryResult:
    """`collect_candidates`i gerçek client'larla çalıştırır."""
    if not github_token:
        log.warning("github_token tanımlı değil: GitHub limiti saatte 60 istek, yetmeyebilir")
    with (
        GitHubClient(github_token) as gh,
        httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}) as hn,
    ):
        return collect_candidates(gh, hn, cfg, day, q.was_repo_shown)


def weekly_tools(q: Queries, day: str) -> list[BulletinItem]:
    """Cuma bülteni için 2-3 araç seçer."""
    # TODO (Faz 2-3): run_collect kısa listesi → tek LLM call → seçim (kod)
    log.info("discovery.weekly_tools henüz implemente edilmedi")
    return []
