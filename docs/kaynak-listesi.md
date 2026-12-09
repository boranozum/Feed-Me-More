# Feed Me More — Source listesi (v1)

Son güncelleme: 9 Aralık 2026

Mimari: `mimari.md` · Konu kapsamı: `konu-kapsami.md` · Ranking rubric: `siralama-rubrigi.md`

Source'ların kesin tanımı `config/sources.yaml`'dadır; bu doküman seçim gerekçelerini ve durumu anlatır.

## Durum (9 Aralık)
- Bütün feed'ler `check-sources --all` ile kontrol edildi. Geçen 15 feed açıldı; önceden açık olan 3 source ile birlikte **18 source açık**.
- 3 source notlarıyla kapalı: `docker-blog`, `ftc-press`, `r-selfhosted` (nedenleri tablolarda).
- `sources.yaml`'da hâlâ TODO: AI lab'lerinin resmi blog'ları; TimescaleDB ve Redis GitHub `releases.atom`.
- Fetch şu an yalnızca RSS/Atom ve HN Algolia destekliyor; OSV API henüz uygulanmadı.
- Aşağıdaki tablolar `sources.yaml` ile satır satır karşılaştırıldı (9 Aralık): 18 açık ve 3 kapalı source tablolardaki durumla aynı.

## Source seçim kriterleri
1. **Teknik uygunluk:** RSS/Atom/API; scraping yalnızca alternatifsizse. Title + description + tarih olmalı. URL normalizasyonu (tracking parametreleri, AMP).
2. **Rol:** `signal` (haberin varlığı ve önemi; paywall olabilir) · `text` (full-text fetch buradan yapılabilir). `en_iyi_kaynak` yalnızca `text` source'lardan seçilir.
3. **İçerik kalitesi:** birincil kaynak önceliği; signal-to-noise (günlük hacim ve rubric'ten geçebilecek oran); editorial standart; community signal (HN puanı vb.).
4. **Liste dengesi:** her core kategori için en az 1, tercihen 2 source; edge kategoriler için ayrı source yok. Gündem sayımında aynı sahibin yayınları ve aggregator linkleri ayrı source sayılmaz.
5. **Bakım:** feed health izleme (N gün 0 içerik → uyarı); source başına verim (kaç içerik bültene girdi) ve periyodik temizlik. Fikir: `summary.json`'daki `drop_nedeni` kodlarını gün gün sayarak full-text'i düzenli başarısız olan source'ları bulmak.

## Genel signal source'lar (çok kategorili, gündem sayımı için)

| id | Source | Tip | Rol | Not | Durum |
|---|---|---|---|---|---|
| `hn` | Hacker News (Algolia API) | API | signal | `front_page` + points threshold; puan pre-filter'a girer, source sayısına girmez | Açık |
| `lobsters` | Lobsters | RSS | signal | Daha teknik, daha düşük hacim | Açık |
| `ars` | Ars Technica | RSS | text | Teknik derinliği olan genel outlet | Açık |
| `verge` | The Verge | RSS | text | Consumer ağırlıklı; çoğu içerik edge'e düşer | Açık |
| `techcrunch` | TechCrunch | RSS | signal | Big Tech, startup/funding (edge) | Açık |

## Kategori bazında

| Kategori | Source | Tip | Rol | Not | Durum |
|---|---|---|---|---|---|
| `ai_llm` | Simon Willison (`/atom/everything/`) | Atom | text | LLM tooling, agent'lar, pratik deneyler | Açık |
| `ai_llm` | AI lab'lerinin resmi blog/news feed'leri | RSS | text | Birincil kaynak | TODO (config'te yok) |
| `ai_llm` | Hugging Face blog | RSS | text | Açık modeller, evaluation | Açık |
| `dev_tools` | Django weblog | RSS | text | Release + security duyuruları | Açık |
| `dev_tools` | Python Insider | RSS | text | Python release'leri | Açık |
| `dev_tools` | Claude Code GitHub releases (`claude-code-releases`) | Atom | text | `title_prefix` ile başlıklar "Claude Code v2.1.340" olur. Neden: GitHub release başlıkları yalnızca "v2.1.340"; ranking bunları profille eşleştiremiyordu (5 koşunun 3'ünde `kisisel_etki` 0) | Açık |
| `databases` | PostgreSQL news | RSS | text | Release + security | Açık |
| `databases` | TimescaleDB, Redis GitHub releases | Atom | text | Stack sürümleri | TODO (config'te yok) |
| `cloud_infra` | Docker blog (`docker-blog`) | RSS | text | Compose ve engine değişiklikleri | Kapalı: User-Agent'tan bağımsız olarak httpx'e 403; muhtemelen TLS fingerprinting. `curl_cffi` gibi ek bir HTTP kütüphanesi, günde 5 haberle sınırlı tek bir feed için değmez |
| `cloud_infra` | Cloudflare blog | RSS | text | Altyapı, outage post-mortem'leri | Açık |
| `security` | OSV API (stack watcher) | API | text | `requirements.txt` ile eşleştirme; LLM'siz, eşleşme → kişisel etki 3 | Uygulanmadı |
| `security` | BleepingComputer (`bleepingcomputer`) | RSS | text | Breach ve vulnerability haberleri. `max_items_per_day: 10`; 5 civarına düşürmek ya da `security` kotasını 3'e çıkarmak açık karar | Açık |
| `open_source` | LWN | RSS | signal | Bir haftalık paywall → signal | Açık |
| `self_hosting` | selfh.st (Self-Host Weekly) | RSS | text | Haftalık; sponsorlu bölümler var | Açık |
| `self_hosting` | r/selfhosted (`r-selfhosted`) | RSS | signal | Community signal | Kapalı: Reddit auth olmadan 429 dönüyor. Gerekirse Reddit OAuth API |
| `user_behavior` | Pew Research — Internet & Technology (`pew-internet`) | RSS | text | Yeni veri / anket. Feed 100 item döndürdüğü için `max_items_per_day: 3` | Açık |
| `user_behavior` | Nielsen Norman Group | RSS | text | Çoğu içerik kalıcı içerik; rubric çoğunu eler, araştırma bulguları geçer | Açık |
| `user_behavior` | FTC basın açıklamaları (`ftc-press`) | RSS | signal | Dark pattern yaptırımları | Kapalı: URL geçersiz, doğru feed bulunamadı |
| `big_tech_reg` | Genel signal source'lar | — | — | Ayrı source eklenmedi | — |

## Türkçe source'lar (karar: yalnızca Webrazzi)

Türkçe teknoloji medyası consumer ağırlıklı; asıl değeri İngilizce kaynakların kaçıracağı Türkiye'ye özgü haberler (yerel regülasyon, yerli ekosistem kararları). Bu yüzden `signal` rolünde, sıkı keyword pre-filter ve düşük `max_items_per_day` ile.

| id | Source | Not | Durum |
|---|---|---|---|
| `webrazzi` | Webrazzi | Girişim ekosistemi, dijital ekonomi, regülasyon | Açık. Karar bekliyor: ana feed mi, teknoloji kategori feed'i (`/kategori/teknoloji/feed/`) mi. Config şu an ana feed'i (`/feed/`) kullanıyor, ama yanındaki yorum doğrulananın kategori feed'i olduğunu söylüyor |

Değerlendirilip alınmayanlar: ShiftDelete.Net (yüksek hacim, consumer ağırlıklı), Webtekno (oyun, mobil, otomobil, sinema ağırlıklı), DonanımHaber (kendi RSS'i yok, çok yüksek hacim).

## Discovery lane — "Haftanın araçları" (karar: haftada 2–3 slot)

Durum: uygulanmadı (`discovery.py` bir stub).

Skill'ler, MCP server'lar ve agent araçları repo düzeyinde ortaya çıkar; haber source'ları bunları kapsamaz. Ayrı lane, haftalık bölüm (Cuma bülteni, varsayım). İşleyiş: `mimari.md` → Discovery lane.

| Source | Tip | Kullanım | Durum |
|---|---|---|---|
| GitHub Search API | API | Topic/keyword sorguları (MCP server, agent skills, Claude Code), `created:` ve `stars:` qualifier'ları, `sort=stars`; authenticated 30 istek/dk | Doğrulandı, uygulanmadı |
| Star velocity | Kod | Kendi günlük star snapshot'larımız (story store); cold start için GitHub'ın star history endpoint'i (Eylül 2026) | Endpoint detayları doğrulanacak |
| Resmi MCP Registry API | API | `GET /v0.1/servers?updated_since=...` ile yeni/güncellenen server'lar; moderasyon gevşek olduğu için GitHub star'ıyla filtrelenir | Doğrulandı, uygulanmadı |
| HN Show HN | API | Algolia `show_hn` + points threshold | Doğrulandı, uygulanmadı |
| anthropics/skills ve benzeri skill repo'ları | Atom | Commit/release feed'leri | Doğrulanacak |

Açık: star ve star velocity threshold'ları (ilk haftaların verisiyle tune'lanacak), GitHub search sorgularının kesin listesi.

## Config şablonu
```yaml
- id: django-weblog
  url: https://...
  type: rss            # rss | atom | api
  role: text           # text | signal
  categories: [dev_tools, security]
  trust: high          # primary source
  language: en
  max_items_per_day: 10
  title_prefix: null   # ör. "Claude Code " → başlığın önüne eklenir
```

Source bazında include/exclude keyword'leri de tanımlanabilir; anahtar adları için `config/sources.yaml`'a bakın.
