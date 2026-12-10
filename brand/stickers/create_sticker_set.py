"""Feed Me More sticker setini bot üzerinden Telegram'da oluşturur (tek seferlik).

Sticker setleri herkese açıktır: link'i bilen herkes ekleyebilir. Set, verilen kullanıcıya ait
olur ve adı Telegram kuralı gereği `<ad>_by_<bot_kullanıcı_adı>` biçimindedir.

Kullanım (proje kökünden, venv içinde):
    python brand/stickers/create_sticker_set.py --user-id <telegram_kullanıcı_id>

Token `TELEGRAM_BOT_TOKEN` ortam değişkeninden ya da proje kökündeki `.env`'den okunur.
Kullanıcı id'si için: bota bir mesaj at, `TELEGRAM_ADMIN_CHAT_ID` özel sohbetse aynı sayıdır.
Önce botla en az bir kez konuşmuş olmak gerekir, yoksa Telegram setin sahibini tanımaz.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

HERE = Path(__file__).parent
ROOT = HERE.parent.parent

# dosya adı → emoji listesi (Telegram sticker'ı bu emojilerle önerir)
STICKERS = {
    "hungry": ["😤", "🍽"],
    "chomp": ["😋"],
    "sad": ["😢"],
    "sleep": ["😴"],
    "dead": ["💀"],
}


def load_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    env = ROOT / ".env"
    if not token and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                token = line.split("=", 1)[1].strip()
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN bulunamadı (ortam değişkeni ya da .env)")
    return token


def call(client: httpx.Client, base: str, method: str, **kwargs) -> dict:
    resp = client.post(f"{base}/{method}", **kwargs)
    body = resp.json()
    if not body.get("ok"):
        sys.exit(f"{method} başarısız: {body.get('description')}")
    return body["result"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", required=True, help="setin sahibi olacak Telegram kullanıcısı")
    parser.add_argument("--name", default="feedmemore", help="set adının ön eki")
    parser.add_argument("--title", default="Feed Me More")
    args = parser.parse_args()

    base = f"https://api.telegram.org/bot{load_token()}"
    with httpx.Client(timeout=60) as client:
        bot = call(client, base, "getMe")
        name = f"{args.name}_by_{bot['username']}"

        files = {
            key: (f"{key}.png", (HERE / f"fmm-{key}.png").read_bytes(), "image/png")
            for key in STICKERS
        }
        stickers = [
            {"sticker": f"attach://{key}", "format": "static", "emoji_list": emojis}
            for key, emojis in STICKERS.items()
        ]
        call(
            client,
            base,
            "createNewStickerSet",
            data={
                "user_id": args.user_id,
                "name": name,
                "title": args.title,
                "stickers": json.dumps(stickers),
            },
            files=files,
        )

        result = call(client, base, "getStickerSet", data={"name": name})
        print(f"oluşturuldu: https://t.me/addstickers/{name}")
        # file_id'ler bot'un bu sticker'ları göndermesi için (sendSticker) kullanılabilir
        for key, sticker in zip(STICKERS, result["stickers"], strict=True):
            print(f"  {key:7s} {sticker['file_id']}")


if __name__ == "__main__":
    main()
