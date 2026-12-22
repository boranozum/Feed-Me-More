# Feed Me More — Ranking rubric (v2)

Son güncelleme: 9 Aralık 2026

Mimari: `mimari.md` · Konu kapsamı: `konu-kapsami.md`

Prompt'ların kendisi `src/feedmemore/pipeline/ranking.py`'dadır ve tek doğru kaynak odur. Bu doküman kuralları ve gerekçelerini anlatır.

## Değerlendirme ilkeleri
- İki seviye: "bu haber iyi mi?" (cluster düzeyi) ve "bu bülten iyi mi?" (set düzeyi).
- Değerlendirme birimi makale değil, olaydır. Makaleler önce cluster'lanır.
- Etki iki eksenlidir ve "veya" mantığıyla birleşir: sektörde büyük etki yaratan haber, kişisel etkisi düşük olsa da bültene girebilir.
- Hype ceza değil, tag'dir: gündem değeri yüksekse haber girer; ceza kaynağa uygulanır (cluster'dan en sakin anlatım seçilir) ve sunum şüpheci olur ("neden herkes konuşuyor, gerçekte ne var").
- Devam eden story'ler yalnızca somut yeni bir gelişme varsa tekrar girer.
- Threshold'u geçen az haber varsa bülten kısa olur; dolgu yapılmaz.

## Tasarım kararları
1. Model yalnızca boyut score'ları ve tag'ler üretir; toplamı kod hesaplar, weight'ler `config/scoring.yaml`'da.
2. Her boyut 0–3 ölçeğinde ve her seviye tanımlı.
3. Clustering ve scoring tek call'da; "kaç kaynak yazdı" sayısını kod hesaplar.
4. Clustering'i kod doğrular (bkz. Cluster sanitization). Neden: bazı koşularda model bir makale id'sini 4–6 ilgisiz olaya bağladı.
5. Prompt'ta altı kalibrasyon örneği var. Neden: koşular iki farklı kalibrasyona bölünüyordu; örnekler ikisini aynı yere çekmenin en güçlü aracıydı.

## Score boyutları (LLM)

### Sektörel etki: haberden kim etkileniyor?
Etkilenen kitleye göre verilir, haberin ne kadar konuşulduğuna göre değil.

| Score | Tanım | Örnek |
| --- | --- | --- |
| 3 | Sektör geneli; çoğu yazılım şirketi ya da geliştirici etkilenir | Milyonlarca internet'e açık sunucuyu etkileyen zero-click açık (IIS, OpenSSL ölçeği), büyük bir cloud provider'ın bölge çapında kesintisi, büyük bir AI lab'inin amiral gemisi model sürümü |
| 2 | Bütün bir alt sektör (tüm Python geliştiricileri, tüm PostgreSQL kullanıcıları, tüm Kubernetes operatörleri) | CPython ya da büyük bir framework'te breaking change, yaygın bir runtime/kütüphanede açık, büyük bir cloud provider'da fiyat değişikliği |
| 1 | Tek bir ürünün kullanıcıları ya da niş bir topluluk | Yaygın kurumsal ürünlerdeki açıklar (Ivanti, Apereo CAS, SAP, belirli bir WordPress eklenti ailesi), sektör geneline yayılmadıkça |
| 0 | Kayda değer etkisi yok | |

Kurumsal ürün açıklarının 1 alması Boran'ın kararı. Koşular tam olarak bu 1–2 sınırında ayrışıyordu.

### Kişisel etki: sıralı karar prosedürü
Profile göre, şu sırayla karar verilir:
1. Haber profildeki Stack'ten bir bileşeni (dil, framework, veritabanı, kütüphane, deploy ya da geliştirme aracı) adıyla ilgilendiriyor mu? Evet ve haber security vulnerability, breaking change, lisans değişikliği ya da EOL ise → 3. Evet ve başka türlü bir değişiklikse (yeni sürüm, özellik) → 2.
2. Değilse, profilin "İlgi" kısmındaki bir konuyla pratik ve kullanılabilir bir gelişme olarak eşleşiyor mu? → 2 (İlgi en fazla 2 verir).
3. Değilse, Stack'teki bir bileşenin komşusu mu (aynı kategoride ama kullanılmayan teknoloji: başka bir veritabanı, başka bir Linux dağıtımı, başka bir CI aracı)? → 1.
4. Hiçbiri değilse → 0. Genel AI söylemi, regülasyon çağrısı ya da şirket haberi profilde karşılığı yoksa 0'dır.

**`profil_eslesme` kuralı:** `kisisel_etki` 2 ya da 3 ise model profilde geçen eşleşen terimi profildeki yazımıyla döndürmelidir (ör. "Django", "Celery", "Claude Code", "home lab"). Terim yoksa kod `kisisel_etki`'yi 1'e düşürür (`kisisel_etki_eslesmesiz_max: 1`). Neden: yüksek kişisel etkinin adı konmuş bir gerekçesi olsun ve uydurma eşleşmeler engellensin.

