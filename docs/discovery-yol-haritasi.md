# Discovery lane — Yol haritası

Son güncelleme: 22 Aralık 2026. Durum: Faz 1–3 kodu tamam; ilk canlı Cuma run'ı bekleniyor.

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
- [x] GitHub fine-grained token oluştur: yalnızca public repo okuma, ek izin yok. Lokalde `.env`, AWS'de SSM `/feedmemore/secrets` içindeki `github_token` (22 Aralık'ta eklendi). Token'sız limit saatte 60 istek, yetmez. Lokaldeki token'ın son kullanma tarihi: 22 Mart 2027.

### Faz 1 — Aday toplama (LLM'siz)
- [x] `config/discovery.yaml` (sorgular, gruplar, threshold'lar, kotalar) ve `AppConfig.discovery`.
- [x] `sources/github.py`: search, history, README. Rate limit ve tek repo hatası o repo'yu atlar.
- [x] `discovery.py`: adım 1–5; `discovery_candidates.json` artifact'i (eleme nedenleriyle).
- [x] `feedmemore discover` CLI komutu: haber pipeline'ı ve LLM olmadan aday listesini üretir. Tuning bununla yapılır.
- [x] Testler: velocity hesabı (içinde bulunulan haftanın gelecek günleri 0 geliyor), grup kotası, eleme kuralları, API hatası.

**Bitti sayılır:** gerçek veride kısa liste elle okunduğunda profile uyan en az 5 repo içeriyor. İçermiyorsa Faz 2'den önce sorgular değiştirilir.

**İlk deneme (22 Aralık, `gh` oturumuyla):** 1.070 aday → 48'lik kısa liste, 30 sn, hata yok. Aynı gün `.env`'deki token'la: aynı sayılar, 24 sn. Profile uyan örnekler: `sudiptacmd/homedroid`, `Goblinmine/homelab-diagram`, `alibaba/open-code-review`, `backnotprop/plannotator`, `yagobski/agentleak`, `future-agi/future-agi`. En zayıf grup `agent_tools`. Topic spam'i yapan şüpheli repo'lar da geçiyor (ör. LLM topic'li bir dosya kurtarma aracı).

### Faz 2 — Seçim ve yazım
- [x] `discovery_select.py`: tek LLM call. Model `profil_uyumu`, `kullanilabilirlik`, `ozgunluk` (0–3), `supheli` ve metni üretir; alt sınır, toplam, grup kotası ve seçim kodda. URL ve repo adı adaydan gelir.
- [x] `config/discovery_profile.md`: okur tercihi, Boran'ın 22 Aralık listesindeki notlarından. `profile.md` iş odaklı olduğu için araç zevkini kapsamıyordu.
- [x] Topic spam kuralı: tanınmış ürün adlarını kullanan sahte yazılım repo'ları (`beginner-x`, `x-tutorial`...) LLM'siz elenir. 22 Aralık havuzunda 20 repo.
- [x] README'deki performans iddiaları (yüzde, "x kat") prompt'a girmeden atılır; model kurala rağmen kopyalıyordu.
- [x] `feedmemore discover --select`, `discovery_ranking.json`, `scripts/discovery_stability.py`.
- [x] `parse_json` fazladan virgülü tolere eder (ölçümlerde bir koşuyu düşürdü); Bedrock read timeout uzatıldı.

**Ölçüm (22 Aralık, Haiku 4.5, 5'er koşu):**

| Liste | Modal seçim | Ort. Jaccard | Her koşuda seçilen |
| --- | --- | --- | --- |
| Notlu liste (48 repo) | 3/5 | 0,52 | `gstack` |
| Prompt'un görmediği liste (38 repo) | 3/5 | 0,62 | `hotato` |

"İlgimi çekmedi" ya da "güvenilir değil" notlu hiçbir repo seçilmedi. Koşu başına ~35k input, ~6k output token ve ~40 sn. Değişkenlik eşit puanlı repo'lardan geliyor: çok sayıda aday 11 puanda toplanıyor ve velocity belirleyici oluyor.

**Denenip bırakılan:** "Önce ilgisini çekmeyenlere bak" ve "3 yalnızca sevdiği türlere" kuralı. En beğenilen repo'yu eledi ve modelin `supheli`yi ilgisizlik için kullanmasına yol açtı.

**Bilinen kusurlar:** beğenilen `unslop-anything` ve `tern` düşük puanlanıyor; metinlerde ara sıra yazarın kimliği ya da okurun ilgisi geçiyor.

### Faz 3 — Bültene bağlama
- [x] `run_daily`: Cuma günü `jobs._weekly_tools` (toplama + seçim), bültenin sonunda "🧰 Haftanın araçları". Uygun araç yoksa bölüm çıkmaz.
- [x] Hata izolasyonu: discovery ayrı thread'de, 240 sn sınırla çalışır. Hata ya da takılma haberleri durdurmaz; `discovery_error` run özetine yazılır, admin'e uyarı gider, gün `success` kalır.
- [x] Gönderimden sonra `mark_repo_shown`; dry run'da yazılmaz.
- [x] Araçlarda "Neden ilginç" etiketi, repo yaşı ve star sayısı.
- [x] Birden fazla AI aboneliğini havuzlayan araçlar ayrı bir `abonelik_havuzu` alanıyla elenir (sağlayıcı şartlarına uygunluğu belirsiz). `supheli` tanımına eklemek 5 koşunun hiçbirinde işe yaramadı.
- [x] Bedrock: read timeout 120 sn, en fazla 3 deneme.
- [x] Testler ve dokümanlar.
- [ ] Deploy sonrası ilk Cuma run'ı: bölüm geldi mi, süre ne kadar (CloudWatch `REPORT` satırı).

Elle deneme: `FMM_DISCOVERY_WEEKDAY=<bugün, 0 = Pazartesi> feedmemore run-daily --dry-run`.

### Faz 4 — Tuning (ilk 3–4 Cuma'dan sonra)
- [ ] Velocity threshold'u, grup kotaları ve skor alt sınırlarını artifact'lere bakarak ayarla.
- [ ] Gerekirse: MCP Registry, skill repo'larının Atom feed'leri, daha önce gösterilmiş bir repo'nun büyük sürümle geri dönmesi.

## Riskler
- **Şişirilmiş star'lar:** velocity satın alınabilir. Kullanılabilirlik skoru ve düşük alt sınır etkiyi azaltır, tamamen önlemez.
- **Yeni repo güvenliği:** bülten yeni ve denetlenmemiş kod önerir. Repo yaşı ve star sayısı metinde gösterilebilir (Faz 2'de karar).
- **Model değişimi:** Haiku 5.5 kotası gelince seçim stabilitesi yeniden ölçülür.
