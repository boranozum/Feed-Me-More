"""LLM ranking: makaleleri olaylara cluster'lar ve rubric boyutlarına göre puanlar (tek call)."""

from __future__ import annotations

import json
import logging
from typing import Any

from feedmemore.llm import LLMClient
from feedmemore.models import Article, ScoredEvent

log = logging.getLogger(__name__)

SYSTEM = """Sen bir teknoloji bülteni editörüsün. Görevin aday makaleleri olaylara gruplamak ve \
her olayı aşağıdaki rubric'e göre puanlamak. Toplam puanı HESAPLAMA; yalnızca boyutları ve \
tag'leri üret. Yalnızca geçerli JSON döndür.

## Puan boyutları (0-3)
- sektorel_etki: haberden KİM etkileniyor? Etkilenen kitleye göre ver, haberin ne kadar \
konuşulduğuna göre değil.
  - 3: sektör geneli; çoğu yazılım şirketi ya da geliştirici etkilenir. Ör. milyonlarca \
internet'e açık sunucuyu etkileyen zero-click açık (IIS, OpenSSL ölçeği), büyük bir cloud \
provider'ın bölge çapında kesintisi, büyük bir AI lab'inin amiral gemisi model sürümü.
  - 2: bütün bir alt sektör; ör. tüm Python geliştiricileri, tüm PostgreSQL kullanıcıları, \
tüm Kubernetes operatörleri. Ör. CPython ya da büyük bir framework'te breaking change, \
yaygın bir runtime/kütüphanede açık, büyük bir cloud provider'da fiyat değişikliği.
  - 1: tek bir ürünün kullanıcıları ya da niş bir topluluk. Yaygın kurumsal ürünlerdeki \
açıklar da buraya girer (ör. Ivanti, Apereo CAS, SAP, belirli bir WordPress eklenti \
ailesi), sektör geneline yayılmadıkça.
  - 0: kayda değer etkisi yok.
- kisisel_etki: aşağıdaki PROFİLE göre, şu sırayla karar ver:
  1. Haber profildeki Stack'ten bir bileşeni (dil, framework, veritabanı, kütüphane, deploy \
ya da geliştirme aracı) adıyla ilgilendiriyor mu? Evet ve haber security vulnerability, \
breaking change, lisans değişikliği ya da EOL ise -> 3. Evet ve başka türlü bir değişiklikse \
(yeni sürüm, özellik) -> 2.
  2. Değilse, profilin "İlgi" kısmındaki bir konuyla pratik ve kullanılabilir bir gelişme \
olarak eşleşiyor mu? -> 2 (İlgi en fazla 2 verir).
  3. Değilse, Stack'teki bir bileşenin komşusu mu (aynı kategoride ama kullanılmayan \
teknoloji: başka bir veritabanı, başka bir Linux dağıtımı, başka bir CI aracı)? -> 1.
  4. Hiçbiri değilse -> 0. Genel AI söylemi, regülasyon çağrısı ya da şirket haberi \
profilde karşılığı yoksa 0'dır.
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
- profil_eslesme: kisisel_etki 2 ya da 3 ise PROFİL'de geçen eşleşen terim, PROFİL'deki \
yazımıyla (ör. "Django", "Celery", "Claude Code", "home lab"). kisisel_etki 0 ya da 1 ise null.
- gerekce: tek satır, Türkçe. İngilizce teknik terimleri çevirme.

## Kurallar
- Aynı olayı anlatan makaleleri tek olayda topla (makale_idleri). Her makale en fazla bir \
olayda yer alır; yalnızca ADAYLAR'daki id'leri kullan.
- Konu kapsamı dışındaki içerikleri (ürün review'u, deal/indirim, listicle) hiç döndürme.

## Kalibrasyon örnekleri (sektorel, kisisel, yenilik, somutluk · profil_eslesme)
- "Django 6.1.2: SQL injection açığı için güvenlik yaması" -> 2, 3, 3, 3 · "Django"
- "Celery 6.0 çıktı, Python 3.10 desteği kaldırıldı" -> 1, 3, 2, 3 · "Celery"
- "Ivanti EPMM'de kimlik doğrulamasız RCE, aktif olarak istismar ediliyor" -> 1, 0, 2, 3 · null
- "Homepage 2.0: self-hosted servisler için yeni dashboard sürümü" -> 0, 2, 2, 3 · "self-hosting"
- "MySQL 9.5 yayımlandı" -> 1, 1, 2, 3 · null
- "Bir AI CEO'su AGI'nin iki yıl içinde geleceğini söyledi" -> 1, 0, 0, 0 · null (hype: true)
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
      "profil_eslesme": null,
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


def sanitize_clusters(events: list[ScoredEvent], known_ids: set[str]) -> list[str]:
    """Modelin clustering hatalarını düzeltir, yapılan düzeltmeleri döner.

    - Bilinmeyen article id'leri ve bir olay içindeki tekrarlar atılır.
    - Bir makale birden fazla olayda geçiyorsa yalnızca en küçük olayda kalır (en spesifik
      cluster; model yanlış makaleyi genelde büyük cluster'lara ekliyor). Eşitlikte ilk olay.
    - Makalesi kalmayan olay listeden çıkar. best_source artık olayda değilse None olur.
    """
    ihlaller: list[str] = []
    for e in events:
        seen: list[str] = []
        for aid in e.article_ids:
            if aid not in known_ids:
                ihlaller.append(f"bilinmeyen id {aid}: {e.title}")
            elif aid in seen:
                ihlaller.append(f"tekrar id {aid}: {e.title}")
            else:
                seen.append(aid)
        e.article_ids = seen

    owner: dict[str, ScoredEvent] = {}
    for e in sorted(events, key=lambda e: len(e.article_ids)):  # stable: eşitlikte ilk olay
        for aid in e.article_ids:
            owner.setdefault(aid, e)
    for e in events:
        kept = [aid for aid in e.article_ids if owner[aid] is e]
        for aid in e.article_ids:
            if owner[aid] is not e:
                ihlaller.append(f"çoklu olay {aid}: '{e.title}' yerine '{owner[aid].title}'")
        e.article_ids = kept
        if e.best_source not in kept:
            e.best_source = None

    events[:] = [e for e in events if e.article_ids]
    return ihlaller


# Atlanan adaylar içinde bu community_score ve üstü log'a başlığıyla yazılır.
ATLANAN_LOG_MIN_SCORE = 500


def omitted_candidates(events: list[ScoredEvent], articles: list[Article]) -> list[dict]:
    """Modelin hiçbir olaya koymadığı adaylar, community_score'a göre azalan.

    Konu dışı içeriği atlamak modelin görevi; ama puanlanmayan aday ranking.json'da da
    görünmediği için yanlış atlamalar başka türlü fark edilmiyor.
    """
    used = {aid for e in events for aid in e.article_ids}
    omitted = [a for a in articles if a.id not in used]
    omitted.sort(key=lambda a: -(a.community_score or 0))
    return [
        {
            "id": a.id,
            "source": a.source_id,
            "baslik": a.title,
            "url": a.url,
            "community_score": a.community_score,
        }
        for a in omitted
    ]


def popular_omitted(omitted: list[dict], cfg: dict[str, Any] | None) -> list[dict]:
    """Bültenin "HN'de çok konuşulanlar" bölümü: atlananların en popülerleri (LLM yok)."""
    if not cfg:
        return []
    popular = [a for a in omitted if (a["community_score"] or 0) >= cfg["min_score"]]
    return popular[: cfg["max_items"]]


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
    # profil_eslesme profilde geçmiyorsa uydurmadır; boş say (kisisel_etki cap'i scoring'de).
    profile_lc = profile.lower()
    for e in events:
        if e.profil_eslesme and e.profil_eslesme.strip().lower() not in profile_lc:
            e.profil_eslesme = None
    ihlaller = sanitize_clusters(events, {a.id for a in articles})
    if ihlaller:
        log.warning("ranking clustering ihlali: %d (ranking_raw.json/_dogrulama)", len(ihlaller))
    atlanan = omitted_candidates(events, articles)
    populer = [a for a in atlanan if (a["community_score"] or 0) >= ATLANAN_LOG_MIN_SCORE]
    log.info(
        "ranking: %d/%d aday hiçbir olaya alınmadı; community_score >= %d olanlar: %s",
        len(atlanan),
        len(articles),
        ATLANAN_LOG_MIN_SCORE,
        "; ".join(f"{a['community_score']} {a['baslik']}" for a in populer) or "-",
    )
    raw["_dogrulama"] = {"ihlaller": ihlaller, "atlanan": atlanan}
    return events, raw
