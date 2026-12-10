"""Discovery lane — "Haftanın araçları" (skill'ler, MCP server'lar, agent araçları).

Tasarım: claude/mimari.md → Discovery lane.
- Günlük (LLM'siz): GitHub Search API, MCP Registry ve HN Show HN'den adaylar + star snapshot'ları
- Haftalık (Cuma): 7 günlük star velocity threshold'u → tek LLM call → en iyi 2-3 araç

Bu modül iskelet aşamasında: veri modeli (star_snapshots, shown_repos) hazır,
fetch ve haftalık ranking henüz implemente edilmedi.
"""

from __future__ import annotations

import logging

from feedmemore.models import BulletinItem
from feedmemore.store.db import Queries

log = logging.getLogger(__name__)


def collect_daily(q: Queries, day: str, github_token: str | None) -> int:
    """Aday repo'ları toplar ve star snapshot'larını yazar. Dönen değer: snapshot sayısı."""
    # TODO: GitHub Search API sorguları (topic/keyword + created/stars qualifier'ları)
    # TODO: MCP Registry GET /v0.1/servers?updated_since=...
    # TODO: HN Algolia tags=show_hn + points threshold
    log.info("discovery.collect_daily henüz implemente edilmedi")
    return 0


def weekly_tools(q: Queries, day: str) -> list[BulletinItem]:
    """Cuma bülteni için 2-3 araç seçer."""
    # TODO: q.star_delta(...) ile velocity threshold'u, ardından tek LLM call
    log.info("discovery.weekly_tools henüz implemente edilmedi")
    return []