### Yenilik ve somutluk

| Boyut | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Yenilik | Tekrar ya da yorum | Bilinen şeyde küçük güncelleme | Anlamlı yeni bilgi | İlk kez duyulan gelişme |
| Somutluk | Söylenti / spekülasyon | Niyet, plan, roadmap | Detayı ve tarihi belli duyuru | Çıkmış, yayımlanmış, rakam açıklanmış |

### Kalibrasyon örnekleri (prompt'taki)
Format: sektörel, kişisel, yenilik, somutluk · `profil_eslesme`
- "Django 6.1.2: SQL injection açığı için güvenlik yaması" → 2, 3, 3, 3 · "Django"
- "Celery 6.0 çıktı, Python 3.10 desteği kaldırıldı" → 1, 3, 2, 3 · "Celery"
- "Ivanti EPMM'de kimlik doğrulamasız RCE, aktif olarak istismar ediliyor" → 1, 0, 2, 3 · null
- "Homepage 2.0: self-hosted servisler için yeni dashboard sürümü" → 0, 2, 2, 3 · "self-hosting"
- "MySQL 9.5 yayımlandı" → 1, 1, 2, 3 · null
- "Bir AI CEO'su AGI'nin iki yıl içinde geleceğini söyledi" → 1, 0, 0, 0 · null (hype: true)

## Kişisel etki profili
Profil `config/profile.md`'dadır ve ranking prompt'una `## PROFİL` bölümü olarak girer. Summarization'a yalnızca `odak=okur` haberlerle birlikte gider (bkz. `mimari.md` → Summarization kuralları).

