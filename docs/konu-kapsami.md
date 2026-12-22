# Feed Me More — Konu kapsamı (taxonomy)

Son güncelleme: 9 Aralık 2026

Mimari: `mimari.md` · Ranking rubric: `siralama-rubrigi.md`

Kategoriler `config/taxonomy.yaml`'da tanımlıdır. Ranking prompt'una `## KATEGORİLER` bölümü olarak girer: core kategoriler kapsamlarıyla birlikte, edge kategoriler "edge: yalnızca sektör geneli büyük haberler" notuyla.

Konu kapsamı üç şeyi belirler: funnel'a hangi source'ların gireceği, `alt_konu` için kapalı liste ve "sektörel etki"nin hangi sektörü kastettiği.

`alt_konu` kapalı listedir: model yalnızca aşağıdaki id'lerden birini seçer. Bir haber birden fazla kategoriye uyuyorsa en spesifik olan seçilir; vulnerability ve breach haberleri her zaman `security` olur.

## Core (normal kurallarla değerlendirilir)

| id | Kategori | Kapsam |
|---|---|---|
| `ai_llm` | AI & LLM | Modeller, agent'lar, AI tooling |
| `dev_tools` | Developer tools & languages | Python ekosistemi, framework'ler, AI coding tool'ları |
| `databases` | Databases & data infrastructure | |
| `cloud_infra` | Cloud & infrastructure | Container'lar, orchestration, cloud provider değişiklikleri |
| `security` | Security | Vulnerability'ler, breach'ler, supply chain |
| `open_source` | Open source & licensing | |
| `self_hosting` | Self-hosting & home lab | |
| `big_tech_reg` | Big Tech & regülasyon | Şirket hamleleri, M&A, AI regülasyonları |
| `user_behavior` | Tech & user behavior | Aşağıdaki tanıma göre |

### `user_behavior` tanımı
Alan geniş (ürün & tasarım: dark pattern, persuasion · AI benimseme ve güven · sosyal medya ve dikkat ekonomisi), ama haber formatıyla daraltılır. Yalnızca şunlar girer:
- **Yeni veri:** teknoloji kullanımına dair büyük araştırma ya da anketler
- **Yaptırım ve regülasyon:** dark pattern'lere ve manipülatif tasarıma karşı cezalar, yasal düzenlemeler
- **Ürün kararları:** kullanıcı davranışına dayanan büyük platform değişiklikleri

Yeni veri içermeyen yorum ve deneme yazıları, pop-psychology içerikleri girmez.

## Edge (yalnızca sektörel etki 3 ise girer)
`gaming`, `crypto`, `fintech`, `mobile_dev`, `frontend_dev`, `hardware_chips`, `consumer_tech`, `science_space`, `startup_funding`

Eleme scoring adımında kodla yapılır (bkz. `siralama-rubrigi.md` → Eleme kuralları).

## Excluded (bültene girmez)
Ürün review'ları, deal ve indirim haberleri, listicle'lar ("en iyi 10 ...").

Bu içerikler fetch edilebilir; iki yerde elenir: pre-filter'daki source bazlı exclude keyword'leri ve ranking prompt'u (model bunları hiç döndürmez).

## Kota
Her `alt_konu` için bülten başına en fazla 2 haber (`ai_llm` dahil): `config/scoring.yaml` → `per_category_quota: 2`. İstisna `security`: 3 (`category_quota_overrides`), çünkü kota 2 iken 15–22 Aralık 2026'da 8 günün 4'ünde threshold üstü açıklar kesildi. 4–5 günlük dry run verisiyle tune'lanacak.

Karar (2026-12-22): `bleepingcomputer`'ın `max_items_per_day` değerini düşürmek yerine `security` kotası 3'e çıkarıldı.
