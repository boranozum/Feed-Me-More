"""Job'lar: `daily` (haber pipeline'ı) ve `healthcheck` (dead man's switch)."""

from __future__ import annotations

import html
import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from feedmemore import discovery, discovery_select
from feedmemore.config import AppConfig, Settings, load_secrets
from feedmemore.delivery.telegram import (
    TelegramClient,
    asset,
    render_preview_html,
    render_sections,
    split_messages,
)
from feedmemore.llm import BedrockClient, LLMClient
from feedmemore.models import Article, Bulletin, ScoredEvent
from feedmemore.pipeline.fulltext import fetch_fulltext
from feedmemore.pipeline.prefilter import normalize_url, prefilter
from feedmemore.pipeline.ranking import rank
from feedmemore.pipeline.scoring import score_and_select
from feedmemore.pipeline.summarize import summarize
from feedmemore.sources import USER_AGENT, fetch_all
from feedmemore.store import open_store

log = logging.getLogger(__name__)


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def _pick_text_article(event: ScoredEvent, articles: dict[str, Article]) -> Article | None:
    """Full-text için makale: modelin seçtiği en iyi kaynak (role=text ise), yoksa ilk text
    makale, o da yoksa ilk makale (signal)."""
    best = articles.get(event.best_source or "")
    if best and best.role == "text":
        return best
    for aid in event.article_ids:
        a = articles.get(aid)
        if a and a.role == "text":
            return a
    return articles.get(event.article_ids[0]) if event.article_ids else None