> **İş (score 3'e kadar):** Backend team lead. Python/Django tabanlı bir network monitoring ve fault management sistemi.
> Stack: Python 3.13, Django 6, DRF, Channels/WebSocket, Celery, Redis 7.4, PostgreSQL 17 + TimescaleDB, Oracle, Dgraph; network automation için Netmiko, Nornir, pysnmp, zeep. Deploy: Docker Compose. CI/CD: GitLab. Geliştirme aracı: Claude Code.
> Sorumluluklar: teknoloji seçiminin ön analizi, PR review, release zamanlamasına karar, teknik mülakat, efor tahmini, planlama ve iş dağıtımı, müşteriyle birebir iletişim.
> Score 3: bu stack'te security vulnerability, breaking change, lisans değişikliği, EOL; code review, geliştirme süreçleri ya da teknik işe alım pratiklerini değiştiren gelişmeler.
> **İlgi (en fazla score 2, yalnızca pratik ve kullanılabilir gelişmeler):** LLM benchmark'larının nasıl hesaplandığı ve evaluation yöntemleri; açık kaynak agent skill'leri ve araçları; AI agent'larla gündelik otomasyon; home lab ve self-hosting (başlangıç seviyesi, eski bir PC ile başlanacak). Araştırma makaleleri, pratik bir karşılığı yoksa score almaz.
> **Telekom sektör haberleri kişisel etki score'u almaz.** Kullanılan network automation kütüphanelerine dair haberler (release, vulnerability) bu kurala girmez.

## Tag'ler (LLM)
- `hype` (bool): söylem abartılı mı; score'u düşürmez, sunumu değiştirir.
- `alt_konu`: `konu-kapsami.md`'deki kapalı listeden bir id. Vulnerability ve breach her zaman `security`.
- `devam_eden_hikaye`: son story'lerden birinin devamıysa onun id'si, değilse null.
- `yeni_gelisme` (bool|null): devam eden story'de somut yeni gelişme var mı (yeni görüş/yorum sayılmaz).
- `en_iyi_kaynak`: olayı en sakin ve en somut anlatan makalenin id'si; yalnızca `role=text` olanlar.
- `profil_eslesme`: yukarıdaki kurala göre; `kisisel_etki` 0 ya da 1 ise null.
- `gerekce`: tek satır, Türkçe.

Konu kapsamı dışındaki içerikler (ürün review'u, deal/indirim, listicle) hiç döndürülmez.

## Cluster sanitization (kod)
Ranking çıktısı scoring'den önce doğrulanır:
- `ADAYLAR`'da olmayan ya da tekrar eden makale id'leri atılır.
- Birden fazla olaya atanmış bir makale yalnızca en küçük olayda kalır.
- İhlaller `ranking_raw.json` → `_dogrulama` altına loglanır.

## Birleştirme (kod)
```
etki    = max(sektorel, kisisel) + 0.25 × min(sektorel, kisisel)
gundem  = bağımsız kaynak sayısı 1 → 0 · 2–3 → 1 · 4+ → 2
toplam  = 3 × etki + 2 × yenilik + 1 × somutluk + gundem
```
Weight sırası (etki > yenilik > somutluk) onaylandı.

Güncel `config/scoring.yaml`:
```yaml
weights: {etki: 3, yenilik: 2, somutluk: 1}
etki_min_bonus: 0.25
kisisel_etki_eslesmesiz_max: 1   # profil_eslesme boşken cap
gundem_buckets:
  - {min_sources: 4, value: 2}
  - {min_sources: 2, value: 1}
threshold: 11            # geçici; birkaç günlük dry run sonrası tune'lanacak
max_items: 7
per_category_quota: 2    # alt_konu başına, bülten başına
category_quota_overrides: {security: 3}
hype_quota: null
```

`threshold: 11` (önceden 12): sıkılaşan rubric ile score'lar düştü. 11, 10'daki büyük beraberlik grubunun hemen üstünde kalıyor ve seçimi stabil tutuyor.

Eleme kuralları (scoring'den sonra, bülten seçiminden önce):
- Devam eden story ve yeni gelişme yok → elenir
- Somutluk 0 ve gündem 0 → elenir
- `alt_konu` edge kategorilerden biriyse ve sektörel etki 3 değilse → elenir (edge listesi `konu-kapsami.md`'de)

Bülten seçimi: score'a göre sırala → `alt_konu` başına en fazla `per_category_quota` (varsa `category_quota_overrides`) → threshold'u geçenlerden en fazla `max_items`.

## Çıktı şeması
```json
{
  "olaylar": [
    {
      "makale_idleri": ["a12", "a31"],
      "baslik": "Kısa olay başlığı (Türkçe)",
      "sektorel_etki": 0, "kisisel_etki": 0, "yenilik": 0, "somutluk": 0,
      "hype": false,
      "alt_konu": "ai_llm",
      "devam_eden_hikaye": null,
      "yeni_gelisme": null,
      "en_iyi_kaynak": "a31",
      "profil_eslesme": null,
      "gerekce": "Tek satır gerekçe"
    }
  ]
}
```

## Stabilite ölçümü
`scripts/ranking_stability.py`, aynı `candidates.json` üzerinde ranking'i N kez çalıştırıp seçimlerin ne kadar örtüştüğünü ölçer. 9 Aralık ölçümü (104 aday, 5 koşu, Haiku 4.5, `global.` profile):

| Metrik | Önce | Rubric değişikliklerinden sonra | Sonra, `eu.` profile |
| --- | --- | --- | --- |
| En yaygın seçimle eşleşen koşu | 2/5 | **4/5** | 3/5 |
| Ortalama seçim örtüşmesi (Jaccard) | 0.41 | **0.70** | 0.55 |
| Her koşuda aynı `sektorel_etki` | 12/19 | 11/11 | 11/11 |
| Her koşuda aynı `kisisel_etki` | 13/19 | 9/11 | 9/11 |
| Koşu başına düzeltilen clustering ihlali | 0–2 | 0–1 | 0–1 |

Tek günde beş koşu küçük bir örneklem; erken sayılar olarak değerlendirilmeli. Haiku 5.5'e geçince threshold'a güvenmeden önce ölçüm tekrarlanmalı; score'lar modelle kayabilir.

## Atlanan adaylar
Model, adayların çoğunu hiçbir olaya almaz ve bunlar puanlanmaz. Çoğu konu dışıdır, ama 20–21 Aralık'ta Anthropic'e yönelik geliştirici tepkisi de (HN puanı 2.171'e kadar) böyle atlandı. Şirket adı OpenAI yapılınca sonuç aynıydı (iki günde de 0/5), yani şirkete özel bir kayırma görülmedi. 15–22 Aralık verisiyle denenenler:

| Deneme | Sonuç |
| --- | --- |
| Ana prompt'a "300+ puanlıları atlama" / "topluluk tepkisi de olaydır" kuralı | Haberi yakaladı ama diğer puanları da değiştirdi: 21 Aralık'ta Keycloak açığı eşiğin altına indi. Seçim örtüşmesi eski prompt'la 0.56, eski prompt'un kendisiyle 0.77. |
| Atlanan popüler adaylar için ayrı LLM call | Diğer puanlar sabit kaldı ama tepki haberi en çok 9 aldı (threshold 11); LLM bütçesini de aşıyor. |
| LLM'siz "HN'de çok konuşulanlar" bölümü | **Seçildi.** Rubric "herkes bunu konuşuyor" bilgisini ölçmüyor; bölüm bunu puana karıştırmadan gösterir. |

Atlanan adayların tamamı `ranking_raw.json` → `_dogrulama.atlanan` altında; 500 ve üstü puanlılar log'a da yazılır.

## Açık noktalar
- Threshold, `per_category_quota` ve `hype_quota`: 4–5 günlük dry run verisiyle tune'lanacak.
- `kisisel_etki` koşular arası uyumu hâlâ 9/11.
- Sınırda `profil_eslesme`: bir koşuda Claude modelleriyle ilgili bir Anthropic politikası "Claude Code" ile eşleştirildi.
- Score'lar kaba olduğu için beraberlik oluyor (çok olay tam 10 ya da 11'de). Threshold tune'u beraberlik gruplarına takılırsa `gundem` ya da freshness gibi bir tiebreaker düşünülebilir.
