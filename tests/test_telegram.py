from feedmemore.delivery.telegram import render_sections, split_messages
from feedmemore.models import Bulletin, BulletinItem


def item(i, n=50):
    return BulletinItem(
        title=f"Haber {i} <script>",
        url=f"https://x.com/{i}?a=1&b=2",
        ne_oldu="x" * n,
        neden_onemli="çünkü",
    )


def test_render_escapes_html():
    blocks = render_sections(Bulletin(date="08.12.2026", items=[item(1)]))
    assert "&lt;script&gt;" in blocks[1]
    assert 'href="https://x.com/1?a=1&amp;b=2"' in blocks[1]


def test_tools_section_has_its_own_label_and_meta():
    tool = item(1)
    tool.meta = "3 haftalık · 2.780 star"
    blocks = render_sections(Bulletin(date="25.12.2026", items=[item(2)], tools=[tool]))
    assert "Neden önemli" in blocks[1]
    assert blocks[2] == "<b>🧰 Haftanın araçları</b>"
    assert "&lt;script&gt;</a></b> · 3 haftalık · 2.780 star\n" in blocks[3]
    assert "Neden ilginç" in blocks[3] and "Neden önemli" not in blocks[3]


def test_empty_day_message():
    blocks = render_sections(Bulletin(date="08.12.2026"))
    assert "Sakin bir gün" in blocks[1]


def test_split_respects_limit_and_block_boundaries():
    bulletin = Bulletin(
        date="12.12.2026", items=[item(i, 900) for i in range(5)], tools=[item(9, 900)]
    )
    blocks = render_sections(bulletin)
    messages = split_messages(blocks, limit=4096)
    assert len(messages) >= 2
    assert all(len(m) <= 4096 for m in messages)
    # hiçbir blok iki mesaja bölünmemeli
    joined = "\n\n".join(messages)
    for b in blocks:
        assert b in joined


def test_single_message_when_fits():
    blocks = render_sections(Bulletin(date="08.12.2026", items=[item(i) for i in range(7)]))
    assert len(split_messages(blocks)) == 1


def test_preview_html_is_a_full_page_with_logo():
    from feedmemore.delivery.telegram import render_preview_html

    page = render_preview_html(["<b>1. Haber</b>\nsatır", "ikinci"], "11.12.2026")
    assert page.startswith("<!doctype html>")
    assert '<link rel="icon" href="data:image/svg+xml,' in page
    assert "<header><svg" in page  # yatay logo inline
    assert page.count('<div class="msg">') == 2
    assert "<b>1. Haber</b>\nsatır" in page  # Telegram HTML'i olduğu gibi kalır


def test_send_photo_posts_multipart_and_trims_caption():
    import httpx

    from feedmemore.delivery.telegram import CAPTION_LIMIT, TelegramClient

    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["body"] = request.content
        return httpx.Response(200, json={"ok": True})

    tg = TelegramClient("TOKEN", client=httpx.Client(transport=httpx.MockTransport(handler)))
    tg.send_photo("42", b"\x89PNG", "x" * 2000)
    assert seen["path"] == "/botTOKEN/sendPhoto"
    assert b'name="photo"; filename="feedmemore.png"' in seen["body"]
    assert ("x" * (CAPTION_LIMIT - 1) + "…").encode() in seen["body"]


def test_popular_section_escapes_and_follows_news():
    popular = [{"baslik": "A <b> & co", "url": "https://x/?a=1&b=2", "community_score": 2171}]
    blocks = render_sections(Bulletin(date="20.12.2026", items=[item(1)], popular=popular))
    assert "çok konuşulanlar" in blocks[-1]
    assert "A &lt;b&gt; &amp; co</a> · 2171 puan" in blocks[-1]
    assert 'href="https://x/?a=1&amp;b=2"' in blocks[-1]
