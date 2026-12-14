"""Uçtan uca daily job: fetch ve full-text mock'lanır, LLM sahte, store lokal, dry run."""

import dataclasses
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from feedmemore import jobs
from feedmemore.config import DEFAULT_CONFIG_DIR, Settings
from feedmemore.models import Article
from feedmemore.sources import FetchResult

NOW = datetime(2026, 12, 11, 7, 30, tzinfo=ZoneInfo("Europe/Istanbul"))  # Cuma


class FakeLLM:
    def __init__(self):
        self.calls = []

    def complete_json(self, system, user, max_tokens=4096):
        self.calls.append(system[:30])
        if "editörüsün" in system:
            return {
                "olaylar": [
                    {
                        "makale_idleri": ["a1", "a2"],
                        "baslik": "Django 6.1 çıktı",
                        "sektorel_etki": 2,
                        "kisisel_etki": 3,
                        "yenilik": 3,
                        "somutluk": 3,
                        "hype": False,
                        "alt_konu": "dev_tools",
                        "devam_eden_hikaye": None,
                        "yeni_gelisme": None,
                        "en_iyi_kaynak": "a2",
                        "profil_eslesme": "Django",
                        "gerekce": "stack",
                    },
                    {
                        "makale_idleri": ["a3"],
                        "baslik": "Oyun haberi",
                        "sektorel_etki": 1,
                        "kisisel_etki": 0,
                        "yenilik": 2,
                        "somutluk": 3,
                        "hype": False,
                        "alt_konu": "gaming",
                        "devam_eden_hikaye": None,
                        "yeni_gelisme": None,
                        "en_iyi_kaynak": "a3",
                        "gerekce": "edge",
                    },
                ]
            }
        return {
            "haberler": [
                {"id": "e1", "drop": False, "ne_oldu": "Yeni sürüm.", "neden_onemli": "Stack'te."}
            ]
        }


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x")
    monkeypatch.setenv("TELEGRAM_BULLETIN_CHAT_ID", "1")
    monkeypatch.setenv("TELEGRAM_ADMIN_CHAT_ID", "2")
    articles = [
        Article(
            "",
            "hn",
            "Django 6.1 released",
            "https://djangoproject.com/x",
            role="signal",
            published_at=NOW,
            community_score=300,
        ),
        Article("", "verge", "Django 6.1 is here", "https://theverge.com/django", published_at=NOW),
        Article("", "verge", "New console game", "https://theverge.com/game", published_at=NOW),
    ]

    def fake_fetch(sources):
        for i, a in enumerate(articles, start=1):
            a.id = f"a{i}"
        return FetchResult(articles=articles, per_source={"hn": 1, "verge": 2})

    monkeypatch.setattr(jobs, "fetch_all", fake_fetch)
    monkeypatch.setattr(jobs, "fetch_fulltext", lambda client, url: "Tam metin")
    return Settings(
        local_db_path=str(tmp_path / "db.sqlite"),
        local_runs_dir=str(tmp_path / "runs"),
        dry_run=True,
        config_dir=DEFAULT_CONFIG_DIR,
    )


def test_daily_end_to_end_dry_run(settings, tmp_path):
    llm = FakeLLM()
    result = jobs.run_daily(settings, now=NOW, llm=llm)
    assert result["candidates"] == 3
    assert result["selected"] == 1  # oyun haberi edge kuralıyla elendi
    assert result["sent_items"] == 1

    runs = Path(tmp_path / "runs" / "2026-12-11")
    for name in ["candidates.json", "ranking.json", "summary.json", "message.html"]:
        assert (runs / name).exists(), name
    summarize_input = json.loads((runs / "summarize_input.json").read_text())
    assert summarize_input["e1"]["kaynak"] == "fulltext"
    assert summarize_input["e1"]["metin"] == "Tam metin"
    message = (runs / "message.html").read_text()
    assert "Django 6.1 çıktı" in message
    assert "https://theverge.com/django" in message  # en_iyi_kaynak (text) linklendi

    # dry run state'e yazmaz: run kaydı yok, URL'ler gönderilmiş sayılmaz
    assert jobs.run_healthcheck(settings, now=NOW)["ok"] is False
    llm2 = FakeLLM()
    again = jobs.run_daily(settings, now=NOW, llm=llm2)
    assert again["candidates"] == 3  # dedup'a takılmadı
    assert again["sent_items"] == 1
    assert len(llm2.calls) == 2


def test_daily_real_run_is_idempotent(settings, monkeypatch):
    sent = []

    class FakeTelegram:
        def __init__(self, token):
            pass

        def send(self, chat_id, text):
            sent.append((chat_id, text))

    monkeypatch.setattr(jobs, "TelegramClient", FakeTelegram)
    settings = dataclasses.replace(settings, dry_run=False)

    result = jobs.run_daily(settings, now=NOW, llm=FakeLLM())
    assert result["sent_items"] == 1
    assert len(sent) == 1 and sent[0][0] == "1"

    # healthcheck bugünün başarılı run'ını görür
    assert jobs.run_healthcheck(settings, now=NOW)["ok"] is True

    # idempotent: aynı gün ikinci çalışma atlanır, LLM çağrılmaz, mesaj gitmez
    llm2 = FakeLLM()
    assert jobs.run_daily(settings, now=NOW, llm=llm2) == {"day": "2026-12-11", "skipped": True}
    assert llm2.calls == []
    assert len(sent) == 1


