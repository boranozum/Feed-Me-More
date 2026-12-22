"""Telegram teslimi: HTML render, 4096 karakter sınırında bölme, sıralı gönderim."""

from __future__ import annotations

import html
from importlib.resources import files
from urllib.parse import quote

import httpx

from feedmemore.models import Bulletin, BulletinItem

TELEGRAM_LIMIT = 4096
CAPTION_LIMIT = 1024
API = "https://api.telegram.org/bot{token}"


def asset(name: str) -> bytes:
    """Paketle gelen marka dosyaları (brand/build.py üretir)."""
    return files("feedmemore").joinpath("assets", name).read_bytes()


def _render_item(i: int, item: BulletinItem) -> str:
    title = html.escape(item.title)
    url = html.escape(item.url, quote=True)
    lines = [
        f'<b>{i}. <a href="{url}">{title}</a></b>',
        html.escape(item.ne_oldu),
        f"<i>Neden önemli:</i> {html.escape(item.neden_onemli)}",
    ]
    return "\n".join(lines)


def _render_tool(i: int, item: BulletinItem) -> str:
    title = html.escape(item.title)
    url = html.escape(item.url, quote=True)
    head = f'<b>{i}. <a href="{url}">{title}</a></b>'
    if item.meta:
        head += f" · {html.escape(item.meta)}"
    return "\n".join(
        [
            head,
            html.escape(item.ne_oldu),
            f"<i>Neden ilginç:</i> {html.escape(item.neden_onemli)}",
        ]
    )


def _render_popular(articles: list[dict]) -> str:
    lines = ["<b>💬 HN'de çok konuşulanlar</b>", "<i>Puanlanmadı, özetlenmedi; yalnızca ilgi.</i>"]
    for a in articles:
        url = html.escape(a["url"], quote=True)
        lines.append(
            f'• <a href="{url}">{html.escape(a["baslik"])}</a> · {a["community_score"]} puan'
        )
    return "\n".join(lines)


def render_sections(bulletin: Bulletin) -> list[str]:
    """Bülteni bölüm bloklarına ayırır. Mesaj bölme yalnızca blok sınırlarında yapılır."""
    blocks = [f"<b>☕ Feed Me More · {html.escape(bulletin.date)}</b>"]
    if not bulletin.items and not bulletin.tools:
        blocks.append("Bugün eşiği geçen haber çıkmadı. Sakin bir gün.")
    blocks += [_render_item(i, item) for i, item in enumerate(bulletin.items, start=1)]
    if bulletin.popular:
        blocks.append(_render_popular(bulletin.popular))
    if bulletin.tools:
        blocks.append("<b>🧰 Haftanın araçları</b>")
        blocks += [_render_tool(i, t) for i, t in enumerate(bulletin.tools, start=1)]
    return blocks


def split_messages(blocks: list[str], limit: int = TELEGRAM_LIMIT) -> list[str]:
    """Blokları sınırı aşmayacak şekilde mesajlara paketler.

    Telegram sınırı entity parsing sonrası metne uygulanır; HTML etiketleri sayılmadığı için
    ham uzunluk üzerinden hesaplamak güvenli tarafta kalır.
    """
    messages: list[str] = []
    current = ""
    for block in blocks:
        if len(block) > limit:  # tek blok sınırı aşıyorsa kırp (pratikte beklenmez)
            block = block[: limit - 1] + "…"
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) <= limit:
            current = candidate
        else:
            messages.append(current)
            current = block
    if current:
        messages.append(current)
    return messages


def render_preview_html(messages: list[str], date: str) -> str:
    """Gönderilecek mesajların tarayıcıda açılabilen önizlemesi (`message.html` artifact'i).

    Telegram HTML'i (b, i, a, code) tarayıcıda da geçerli; satır sonları pre-wrap ile korunur.
    """
    favicon = quote(asset("fmm-favicon.svg").decode("utf-8"))
    logo = asset("fmm-horizontal.svg").decode("utf-8")
    bubbles = "\n".join(f'<div class="msg">{m}</div>' for m in messages)
    return f"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<title>Feed Me More · {html.escape(date)}</title>
<link rel="icon" href="data:image/svg+xml,{favicon}">
<style>
  body {{ margin: 0; background: #e7ebf0; font: 15px/1.45 -apple-system, "Segoe UI", sans-serif;
         color: #14110F; }}
  header {{ background: #14110F; padding: 14px 20px; }}
  header svg {{ height: 34px; width: auto; display: block; }}
  header svg path[fill="#14110F"] {{ fill: #F7F3EE; }}
  main {{ max-width: 560px; margin: 24px auto; padding: 0 16px; }}
  .msg {{ background: #fff; border-radius: 12px; padding: 12px 14px; margin-bottom: 14px;
          white-space: pre-wrap; box-shadow: 0 1px 2px rgba(0, 0, 0, .12); }}
  a {{ color: #FF4A1C; }}
  .meta {{ color: #6b7280; font-size: 12px; margin-bottom: 10px; }}
</style>
</head>
<body>
<header>{logo}</header>
<main>
<div class="meta">{len(messages)} mesaj · {html.escape(date)}</div>
{bubbles}
</main>
</body>
</html>
"""


class TelegramClient:
    def __init__(self, token: str, client: httpx.Client | None = None):
        self.base = API.format(token=token)
        self.client = client or httpx.Client(timeout=20)

    def send_photo(self, chat_id: str, photo: bytes, caption: str = "") -> None:
        """PNG gönderir; caption HTML, Telegram sınırında (1024) kırpılır."""
        if len(caption) > CAPTION_LIMIT:
            caption = caption[: CAPTION_LIMIT - 1] + "…"
        resp = self.client.post(
            f"{self.base}/sendPhoto",
            data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"},
            files={"photo": ("feedmemore.png", photo, "image/png")},
        )
        resp.raise_for_status()

    def send(self, chat_id: str, text: str) -> None:
        resp = self.client.post(
            f"{self.base}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": True},
            },
        )
        resp.raise_for_status()

    def send_bulletin(self, chat_id: str, bulletin: Bulletin) -> int:
        messages = split_messages(render_sections(bulletin))
        for m in messages:  # sıralı gönderim: paralel gönderim sırayı bozabilir
            self.send(chat_id, m)
        return len(messages)
