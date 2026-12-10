# Feed Me More — logo kullanım kılavuzu

**Fikir:** Çenesini açmış bir çip, giderek büyüyen bir 1–0 akışını yutuyor. Beslenmeyi *talep eden* bir makine.
Her sabah 07:30'da gelen bülten, o akışın kendisi.

## Parçalar

| Dosya | Ne zaman |
|---|---|
| `logo/fmm-symbol.svg` | Tam işaret (çip + bit akışı). 64 px ve üstü. |
| `logo/fmm-symbol-small.svg` | Yalnız çip; diş ve göz büyütülmüş. 64 px altı: favicon, sohbet listesi, küçük ikonlar. |
| `logo/fmm-horizontal*.svg` | Yatay lockup: README başlığı, banner, Notion kapağı. |
| `logo/fmm-stacked*.svg` | Dikey lockup: kare alanlar, sosyal kartlar. |
| `logo/fmm-wordmark*.svg` | Yalnız yazı; sembol zaten yakınında görünüyorsa. |
| `telegram/fmm-avatar.png` | **Bot profil fotoğrafı** (640×640, BotFather `/setuserpic`). |
| `telegram/fmm-avatar-small.png` | Alternatif avatar: yalnız çip; sohbet listesinde daha iri görünür. |
| `telegram/fmm-avatar-dark.png` | Koyu varyant (mürekkep zemin, vermilion çip). |
| `web/` | favicon.ico/svg, PNG ikon seti, apple-touch, maskable, `site.webmanifest`, `head-snippet.html`. |
| `board/` | Sunum panosu (HTML + slayt PNG'leri). |
| `logo/expressions/` | Çipin ruh halleri: `hungry` (varsayılan), `chomp`, `sad`, `sleep`, `dead`. |
| `stickers/` | Telegram sticker'ları (512 px, beyaz kontur) ve seti oluşturan `create_sticker_set.py`. |
| `alerts/` | Admin uyarı görselleri: `dead` = job hatası, `sad` = bülten gönderilmemiş. |
| `social/github-social-preview.png` | GitHub *Settings → General → Social preview* (1280×640). |

Tüm SVG'ler `brand/build.py` ile üretilir; geometriyi orada değiştirip `brand/render.sh` çalıştır
(SVG'leri yeniden yazar, PNG/ICO/sticker/sunum çıktılarını render eder).
`build.py`, paketin kullandığı dosyaları da `src/feedmemore/assets/` altına yazar
(`message.html` favicon'u ve header logosu, uyarı PNG'leri): logo değişince onlar da güncellenir.

## Renk

| Rol | Ad | HEX | RGB |
|---|---|---|---|
| Ana / zemin | Vermilion | `#FF4A1C` | 255 74 28 |
| İşaret | Mürekkep | `#14110F` | 20 17 15 |
| Destek | Kâğıt | `#F7F3EE` | 247 243 238 |

- Varsayılan: **vermilion zemin üstüne mürekkep çip** (kontrast ≈ 5.7:1).
- Koyu zemin: vermilion çip, kâğıt rengi yazı; "MORE" vermilion kalır.
- Wordmark'ta "MORE" vurgu rengidir (vermilion). Tek renk baskıda hepsi mürekkep.
- Vermilion üstüne **beyaz/kâğıt ince detay kullanma** (kontrast ≈ 3.4:1, küçükte kaybolur).
- Mavi kullanma: Telegram'ın ve rakip botların rengi, ayırt ediciliği öldürür.

## Tipografi

Wordmark özel çizim: F, E, D, M, O, R harfleri 1 ve 0 rakamlarıyla aynı çizgi kalınlığından (yüksekliğin %20'si)
kuruldu; font lisansı gerekmez. Yeni harf gerekirse `build.py` içindeki `LETTERS` sözlüğüne aynı kuralla ekle.

## Boşluk ve minimum boyut

- **Boş alan:** işaretin her yanında en az bir *çip bacağı uzunluğu* (sembol yüksekliğinin ≈ %10'u) boş kalsın.
- **Minimum:** tam işaret 64 px · küçük kesim 16 px · yatay lockup 160 px genişlik.
- **Avatar:** içerik daire içi güvenli alanda; kare görseli kendin daireye kırpma, Telegram kırpar.

## Yapma

- Akışı çipten ayırıp başka yere koyma, rakamları değiştirme (akış: `▪ ▪ 1 0 1 1 0`).
- Çipi döndürme, aynalama, gölge/gradyan ekleme.
- Tam işareti 64 px altında kullanma: küçük kesime geç.
- Wordmark'ı başka fontla yeniden yazma.

## Notlar

- Marka tescili garanti değildir; ticari kullanım öncesi profesyonel bir marka araması önerilir.
- Testler: 16/32/64 px, tek renk, ters (koyu zemin), daire kırpma ve 56 px avatar boyutu render edilip kontrol edildi.
  Bit akışındaki eğik rakamlar audit'te "yakın açı" uyarısı verir; bu kasıtlıdır (yola göre döndürülmüş).