def test_healthcheck_reports_missing_run(settings):
    assert jobs.run_healthcheck(settings, now=NOW) == {
        "day": "2026-12-11",
        "daily_status": None,
        "ok": False,
    }


class SignalOnlyLLM(FakeLLM):
    """Django olayı yalnızca HN (signal) makalesinden oluşuyor; text makale yok."""

    def complete_json(self, system, user, max_tokens=4096):
        raw = super().complete_json(system, user, max_tokens)
        if "editörüsün" in system:
            raw["olaylar"][0]["makale_idleri"] = ["a1"]
            raw["olaylar"][0]["en_iyi_kaynak"] = None
        return raw


def test_signal_only_event_gets_fulltext(settings, tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr(
        jobs, "fetch_fulltext", lambda client, url: fetched.append(url) or "Tam metin"
    )
    jobs.run_daily(settings, now=NOW, llm=SignalOnlyLLM())

    # Aggregator'da URL orijinal makalenin kendisi; full-text oradan çekilir
    assert fetched == ["https://djangoproject.com/x"]
    summarize_input = json.loads(
        (tmp_path / "runs" / "2026-12-11" / "summarize_input.json").read_text()
    )
    assert summarize_input["e1"]["role"] == "signal"
    assert summarize_input["e1"]["kaynak"] == "fulltext"


class AlertTelegram:
    sent: list = []

    def __init__(self, token, fail_photo=False):
        self.fail_photo = fail_photo

    def send_photo(self, chat_id, photo, caption=""):
        if self.fail_photo:
            raise RuntimeError("sendPhoto patladı")
        assert photo.startswith(b"\x89PNG")  # paketle gelen gerçek görsel
        self.sent.append(("photo", chat_id, caption))

    def send(self, chat_id, text):
        self.sent.append(("text", chat_id, text))


def test_failure_alert_sends_dead_chip_with_escaped_caption(settings, monkeypatch):
    AlertTelegram.sent = []
    monkeypatch.setattr(jobs, "TelegramClient", AlertTelegram)
    settings = dataclasses.replace(settings, dry_run=False)

    jobs.notify_failure(settings, "daily", ValueError("beklenen <tag> yok"))
    [(kind, chat, caption)] = AlertTelegram.sent
    assert (kind, chat) == ("photo", "2")
    assert "<code>daily</code>" in caption
    assert "&lt;tag&gt;" in caption


def test_alert_falls_back_to_text_when_photo_fails(settings, monkeypatch):
    AlertTelegram.sent = []
    monkeypatch.setattr(jobs, "TelegramClient", lambda token: AlertTelegram(token, fail_photo=True))
    settings = dataclasses.replace(settings, dry_run=False)

    jobs.run_healthcheck(settings, now=NOW)  # bugün run yok → uyarı
    [(kind, chat, text)] = AlertTelegram.sent
    assert (kind, chat) == ("text", "2")
    assert "gönderilmemiş" in text


def test_sent_urls_are_deduped_next_day_with_raw_feed_urls(settings, monkeypatch):
    """Feed'ler ham URL verir (www., sondaki /, utm_); sent_urls normalize edilmiş tutar."""

    class FakeTelegram:
        def __init__(self, token):
            pass

        def send(self, chat_id, text):
            pass

    def fresh_fetch(sources):
        # Her gün yeni Article nesneleri: prefilter'ın yerinde normalize etmesi testi maskelemesin
        raw = [
            ("hn", "Django 6.1 released", "https://www.djangoproject.com/x/", "signal"),
            ("verge", "Django 6.1 is here", "https://www.theverge.com/django?utm_source=x", "text"),
            ("verge", "New console game", "https://www.theverge.com/game/", "text"),
        ]
        articles = [
            Article(f"a{i}", src, title, url, role=role, published_at=NOW)
            for i, (src, title, url, role) in enumerate(raw, start=1)
        ]
        return FetchResult(articles=articles, per_source={"hn": 1, "verge": 2})

    monkeypatch.setattr(jobs, "fetch_all", fresh_fetch)
    monkeypatch.setattr(jobs, "TelegramClient", FakeTelegram)
    settings = dataclasses.replace(settings, dry_run=False)

    assert jobs.run_daily(settings, now=NOW, llm=FakeLLM())["sent_items"] == 1
    # ertesi gün aynı ham URL'ler: gönderilen iki Django makalesi elenir, yalnızca oyun kalır
    next_day = jobs.run_daily(settings, now=NOW + timedelta(days=1), llm=FakeLLM())
    assert next_day["candidates"] == 1
