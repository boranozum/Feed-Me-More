"""Rubric'in kod tarafı: gündem, toplam score, eleme kuralları ve bülten seçimi.

Model yalnızca boyut score'larını ve tag'leri üretir; toplamı burada hesaplarız.
Weight'ler ve threshold'lar config/scoring.yaml'dadır (rubric: docs/siralama-rubrigi.md).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from feedmemore.models import Article, ScoredEvent


def source_count(event: ScoredEvent, articles: dict[str, Article], sources: dict[str, dict]) -> int:
    """Olayı yazan bağımsız yayın sayısı.

    Aggregator'lar (HN gibi, `counts_for_gundem: false`) sayılmaz; aynı sahibin
    yayınları (`owner`) tek source sayılır.
    """
    owners = set()
    for aid in event.article_ids:
        art = articles.get(aid)
        if art is None:
            continue
        src = sources.get(art.source_id, {})
        if src.get("counts_for_gundem", True) is False:
            continue
        owners.add(src.get("owner", art.source_id))
    return len(owners)


def gundem_score(count: int, buckets: list[dict[str, int]]) -> int:
    for b in sorted(buckets, key=lambda b: b["min_sources"], reverse=True):
        if count >= b["min_sources"]:
            return b["value"]
    return 0


def total_score(event: ScoredEvent, cfg: dict[str, Any]) -> float:
    w = cfg["weights"]
    s, k = event.sektorel_etki, event.kisisel_etki
    etki = max(s, k) + cfg.get("etki_min_bonus", 0.25) * min(s, k)
    return (
        w["etki"] * etki
        + w["yenilik"] * event.yenilik
        + w["somutluk"] * event.somutluk
        + event.gundem
    )


def elimination_reason(event: ScoredEvent, edge_ids: set[str], known_ids: set[str]) -> str | None:
    if event.alt_konu not in known_ids:
        return f"bilinmeyen alt_konu: {event.alt_konu}"
    if event.devam_eden_hikaye and not event.yeni_gelisme:
        return "devam eden story, yeni gelişme yok"
    if event.somutluk == 0 and event.gundem == 0:
        return "somutluk 0 ve gündem 0"
    if event.alt_konu in edge_ids and event.sektorel_etki < 3:
        return "edge kategori, sektörel etki 3 değil"
    return None


def score_and_select(
    events: list[ScoredEvent],
    articles: dict[str, Article],
    sources: dict[str, dict],
    cfg: dict[str, Any],
    edge_ids: set[str],
    known_ids: set[str],
) -> tuple[list[ScoredEvent], list[ScoredEvent]]:
    """(seçilenler, tüm olaylar) döner. Tüm olaylar run arşivi ve tuning için saklanır."""
    cap = cfg.get("kisisel_etki_eslesmesiz_max")
    for e in events:
        if cap is not None and not e.profil_eslesme and e.kisisel_etki > cap:
            e.kisisel_etki = cap  # profilde dayanağı gösterilmeyen yüksek kişisel etki
        e.source_count = source_count(e, articles, sources)
        e.gundem = gundem_score(e.source_count, cfg["gundem_buckets"])
        e.total = round(total_score(e, cfg), 2)
        e.eliminated_reason = elimination_reason(e, edge_ids, known_ids)

    candidates = sorted(
        (e for e in events if e.eliminated_reason is None), key=lambda e: e.total, reverse=True
    )

    selected: list[ScoredEvent] = []
    per_category: dict[str, int] = defaultdict(int)
    hype_count = 0
    quota = cfg["per_category_quota"]
    quota_overrides = cfg.get("category_quota_overrides") or {}
    hype_quota = cfg.get("hype_quota")  # None = kota yok

    for e in candidates:
        if len(selected) >= cfg["max_items"]:
            e.eliminated_reason = "max_items doldu"
            continue
        if e.total < cfg["threshold"]:
            e.eliminated_reason = "threshold altı"
            continue
        if per_category[e.alt_konu] >= quota_overrides.get(e.alt_konu, quota):
            e.eliminated_reason = "alt_konu kotası dolu"
            continue
        if e.hype and hype_quota is not None and hype_count >= hype_quota:
            e.eliminated_reason = "hype kotası dolu"
            continue
        selected.append(e)
        per_category[e.alt_konu] += 1
        hype_count += int(e.hype)

    return selected, events
