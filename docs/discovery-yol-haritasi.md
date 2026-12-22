# Discovery lane — Yol haritası

Son güncelleme: 22 Aralık 2026. Durum: Faz 1 tamam ve gerçek token'la denendi; sırada Faz 2. SSM'e token eklenmesi Faz 3'ten önce gerekli.

Hedef: Cuma bülteninde, profile uyan ve pratikte kullanılabilen 2–3 araçlık "Haftanın araçları" bölümü. LLM bütçesi değişmez (haftada +1 call). Discovery hatası haber bültenini engellemez.

## Ölçümler (22 Aralık, canlı API)

| Konu | Sonuç | Plana etkisi |
| --- | --- | --- |
| `GET /repos/{owner}/{repo}/stargazers/history` | Var ve çalışıyor. Haftalık gruplar içinde günlük star sayılarını veriyor | Star velocity geçmişe dönük okunabiliyor; günlük snapshot ve cold start çözümü gereksiz |
| GitHub Search (8 sorgu, sorgu başına ilk 100) | 591 tekil repo | Aday havuzu için tek başına yeterli |
| Star velocity (en çok star'lı 120 repo, yaklaşık son 6 gün) | ≥100: 72 repo, ≥300: 39, ≥500: 28, ≥1000: 16 | Threshold için başlangıç noktası: 100 |
| Velocity sıralamasının içeriği | İlk 30'un büyük kısmı video, animasyon, Blender ve oyun araçları | Velocity tek başına seçim yapamaz; alt sınır olarak kullanılır, seçimi profil uyumu yapar |
| History call süresi | `gh` CLI ile sıralı 120 call 74 sn | Lambda timeout'u (10 dk) içinde; httpx ile yeniden ölçülecek |
| MCP Registry (21 Aralık'tan beri güncellenenler) | 45 sayfa, 4.441 server, 2.347 tekil GitHub repo'su; star bilgisi yok | İlk sürüm için fazla gürültülü ve pahalı |
| HN Show HN (7 gün, >20 puan) | 30 sonuç, 9'u GitHub repo'su | Ucuz; topic'i olmayan repo'ları yakalar |

## Mevcut tasarımdan sapmalar (22 Aralık'ta onaylandı)

1. **Günlük snapshot yok, bütün iş Cuma günü yapılır.** `collect_daily`, `star_snapshots`, `record_star_snapshot` ve `star_delta` kaldırıldı. Haftanın diğer günleri pipeline'a dokunulmaz.
2. **MCP Registry ilk sürümde yok.** MCP server'lar `topic:mcp-server` ile zaten geliyor. Kapsama açığı görülürse Faz 4'te eklenir.

## Akış (yalnızca Cuma)

1. **Fetch:** `config/discovery.yaml`'daki GitHub Search sorguları + Show HN'deki GitHub linkleri.
2. **Ucuz eleme (kod):** tekilleştirme, daha önce gösterilenler (`shown_repos`), fork/arşivlenmiş repo'lar, lisanssız repo'lar, exclude keyword'leri.
3. **Velocity (kod):** kalanlar için history call'u; son 7 tam gün toplamı threshold'un altındaysa elenir.
4. **Kısa liste (kod):** sorgu grubu başına kota ile en fazla ~40 repo. Kota olmazsa video/3D araçları listeyi doldurur.
5. **README:** kısa listedekilerin README'sinin ilk ~1.500 karakteri.
6. **Tek LLM call:** model repo başına `profil_uyumu` ve `kullanilabilirlik` (0–3) ile `ne_oldu` / `neden_onemli` metnini döndürür. Seçimi kod yapar: alt sınırlar, toplam, en fazla 3 araç. Uygun araç yoksa bölüm hiç çıkmaz.
7. **Delivery:** mevcut `Bulletin.tools`. Gönderimden sonra `mark_repo_shown`.

## Fazlar

Her faz ayrı bir PR.

### Faz 0 — Hazırlık
- [x] Yukarıdaki iki sapmayı onayla.
- [ ] GitHub fine-grained token oluştur: yalnızca public repo okuma, ek izin yok. Lokalde `.env`, AWS'de SSM `/feedmemore/secrets` içindeki `github_token` (şu an boş). Token'sız limit saatte 60 istek, yetmez. Lokaldeki token'ın son kullanma tarihi: 22 Mart 2027.

### Faz 1 — Aday toplama (LLM'siz)
- [x] `config/discovery.yaml` (sorgular, gruplar, threshold'lar, kotalar) ve `AppConfig.discovery`.
- [x] `sources/github.py`: search, history, README. Rate limit ve tek repo hatası o repo'yu atlar.
- [x] `discovery.py`: adım 1–5; `discovery_candidates.json` artifact'i (eleme nedenleriyle).
- [x] `feedmemore discover` CLI komutu: haber pipeline'ı ve LLM olmadan aday listesini üretir. Tuning bununla yapılır.
- [x] Testler: velocity hesabı (içinde bulunulan haftanın gelecek günleri 0 geliyor), grup kotası, eleme kuralları, API hatası.

**Bitti sayılır:** gerçek veride kısa liste elle okunduğunda profile uyan en az 5 repo içeriyor. İçermiyorsa Faz 2'den önce sorgular değiştirilir.

**İlk deneme (22 Aralık, `gh` oturumuyla):** 1.070 aday → 48'lik kısa liste, 30 sn, hata yok. Aynı gün `.env`'deki token'la: aynı sayılar, 24 sn. Profile uyan örnekler: `sudiptacmd/homedroid`, `Goblinmine/homelab-diagram`, `alibaba/open-code-review`, `backnotprop/plannotator`, `yagobski/agentleak`, `future-agi/future-agi`. En zayıf grup `agent_tools`. Topic spam'i yapan şüpheli repo'lar da geçiyor (ör. LLM topic'li bir dosya kurtarma aracı).

### Faz 2 — Seçim ve yazım
- [ ] Prompt ve skor kuralları (`summarize.py`'deki doğruluk ve üslup kuralları geçerli). README güvenilmeyen metindir: model yalnızca id döndürür, URL ve repo adı koddan gelir.
- [ ] `discovery_ranking.json` artifact'i.
- [ ] Aynı aday dosyasında 5 koşuyla seçim stabilitesi ölçümü (`scripts/ranking_stability.py` benzeri).

**Bitti sayılır:** seçilen 2–3 araç koşuların çoğunda aynı ve metinlerde README'de olmayan iddia yok.

### Faz 3 — Bültene bağlama
- [ ] `run_daily`: `weekly_tools`'a `llm` ve `cfg` geçir.
- [ ] Discovery'yi kendi `try/except`'ine al: şu an buradaki bir hata bülteni gönderilmeden düşürür. Hata run özetine yazılır, admin'e kısa uyarı gider, haberler yine gönderilir.
- [ ] Gönderimden sonra `mark_repo_shown` (şu an hiçbir yerde çağrılmıyor).
- [ ] `tests/test_jobs.py`: `NOW` zaten Cuma; `FakeLLM`'e discovery dalı, hata izolasyonu ve dry run testleri.
- [ ] Uçtan uca deneme: `FMM_DISCOVERY_WEEKDAY=<bugün> feedmemore run-daily --dry-run`.
- [ ] `mimari.md`, `kaynak-listesi.md`, `aws-altyapi.md`, `README.md`, `CLAUDE.md` güncellemesi.

**Bitti sayılır:** Lambda'daki ilk Cuma run'ı bölümü gönderdi, süre 10 dakikalık timeout'un rahatça altında.

### Faz 4 — Tuning (ilk 3–4 Cuma'dan sonra)
- [ ] Velocity threshold'u, grup kotaları ve skor alt sınırlarını artifact'lere bakarak ayarla.
- [ ] Gerekirse: MCP Registry, skill repo'larının Atom feed'leri, daha önce gösterilmiş bir repo'nun büyük sürümle geri dönmesi.

## Riskler
- **Şişirilmiş star'lar:** velocity satın alınabilir. Kullanılabilirlik skoru ve düşük alt sınır etkiyi azaltır, tamamen önlemez.
- **Yeni repo güvenliği:** bülten yeni ve denetlenmemiş kod önerir. Repo yaşı ve star sayısı metinde gösterilebilir (Faz 2'de karar).
- **Model değişimi:** Haiku 5.5 kotası gelince seçim stabilitesi yeniden ölçülür.
