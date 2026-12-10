"""LLM summarization: "ne oldu / neden önemli" (tek call).

Haberin okur için önemli olup olmadığına ranking + scoring karar verir; bu adım o kararı
yeniden sorgulamaz. Model bir haberi yalnızca kalite nedeniyle `drop` edebilir (metin
yetersiz, metin başlıkla uyuşmuyor, aynı olayın tekrarı)."""

from __future__ import annotations

import json
import logging

from feedmemore.llm import LLMClient
from feedmemore.models import BulletinItem, ScoredEvent

log = logging.getLogger(__name__)

# kisisel_etki bu değer ve üstündeyse "neden önemli" okurun stack'ine bağlanır, altındaysa
# sektörel açıdan yazılır. Kararı model değil kod verir (Haiku sayısal eşiği tutarlı uygulamıyor).
OKUR_ODAK_MIN_KISISEL_ETKI = 2

SYSTEM = """Sen kısa ve akılda kalıcı bir sabah teknoloji bülteni yazıyorsun. Haberler bir \
önceki adımda okurun profiline göre seçildi ve puanlandı: hangi haberin bültene gireceği \
kararı VERİLDİ, sen yalnızca yazıyorsun.

## Her haber için (Türkçe)
- ne_oldu: 1-2 cümle, somut: kim, ne yaptı, sürüm/rakam/tarih varsa onlar.
- neden_onemli: 1 cümle. Açısını haberin "odak" alanı belirler:
  - odak="okur": haber okurun işine doğrudan dokunuyor ve yanında "okur_profili" var. \
Profildeki ilgili aracı ya da stack bileşenini adıyla an ve metne göre onda neyin \
değiştiğini söyle. Profil yalnızca HANGİ aracın etkilendiğini söylemek için kullanılır; \
metinde karşılığı olmayan bir faydayı okurun iş akışına bağlama (ör. bir bug fix \
release'ini "PR review sürecini iyileştirir" diye sunma). "secim_gerekcesi" bağlantının \
ipucunu verir; onu okura tekrar etme ("ilgine uygun", "profiline uyuyor" gibi seçim \
açıklaması yazma).
  - odak="sektor": haber sektör geneli için önemli. Sektörde neyi değiştirdiğini anlat. \
Okura hitap etme, okurun ne kullandığını varsayma; "eğer ... kullanıyorsan" gibi koşullu \
kişiselleştirme yapma. Başka bir haberin "okur_profili"ni bu habere taşıma.
  - hype=true ise şüpheci ol: neden herkes konuşuyor, gerçekte elde ne var.
  - Tavsiye verme: "kontrol etmeli", "güncellemelisin", "sabitlemelidir" gibi ne \
yapılması gerektiğini söyleyen cümleler kurma. Haberin neyi değiştirdiğini söyle; \
yapılacak adım ancak metinde açıkça yazıyorsa (ör. vendor'ın yayımladığı yama) aktarılabilir.
  - Her habere uyacak genel cümleler kurma ("altyapıyı güncellemek gerekiyor", "geliştiriciler \
için önemli" gibi). Cümle yalnızca bu habere ait olmalı.

## Doğruluk
- Yalnızca "metin" alanındaki bilgiyi kullan. Metinde olmayan rakam, tarih, sürüm ya da \
isim ekleme. Metinde yazmayan özellik ya da sonuç da çıkarsama (ör. metin söylemiyorsa \
"internet bağlantısı olmadan çalışır" deme).
- Metinde yıl geçmiyorsa yıl yazma ("Aralık ayında" yeterli). Haberler BUGÜN'e yakın \
tarihli; kendi bilgindeki yılları varsayma.
- Teknolojiyi metindeki gibi adlandır; genelleme yapma (ör. bir speech-to-text modeline \
"LLM" deme).
- İngilizce teknik terimleri Türkçeye çevirme (ör. "breaking change", "inference", \
"container").
- Abartı sıfatları kullanma.

## Drop (yalnızca kalite nedeniyle)
Bir haberi şu üç durumdan biri varsa "drop": true ile düşür, başka hiçbir nedenle düşürme:
- metin_yetersiz: metin somut bir ne_oldu yazmaya yetmiyor (yalnızca başlık, tek cümle, \
içerik yok).
- metin_uyusmuyor: metin başlıktaki olayı anlatmıyor (paywall, cookie sayfası, başka bir \
makale).
- tekrar: aynı olay bu listede başka bir id ile zaten var.
"Okur için önemsiz", "stratejik değeri yok", "çok teknik" drop nedeni DEĞİLDİR.
"drop_nedeni" şu formatta olsun: "<kod>: <tek cümle açıklama>".

Yalnızca geçerli JSON döndür:
{"haberler": [{"id": "e1", "drop": false, "ne_oldu": "...", "neden_onemli": "..."}, \
{"id": "e2", "drop": true, "drop_nedeni": "metin_yetersiz: ..."}]}"""


def build_user_prompt(
    events: list[ScoredEvent], texts: dict[str, str], profile: str, today: str
) -> str:
    haberler = [
        {
            "id": key,
            "baslik": e.title,
            "alt_konu": e.alt_konu,
            "hype": e.hype,
            "metin": texts.get(key, ""),
            # Profil ve ranking gerekçesi yalnızca okur odaklı haberlere eklenir. Global profil
            # verildiğinde Haiku sektör haberlerini de "eğer X kullanıyorsan" diye
            # kişiselleştiriyor; sektör haberinin gerekçesi de profile atıf yapabiliyor
            # ("profil stack'inde yok").
            **(
                {
                    "odak": "okur",
                    "okur_profili": profile.strip(),
                    "secim_gerekcesi": e.gerekce,
                }
                if e.kisisel_etki >= OKUR_ODAK_MIN_KISISEL_ETKI
                else {"odak": "sektor"}
            ),
        }
        for key, e in _keyed(events)
    ]
    return "\n\n".join(
        [
            "## BUGÜN\n" + today,
            "## HABERLER\n" + json.dumps(haberler, ensure_ascii=False, indent=1),
        ]
    )


def summarize(
    llm: LLMClient,
    events: list[ScoredEvent],
    texts: dict[str, str],  # event key -> full text (ya da description)
    urls: dict[str, str],
    profile: str,
    today: str,  # YYYY-MM-DD; modelin yıl uydurmaması için bağlam
) -> tuple[list[BulletinItem], object]:
    raw = llm.complete_json(SYSTEM, build_user_prompt(events, texts, profile, today), 4096)
    by_key = dict(_keyed(events))
    items = []
    for h in raw.get("haberler", []):
        e = by_key.get(h.get("id"))
        if e is None:
            continue
        if h.get("drop"):
            log.info("drop: %s (%s)", e.title, h.get("drop_nedeni") or "neden belirtilmedi")
            continue
        items.append(
            BulletinItem(
                title=e.title,
                url=urls[h["id"]],
                ne_oldu=h.get("ne_oldu", "").strip(),
                neden_onemli=h.get("neden_onemli", "").strip(),
                hype=e.hype,
                alt_konu=e.alt_konu,
            )
        )
    return items, raw


def _keyed(events: list[ScoredEvent]) -> list[tuple[str, ScoredEvent]]:
    return [(f"e{i}", e) for i, e in enumerate(events, start=1)]
