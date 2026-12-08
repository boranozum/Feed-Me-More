"""LLM ranking: makaleleri olaylara cluster'lar ve rubric boyutlarına göre puanlar (tek call)."""

from __future__ import annotations

import json
from typing import Any

from feedmemore.llm import LLMClient
from feedmemore.models import Article, ScoredEvent

SYSTEM = """Sen bir teknoloji bülteni editörüsün. Görevin aday makaleleri olaylara gruplamak ve \
her olayı aşağıdaki rubric'e göre puanlamak. Toplam puanı HESAPLAMA; yalnızca boyutları ve \
tag'leri üret. Yalnızca geçerli JSON döndür.

## Puan boyutları (0-3)
- sektorel_etki: 0 etkisi yok · 1 niş topluluk · 2 bir alt sektör (ör. tüm backend \
geliştiriciler) · 3 sektör geneli, haftalarca konuşulur
- kisisel_etki: aşağıdaki PROFİLE göre. 0 ilgisiz · 1 dolaylı · 2 kullanılan araç / ilgi \
alanı · 3 doğrudan bir işi ya da kararı değiştirir. Profilin "İlgi" kısmı en fazla 2 verebilir.
- yenilik: 0 tekrar ya da yorum · 1 bilinen şeyde küçük güncelleme · 2 anlamlı yeni bilgi · \
3 ilk kez duyulan gelişme
- somutluk: 0 söylenti/spekülasyon · 1 niyet, plan, roadmap · 2 detayı ve tarihi belli \
duyuru · 3 çıkmış, yayımlanmış, rakamı açıklanmış

## Tag'ler
- hype (bool): söylem abartılı mı. Puanı düşürmez.
- alt_konu: YALNIZCA verilen kategori id'lerinden biri. Vulnerability/breach her zaman `security`.
- devam_eden_hikaye: olay SON STORY'LERDEN birinin devamıysa onun id'si, değilse null.
- yeni_gelisme (bool|null): devam eden story'de somut yeni gelişme var mı \
(yeni görüş/yorum sayılmaz).
- en_iyi_kaynak: olayı en sakin ve en somut anlatan makalenin id'si; yalnızca role=text olanlar.
- gerekce: tek satır, Türkçe. İngilizce teknik terimleri çevirme.

## Kurallar
- Aynı olayı anlatan makaleleri tek olayda topla (makale_idleri).
- Konu kapsamı dışındaki içerikleri (ürün review'u, deal/indirim, listicle) hiç döndürme.
"""

OUTPUT_SCHEMA = """{
  "olaylar": [
    {
      "makale_idleri": ["a12", "a31"],
      "baslik": "Kısa olay başlığı (Türkçe)",
      "sektorel_etki": 0, "kisisel_etki": 0, "yenilik": 0, "somutluk": 0,
      "hype": false,
      "alt_konu": "ai_llm",
      "devam_eden_hikaye": null,
      "yeni_gelisme": null,
      "en_iyi_kaynak": "a31",
      "gerekce": "Tek satır gerekçe"
    }
  ]
}"""


def build_user_prompt(
    articles: list[Article],
    profile: str,
    taxonomy: dict[str, Any],
    recent_stories: list[dict],
) -> str:
    categories = [{"id": c["id"], "kapsam": c.get("description", "")} for c in taxonomy["core"]] + [
        {"id": e, "kapsam": "edge: yalnızca sektör geneli büyük haberler"} for e in taxonomy["edge"]
    ]
    candidates = [
        {
            "id": a.id,
            "source": a.source_id,
            "role": a.role,
            "baslik": a.title,
            "aciklama": a.description,
            **({"community_score": a.community_score} if a.community_score else {}),
        }
        for a in articles
    ]
    return "\n\n".join(
        [
            "## PROFİL\n" + profile.strip(),
            "## KATEGORİLER\n" + json.dumps(categories, ensure_ascii=False),
            "## SON STORY'LER\n" + json.dumps(recent_stories, ensure_ascii=False),
            "## ADAYLAR\n" + json.dumps(candidates, ensure_ascii=False),
            "## ÇIKTI ŞEMASI\n" + OUTPUT_SCHEMA,
        ]
    )


def rank(
    llm: LLMClient,
    articles: list[Article],
    profile: str,
    taxonomy: dict[str, Any],
    recent_stories: list[dict],
) -> tuple[list[ScoredEvent], Any]:
    raw = llm.complete_json(
        SYSTEM, build_user_prompt(articles, profile, taxonomy, recent_stories), 8192
    )
    events = []
    for d in raw.get("olaylar", []):
        try:
            events.append(ScoredEvent.from_llm(d))
        except (KeyError, TypeError, ValueError):
            continue  # bozuk kaydı atla; ham çıktı arşivde duruyor
    return events, raw