def run_daily(
    settings: Settings, now: datetime | None = None, llm: LLMClient | None = None
) -> dict:
    tz = ZoneInfo(settings.timezone)
    now = now or datetime.now(tz)
    day = now.date().isoformat()
    cfg = AppConfig(settings.config_dir)
    store = open_store(settings)
    secrets = load_secrets(settings)
    llm = llm or BedrockClient(settings.bedrock_model_id, settings.bedrock_region)
    sources_by_id = {s["id"]: s for s in cfg.sources}

    # Idempotency: scheduler/Lambda retry'ı bugünün bültenini ikinci kez göndermesin.
    # Dry run state'e yazmadığı için guard'a takılmaz; aynı gün tekrar tekrar çalışabilir.
    if not settings.dry_run:
        with store.session(write=False) as q:
            if q.run_status(day, "daily") == "success":
                log.info("%s bülteni zaten gönderilmiş, atlanıyor", day)
                return {"day": day, "skipped": True}

    # Dry run'da session commit/upload edilmez: sent URL'ler, story'ler ve run kaydı
    # state'e geçmez. Artifact'ler session'dan bağımsız yazılır.
    with store.session(write=not settings.dry_run) as q:
        fetched = fetch_all(cfg.sources)
        store.save_artifact(
            day, "fetch.json", _dump({"per_source": fetched.per_source, "errors": fetched.errors})
        )
        log.info(
            "fetch: %d makale, %d kaynak, hatalı kaynaklar: %s",
            len(fetched.articles),
            len(fetched.per_source),
            sorted(fetched.errors) or "yok",
        )

        # sent_urls normalize edilmiş URL tutar; ham URL'le sorgulamak (www., sondaki /, utm_)
        # eşleşmeyi kaçırır ve gönderilmiş haber ertesi gün yine aday olur.
        known = q.known_urls(normalize_url(a.url) for a in fetched.articles)
        candidates = prefilter(fetched.articles, cfg.sources, known, now)
        store.save_artifact(day, "candidates.json", _dump([a.to_dict() for a in candidates]))
        articles = {a.id: a for a in candidates}
        log.info("prefilter: %d aday (%d URL daha önce gönderilmiş)", len(candidates), len(known))

        selected: list[ScoredEvent] = []
        if candidates:
            events, raw_ranking = rank(
                llm, candidates, cfg.profile, cfg.taxonomy, q.recent_stories()
            )
            store.save_artifact(day, "ranking_raw.json", _dump(raw_ranking))
            selected, all_events = score_and_select(
                events, articles, sources_by_id, cfg.scoring, cfg.edge_ids, set(cfg.category_ids)
            )
            store.save_artifact(day, "ranking.json", _dump([e.to_dict() for e in all_events]))
            log.info(
                "ranking: %d olay, %d seçildi: %s",
                len(all_events),
                len(selected),
                "; ".join(f"{e.total:g} {e.alt_konu} {e.title}" for e in selected) or "-",
            )

        items = []
        if selected:
            texts, urls, text_info = {}, {}, {}
            with httpx.Client(
                timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True
            ) as http:
                for i, e in enumerate(selected, start=1):
                    key = f"e{i}"
                    art = _pick_text_article(e, articles)
                    urls[key] = art.url if art else ""
                    # Olayda text makale yoksa signal makalenin URL'si denenir: aggregator'larda
                    # (Lobsters, HN) URL orijinal makalenin kendisi, description ise çoğu zaman
                    # yalnızca "Comments". Paywall'lı signal'de (LWN) dönen metni summarize
                    # metin_uyusmuyor ile drop eder.
                    body = fetch_fulltext(http, art.url) if art else None
                    description = art.description if art else ""
                    texts[key] = body or description or e.gerekce
                    kaynak = "fulltext" if body else "description" if description else "gerekce"
                    text_info[key] = {
                        "baslik": e.title,
                        "url": urls[key],
                        "role": art.role if art else None,
                        "kaynak": kaynak,
                    }
            # Summarize'a giden metin: "neden önemli"deki bir iddianın kaynakta olup olmadığını
            # sonradan kontrol edebilmek için.
            store.save_artifact(
                day,
                "summarize_input.json",
                _dump({k: {**v, "metin": texts[k]} for k, v in text_info.items()}),
            )
            log.info(
                "fulltext: %s",
                ", ".join(f"{k}={v['kaynak']}({len(texts[k])})" for k, v in text_info.items()),
            )
            items, raw_summary = summarize(llm, selected, texts, urls, cfg.profile, day)
            store.save_artifact(day, "summary.json", _dump(raw_summary))
            log.info("summarize: %d/%d haber bültende", len(items), len(selected))

        tools = (
            discovery.weekly_tools(q, day) if now.weekday() == settings.discovery_weekday else []
        )

        bulletin = Bulletin(date=now.strftime("%d.%m.%Y"), items=items, tools=tools)
        messages = split_messages(render_sections(bulletin))
        store.save_artifact(day, "message.html", render_preview_html(messages, bulletin.date))

        if settings.dry_run:
            log.info("dry run: %d mesaj gönderilmedi", len(messages))
        else:
            tg = TelegramClient(secrets.telegram_bot_token)
            for m in messages:
                tg.send(secrets.telegram_bulletin_chat_id, m)
            log.info("telegram: %d mesaj gönderildi", len(messages))

        sent_titles = {i.title for i in items}
        for e in selected:
            if e.title not in sent_titles:
                continue  # summarization'da drop edilenler gönderilmiş sayılmaz
            q.mark_urls_sent(articles[a].url for a in e.article_ids if a in articles)
            q.upsert_story(e.devam_eden_hikaye or f"{day}-{e.title[:40]}", e.title, e.alt_konu)

        usage = getattr(llm, "usage", None)
        summary = {
            "fetched": len(fetched.articles),
            "candidates": len(candidates),
            "selected": len(selected),
            "sent_items": len(items),
            "tools": len(tools),
            "messages": len(messages),
            "dry_run": settings.dry_run,
            "llm_usage": vars(usage) if usage else None,
            "source_errors": fetched.errors,
        }
        q.record_run(day, "daily", "success", summary)
        log.info("daily bitti: %s", json.dumps(summary, ensure_ascii=False, default=str))
    return summary


