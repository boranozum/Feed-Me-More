"""Pipeline boyunca taşınan veri tipleri."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Article:
    """Fetch adımından gelen tek bir içerik."""

    id: str  # pipeline içinde kısa id: a1, a2, ...
    source_id: str
    title: str
    url: str
    description: str = ""
    published_at: datetime | None = None
    role: str = "text"  # text | signal
    community_score: int | None = None  # ör. HN puanı; source sayısına girmez

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["published_at"] = self.published_at.isoformat() if self.published_at else None
        return d


@dataclass
class ScoredEvent:
    """LLM ranking çıktısındaki bir olay (cluster) + kodun hesapladığı alanlar."""

    article_ids: list[str]
    title: str
    sektorel_etki: int
    kisisel_etki: int
    yenilik: int
    somutluk: int
    hype: bool
    alt_konu: str
    best_source: str | None
    gerekce: str
    devam_eden_hikaye: str | None = None
    yeni_gelisme: bool | None = None
    profil_eslesme: str | None = None  # kisisel_etki >= 2'nin dayandığı profil terimi
    # Kod tarafından doldurulur
    source_count: int = 0
    gundem: int = 0
    total: float = 0.0
    eliminated_reason: str | None = None

    @classmethod
    def from_llm(cls, d: dict[str, Any]) -> ScoredEvent:
        return cls(
            article_ids=list(d["makale_idleri"]),
            title=d["baslik"],
            sektorel_etki=int(d["sektorel_etki"]),
            kisisel_etki=int(d["kisisel_etki"]),
            yenilik=int(d["yenilik"]),
            somutluk=int(d["somutluk"]),
            hype=bool(d.get("hype", False)),
            alt_konu=d["alt_konu"],
            best_source=d.get("en_iyi_kaynak"),
            gerekce=d.get("gerekce", ""),
            devam_eden_hikaye=d.get("devam_eden_hikaye"),
            yeni_gelisme=d.get("yeni_gelisme"),
            profil_eslesme=d.get("profil_eslesme") or None,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BulletinItem:
    """Summarization sonrası bültene giren haber."""

    title: str
    url: str
    ne_oldu: str
    neden_onemli: str
    hype: bool = False
    alt_konu: str = ""
    meta: str = ""  # araçlarda repo yaşı ve star sayısı


@dataclass
class Bulletin:
    date: str
    items: list[BulletinItem] = field(default_factory=list)
    tools: list[BulletinItem] = field(default_factory=list)  # Cuma: haftanın araçları
    popular: list[dict] = field(default_factory=list)  # HN'de çok konuşulan, puanlanmamış
