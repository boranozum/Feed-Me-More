# Feed Me More — Mimari referansı

Son güncelleme: 10 Aralık 2026

Güncel durum, todo listesi, ölçümler ve prompt kopyaları Notion'daki "Feed Me More — Daily Tech Bulletin" sayfasında tutulur. Bu doküman tasarımın referansıdır.

Pipeline diyagramı (Whiteboard): https://claude.ai/artifact/5KnyLA2YTJ4cpJ1w2n74Vs. Diyagram 8 Aralık tasarımını gösterir. Pipeline adımlarında diyagramla bu doküman ayrışırsa bu doküman esas alınır.

İlgili dokümanlar:
- Ranking rubric: `siralama-rubrigi.md`
- Konu kapsamı (taxonomy): `konu-kapsami.md`
- Source listesi: `kaynak-listesi.md`
- AWS altyapısı: `aws-altyapi.md`

## Konvansiyon
- İngilizce teknik terimler Türkçeye çevrilmez: sohbetlerde, dokümanlarda ve proje genelinde.
- Prompt'lar, log'lar, LLM JSON key'leri ve kod yorumları Türkçedir.

## Kapsam kararları
- Kişisel proje: Boran ve birkaç kişi kullanacak. MVP/aşama ayrımı yok.
- Tek ortak bülten (Telegram kanalı veya grubu); kişiye özel bülten yok.
- LLM maliyeti önemli bir kısıt.
- Çalışma ortamı: AWS (Lambda container image + EventBridge Scheduler + S3'te SQLite). Detay: `aws-altyapi.md`.
- Aynı container image lokalde CLI olarak da çalışır; ileride home lab'e aynı image ile taşınabilir.

## Pipeline (günlük haber akışı)

`jobs.run_daily` bütün pipeline'ı tek bir store session'ında çalıştırır.

1. **Scheduler:** Her sabah 07:30, EventBridge Scheduler, `Europe/Istanbul`.
2. **Idempotency guard:** Bugünün `daily` run'ı `success` ise çalışma atlanır. Dry run'lar bu kontrolü atlar.
3. **Fetch** (`sources.fetch_all`): RSS/Atom feed'leri ve HN Algolia. Source'lar `config/sources.yaml`'da tanımlıdır.
4. **Pre-filter (LLM'siz):** URL normalization, gönderilmiş URL'lere karşı dedup (story store'dan okunur), freshness, source bazında include/exclude keyword'leri, source bazında `max_items_per_day`. Bu adımda score threshold yoktur.
5. **LLM ranking (call 1):** Adayları olaylara cluster'lar ve her olay için yalnızca boyut score'larını (0–3) ve tag'leri döndürür. Toplamı model hesaplamaz. Story store'dan son story'leri okur. Detay: `siralama-rubrigi.md`.
6. **Cluster sanitization (kod):** Bilinmeyen ya da tekrar eden makale id'leri atılır. Birden fazla olaya atanmış bir makale yalnızca en küçük olayda kalır. İhlaller `ranking_raw.json` → `_dogrulama` altına loglanır.
7. **Scoring (kod):** `gundem` (bağımsız source sayısı), `kisisel_etki` cap'i, toplam score, eleme kuralları, threshold, `max_items` ve kategori kotaları. Bütün weight'ler `config/scoring.yaml`'dadır.
8. **Full-text fetch (trafilatura):** Yalnızca seçilen olaylar için, olaydaki en iyi `role: text` makaleden.
9. **LLM summarization (call 2):** "ne oldu" ve "neden önemli". Kurallar aşağıda.
10. **Delivery:** Telegram HTML'i render edilir ve mesaj limitine göre bölünür. Ardından gönderilen URL'ler işaretlenir, story'ler upsert edilir ("devam eden hikaye" tespiti için) ve run kaydı yazılır.

### Dry run
Dry run idempotency guard'ı atlar. Session'ı commit ve upload etmez: gönderilen URL, story ve run kaydı yazılmaz. Tuning artifact'ları yine yazılır.

### Tuning artifact'ları
Her aşama `runs/<day>/` altına bir dosya yazar: `fetch.json`, `candidates.json`, `ranking_raw.json`, `ranking.json`, `summary.json`, `message.html`.

## Summarization kuralları
- Model hangi haberin bültene gireceğine karar vermez; o karar ranking ve scoring'de verilmiştir. Model yalnızca yazar.
- Haber yalnızca kalite nedeniyle düşürülebilir ve `drop_nedeni` zorunludur (`<kod>: <tek cümle>`):
  - `metin_yetersiz`: metin somut bir "ne oldu" yazmaya yetmiyor.
  - `metin_uyusmuyor`: metin başlıktaki olayı anlatmıyor (paywall, cookie sayfası, başka makale).
  - `tekrar`: aynı olay listede başka bir id ile zaten var.
  - "Okur için önemsiz" ya da "stratejik değeri yok" drop nedeni değildir.
- "Neden önemli" cümlesinin odağını kod belirler:
  - `kisisel_etki ≥ 2` → `odak=okur`. Habere `okur_profili` (tam `profile.md`) ve `secim_gerekcesi` (ranking'in tek satırlık gerekçesi) eklenir.
  - Aksi halde → `odak=sektor`. Profil ve gerekçe gönderilmez; model okura hitap etmez ve koşullu kişiselleştirme yapmaz.
  - Neden: profil prompt'ta global olarak bulunduğunda Haiku sektör haberlerini de kişiselleştiriyordu.
- Prompt'ta bugünün tarihi (`## BUGÜN`) bulunur. Metinde yıl geçmiyorsa yıl yazılmaz.
- Yalnızca "metin" alanındaki bilgi kullanılır; metinde olmayan rakam, tarih, sürüm ya da isim eklenmez.

## Discovery lane — "Haftanın araçları"

Durum: uygulandı; Cuma günleri `run_daily` içinde çalışır, tek başına `feedmemore discover --select` ile denenir. Plan ve ölçümler: `discovery-yol-haritasi.md`.

Skill'ler, MCP server'lar ve agent araçları gibi repo düzeyindeki keşifler haber değil, bu yüzden ana ranking'le yarışmaz; kendi lane'i ve kotası var.
- **Yer:** Haftada bir, Cuma bülteninde 2–3 araçlık bölüm. Discovery işi yalnızca Cuma günü çalışır.
- **Aday toplama (LLM'siz):** GitHub Search ve HN Show HN. Star velocity, GitHub'ın star history endpoint'inden geriye dönük okunur; günlük snapshot tutulmaz.
- **Seçim:** Kısa liste tek LLM call'da README özetiyle, profil uyumu, kullanılabilirlik ve özgünlüğe göre puanlanır; en iyi 2–3'ü kod seçer. Okur tercihi `profile.md`'den ayrıdır (`config/discovery_profile.md`): iş profili araç zevkini kapsamıyor.
- **Hata izolasyonu:** Ayrı thread'de, 240 sn sınırla çalışır. Hata verirse bülten araçlar bölümü olmadan gider ve admin'e uyarı gönderilir.
- **Tekrar:** Bir kez gösterilen repo tekrar gösterilmez.
- MCP Registry ilk sürümde yok (star bilgisi yok, çok gürültülü).

## Story store
Store URL'leri değil story'leri tutar (URL'ler pre-filter için ayrıca tutulur). Devam eden bir story yalnızca somut yeni bir gelişme varsa bültene tekrar girer. Discovery lane için gösterilen repo'lar da burada tutulur.

Aynı SQLite şemasının iki backend'i vardır: lokal dosya ve S3 (`If-Match` conditional upload ile tek writer güvencesi). Detay: `aws-altyapi.md`.

## Güvenilirlik

Durum: hepsi deploy edildi ve çalışıyor (10 Aralık); alarm e-postası aboneliği onaylı. Detay: `aws-altyapi.md` → Uygulama durumu.
- **Dead man's switch:** 08:30'da çalışan `healthcheck` job'ı (`jobs.run_healthcheck`) bugünün başarılı `daily` run kaydı yoksa Boran'ın özel chat'ine Telegram uyarısı gönderir.
- **Lambda `Errors` alarmı → SNS e-posta:** Healthcheck aynı image'da çalıştığı için image ya da function tamamen bozulduğunda bu alarm yakalar.
- **Hata bildirimi:** `healthcheck` dışındaki bir job hata verirse `cli.run_job` admin chat'e Telegram uyarısı gönderir.

## Tasarım kısıtları
- Sabit pipeline, agent loop yok.
- Tüm adaylar tek LLM call'unda cluster'lanır ve puanlanır.
- Model yalnızca boyut score'larını ve tag'leri üretir; toplamı, elemeleri, threshold'u ve kotaları kod hesaplar. Weight'ler config'te.
- Full-text yalnızca seçilenler için çekilir.
- **"HN'de çok konuşulanlar" LLM'siz:** ranking'in hiçbir olaya almadığı adaylardan HN puanı 1.000 ve üstü olanlar (en fazla 3) bültene başlık + link olarak girer (`scoring.yaml` → `popular_omitted`). Gösterilen URL gönderilmiş sayılır. Gerekçe: `siralama-rubrigi.md` → Atlanan adaylar.
- LLM call bütçesi: günde 2 + haftada 1 (discovery). Bu yüzden self-consistency ranking (birden fazla ranking call'u, median) seçilmedi.
- Maliyet kullanıcı sayısından bağımsız.

## Kod haritası
| Yol | İçerik |
| --- | --- |
| `src/feedmemore/pipeline/ranking.py` | Ranking prompt'ları ve call'u |
| `src/feedmemore/pipeline/summarize.py` | Summarization prompt'ları ve call'u |
| `discovery.py` | Discovery lane aday toplama |
| `discovery_select.py` | Discovery lane LLM seçimi |
| `config/discovery_profile.md` | Discovery'ye özel okur tercihi |
| `config/discovery.yaml` | Discovery sorguları, velocity threshold'ları, kotalar |
| `config/scoring.yaml` | Weight'ler, threshold, `max_items`, kotalar |
| `config/profile.md` | Okur profili (ranking ve `odak=okur` summarization'a gider) |
| `config/taxonomy.yaml` | `alt_konu` kategorileri ve kapsamları |
| `config/sources.yaml` | Source tanımları |
| `scripts/ranking_stability.py` | Aynı `candidates.json` üzerinde N ranking koşusu ile stabilite ölçümü |
| `runs/<day>/` | Tuning artifact'ları |

## Açık sorular
- Threshold ve kotaların tune'lanması (4–5 günlük dry run verisiyle): `siralama-rubrigi.md` → Açık noktalar.
- AWS açık kararları: `aws-altyapi.md` → Açık konular.
