"""LLM summarization: "ne oldu / neden önemli" (tek call). Son güvenlik ağı: ikna edici bir
"neden önemli" yazılamıyorsa model haberi `drop` eder."""

from __future__ import annotations

import json
import logging

from feedmemore.llm import LLMClient
from feedmemore.models import BulletinItem, ScoredEvent

log = logging.getLogger(__name__)

SYSTEM = """Sen kısa ve akılda kalıcı bir sabah teknoloji bülteni yazıyorsun. Okur meşgul bir \
backend team lead. Her haber için Türkçe yaz:
- ne_oldu: 1-2 cümle, somut (kim, ne, rakam/tarih varsa).
- neden_onemli: 1 cümle. hype=true ise şüpheci ol: "neden herkes konuşuyor, gerçekte elde ne var".
İngilizce teknik terimleri Türkçeye çevirme (ör. "breaking change", "inference", "container").
Abartı sıfatları kullanma. İkna edici bir "neden_onemli" yazamıyorsan o haber için \
"drop": true döndür ve "drop_nedeni" alanına tek cümleyle nedenini yaz (ör. metin yetersiz, \
okur için önemsiz, tekrar). Yalnızca geçerli JSON döndür:
{"haberler": [{"id": "e1", "drop": false, "ne_oldu": "...", "neden_onemli": "..."}, \
{"id": "e2", "drop": true, "drop_nedeni": "..."}]}"""


def summarize(
    llm: LLMClient,
    events: list[ScoredEvent],
    texts: dict[str, str],  # event key -> full text (ya da description)
    urls: dict[str, str],
) -> tuple[list[BulletinItem], object]:
    payload = [
        {
            "id": key,
            "baslik": e.title,
            "hype": e.hype,
            "metin": texts.get(key, ""),
        }
        for key, e in _keyed(events)
    ]
    raw = llm.complete_json(SYSTEM, json.dumps(payload, ensure_ascii=False), 4096)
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
