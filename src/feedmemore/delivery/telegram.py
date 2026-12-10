"""Telegram teslimi: HTML render, 4096 karakter sınırında bölme, sıralı gönderim."""

from __future__ import annotations

import html

import httpx

from feedmemore.models import Bulletin, BulletinItem

TELEGRAM_LIMIT = 4096
API = "https://api.telegram.org/bot{token}/sendMessage"


def _render_item(i: int, item: BulletinItem) -> str:
    title = html.escape(item.title)
    url = html.escape(item.url, quote=True)
    lines = [
        f'<b>{i}. <a href="{url}">{title}</a></b>',
        html.escape(item.ne_oldu),
        f"<i>Neden önemli:</i> {html.escape(item.neden_onemli)}",
    ]
    return "\n".join(lines)


def render_sections(bulletin: Bulletin) -> list[str]:
    """Bülteni bölüm bloklarına ayırır. Mesaj bölme yalnızca blok sınırlarında yapılır."""
    blocks = [f"<b>☕ Feed Me More · {html.escape(bulletin.date)}</b>"]
    if not bulletin.items and not bulletin.tools:
        blocks.append("Bugün eşiği geçen haber çıkmadı. Sakin bir gün.")
    blocks += [_render_item(i, item) for i, item in enumerate(bulletin.items, start=1)]
    if bulletin.tools:
        blocks.append("<b>🧰 Haftanın araçları</b>")
        blocks += [_render_item(i, t) for i, t in enumerate(bulletin.tools, start=1)]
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


class TelegramClient:
    def __init__(self, token: str, client: httpx.Client | None = None):
        self.url = API.format(token=token)
        self.client = client or httpx.Client(timeout=20)

    def send(self, chat_id: str, text: str) -> None:
        resp = self.client.post(
            self.url,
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