def run_discover(
    settings: Settings,
    now: datetime | None = None,
    select: bool = False,
    llm: LLMClient | None = None,
) -> dict:
    """Discovery adaylarını toplar; `select` ile LLM seçimini de yapar. Artifact'leri yazar;
    Telegram ve state yazımı yok."""
    today = (now or datetime.now(ZoneInfo(settings.timezone))).date()
    store = open_store(settings)
    cfg = AppConfig(settings.config_dir)
    with store.session(write=False) as q:
        result = discovery.run_collect(
            q,
            cfg.discovery,
            today,
            load_secrets(settings).github_token,
        )
    store.save_artifact(today.isoformat(), "discovery_candidates.json", _dump(result.to_dict()))
    if select:
        chosen, tools, raw = discovery_select.select_tools(
            llm or BedrockClient(settings.bedrock_model_id, settings.bedrock_region),
            result.shortlist,
            cfg.discovery["selection"],
            cfg.discovery_profile,
            today,
        )
        store.save_artifact(
            today.isoformat(),
            "discovery_ranking.json",
            _dump({"araclar": [t.to_dict() for t in tools], "raw": raw}),
        )
        return {
            "day": today.isoformat(),
            "candidates": len(result.candidates),
            "shortlist": len(result.shortlist),
            "errors": result.errors,
            "tools": [t.to_dict() for t in chosen],
        }
    return {
        "day": today.isoformat(),
        "candidates": len(result.candidates),
        "errors": result.errors,
        "shortlist": [
            f"{c.group} | {c.repo} | +{c.velocity} ({c.stars}) | {c.description[:100]}"
            for c in result.shortlist
        ],
    }


def run_healthcheck(settings: Settings, now: datetime | None = None) -> dict:
    tz = ZoneInfo(settings.timezone)
    day = (now or datetime.now(tz)).date().isoformat()
    store = open_store(settings)
    with store.session(write=False) as q:
        status = q.run_status(day, "daily")
    ok = status == "success"
    if not ok and not settings.dry_run:
        secrets = load_secrets(settings)
        send_admin_alert(
            TelegramClient(secrets.telegram_bot_token),
            secrets.telegram_admin_chat_id,
            "alert-missing.png",
            f"⚠️ <b>Feed Me More</b>: {day} bülteni gönderilmemiş görünüyor "
            f"(durum: {html.escape(status or 'kayıt yok')}). "
            "CloudWatch log'larına bakmak gerekiyor.",
        )
    return {"day": day, "daily_status": status, "ok": ok}


def send_admin_alert(tg: TelegramClient, chat_id: str, image: str, caption: str) -> None:
    """Uyarıyı çip görseliyle gönderir (ölü çip: hata, üzgün çip: bülten yok).

    Görsel gönderilemezse (dosya eksik, sendPhoto hatası) aynı metni düz mesaj olarak dener:
    uyarının kendisi görselden önemli.
    """
    try:
        tg.send_photo(chat_id, asset(image), caption)
    except Exception:
        log.warning("görselli uyarı gönderilemedi, düz mesaja düşülüyor", exc_info=True)
        tg.send(chat_id, caption)


def notify_failure(settings: Settings, job: str, error: Exception) -> None:
    """Hata anında admin chat'e kısa uyarı. Kendisi hata verirse sessizce log'lar."""
    if settings.dry_run:
        return
    try:
        secrets = load_secrets(settings)
        send_admin_alert(
            TelegramClient(secrets.telegram_bot_token),
            secrets.telegram_admin_chat_id,
            "alert-failure.png",
            # hata metni '<' gibi karakterler içerebilir; parse_mode HTML olduğu için escape şart
            f"❌ <b>Feed Me More</b> <code>{html.escape(job)}</code> job'ı başarısız: "
            f"{html.escape(type(error).__name__)}: {html.escape(str(error)[:300])}",
        )
    except Exception:
        log.exception("hata bildirimi gönderilemedi")
