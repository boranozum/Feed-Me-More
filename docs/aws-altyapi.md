# Feed Me More — AWS altyapısı (v1)

Son güncelleme: 9 Aralık 2026

Mimari: `mimari.md` · Diyagram: https://claude.ai/artifact/5KnyLA2YTJ4cpJ1w2n74Vs

## Kararlar
| Konu | Karar |
|---|---|
| Çalışma ortamı | AWS: Lambda (container image) + EventBridge Scheduler + S3'te SQLite |
| LLM erişimi | Amazon Bedrock, Claude Haiku 5.5, IAM ile (API key yok). Quota gelene kadar lokal dry run'lar Haiku 4.5 ile (bkz. Bedrock quota durumu) |
| Inference profile | `global.` (9 Aralık'ta `eu.` test edildi, stabilite kazancı yok) |
| Teslim saati | 07:30 `Europe/Istanbul` |
| Repo | GitHub |
| CI/CD | GitHub Actions — yalnızca push/PR ile tetiklenen test ve deploy; zamanlama EventBridge Scheduler'da (Actions'ın schedule trigger'ı kullanılmıyor) |
| IaC | AWS CDK (Python) |

## Uygulama durumu (9 Aralık)
- Bütün iş `feat/initial-skeleton` branch'inde (`main`'in 8 commit önünde; son 5'i push edilmedi). `main`'e merge deploy'u tetikler.
- `healthcheck` job'ı ve 08:30 schedule'ı, Lambda `Errors` alarmı → SNS topic ve aylık budget kodda ve CDK'da var.
- E-posta tarafı henüz bağlı değil: SNS e-posta aboneliği ve budget yalnızca `alertEmail` context'i verildiğinde oluşur. Deploy workflow'u bunu GitHub Actions variable'ı `ALERT_EMAIL`'dan geçirir; bu variable henüz tanımlı değil. Tanımlanmazsa alarm kimseye ulaşmaz ve budget hiç oluşmaz.
- Deploy için GitHub'da `AWS_DEPLOY_ROLE_ARN` secret'ı da henüz yok; merge'den önce `GithubOidcStack` deploy edilip secret tanımlanmalı.

## Bedrock quota durumu
- Haiku 5.5 quota'sı (L-F26CA8D1, eu-central-1) hesapta 0; varsayılan 10M.
- Service Quotas API varsayılanın altındaki bir quota'yı artıramıyor, bu yüzden AWS support case açıldı.
- Deploy edilen Lambda Haiku 5.5'te kalır; IAM policy o modelle sınırlı.
- Lokal dry run'lar `global.anthropic.claude-haiku-4-5-20251001-v1:0` ile yapılıyor (5M token/dk quota zaten var).
- Quota gelince `scripts/ranking_stability.py` Haiku 5.5 üzerinde tekrar çalıştırılmalı; threshold'a ancak ondan sonra güvenilir.

## Hedefler
- Maliyet: LLM token'ları dışında pratikte $0/ay
- Güvenilir sabah teslimi; atlanan çalışma sessiz kalmaz
- Taşınabilirlik: aynı container image ileride home lab'de cron ile çalışabilir
- SAA çalışmasına pratik değer; operasyon yükü minimum

## Bileşen haritası

| Katman | Servis | Detay |
|---|---|---|
| Compute | AWS Lambda (container image, Python 3.13 base image) | Tek image, tek function; event payload'ı job'ı seçer. Timeout 10 dk (üst sınır 15 dk), memory 1024 MB. Hedef: **reserved concurrency = 1** → aynı anda tek çalışma. Yeni hesabın concurrency kotası yüzünden şu an kapalı (`infra/cdk.json` → `reservedConcurrency: 0`); tek writer güvencesi şimdilik yalnızca S3 `If-Match` |
| Image registry | Amazon ECR | Image CDK'nın bootstrap asset repo'suna gider (`DockerImageCode.from_image_asset`). Lifecycle policy yok; eski image'lar birikir |
| Scheduler | EventBridge Scheduler | IANA time zone `Europe/Istanbul` (DST'yi kendisi yönetir), flexible time window OFF, retry policy: en fazla 2 retry, event yaşı en fazla 1 saat. Lambda async invoke'u ayrıca 1 retry yapar |
| State | S3 bucket + SQLite dosyası | Detay aşağıda |
| Secrets | SSM Parameter Store, standard `SecureString` | Ücretsiz; Telegram bot token ve GitHub token tek JSON parametrede (tek decrypt call). Bedrock IAM ile çalıştığı için LLM key'i yok |
| LLM | Amazon Bedrock, Claude Haiku 5.5 | Inference profile: `global` (taban fiyat). Bölgesel profile'lar (`eu` vb.) yaklaşık %10 pahalı; haber verisi public olduğu için data residency gerekmiyor |
| Observability | CloudWatch Logs + Alarm + SNS | Log retention 14 gün; Lambda `Errors` alarmı (5 dk'da ≥1 hata) → SNS topic → e-posta (abonelik `alertEmail` ile) |
| Maliyet koruması | AWS Budgets | Aylık $5 (`budgetUsd`), gerçekleşen harcama %80'i geçince e-posta. Yalnızca `alertEmail` verildiğinde oluşturulur |
| Region | eu-central-1 | |

## Job'lar ve schedule'lar

| Schedule (Europe/Istanbul) | Event | Ne yapar | Durum |
|---|---|---|---|
| Her gün 07:30 | `{"job": "daily"}` | Haber pipeline'ı + discovery fetch (star snapshot'ları). Cuma ise ayrıca weekly discovery ranking ve "Haftanın araçları" bölümü | Haber pipeline'ı var; discovery stub |
| Her gün 08:30 | `{"job": "healthcheck"}` | Dead man's switch: store'da bugünün başarılı `daily` run kaydı yoksa Boran'ın özel chat'ine Telegram uyarısı | Var (`jobs.run_healthcheck`) |

`daily` job'ı bir idempotency guard ile başlar: bugünün `daily` run'ı `success` ise çalışmaz. Bu, Scheduler retry'larının ya da elle tetiklemenin aynı bülteni iki kez göndermesini engeller. Dry run'lar guard'ı atlar.

İki katmanlı alarm: healthcheck pipeline'ın sessizce atlanmasını yakalar; CloudWatch `Errors` alarmı → SNS e-posta, image ya da function tamamen bozulduğunda (healthcheck de aynı image'da çalıştığı için) yakalar.

## State: S3 üzerinde SQLite

```
s3://feedmemore-state/
  state/feedmemore.sqlite          # story store, URL'ler, star snapshot'ları, run kayıtları
  runs/YYYY-MM-DD/                 # debug ve tuning arşivi
    fetch.json                     #   fetch çıktısı
    candidates.json                #   pre-filter sonrası adaylar
    ranking_raw.json               #   ham LLM ranking çıktısı + _dogrulama (clustering ihlalleri)
    ranking.json                   #   sanitization ve scoring sonrası
    summary.json                   #   LLM summarization çıktısı (drop_nedeni dahil)
    message.html                   #   Telegram'a giden mesaj
```

Çalışma akışı:
1. `GetObject` → `/tmp/feedmemore.sqlite`, ETag saklanır
2. Pipeline çalışır, SQLite'a yazar
3. `PutObject` + `If-Match: <ETag>` (S3 conditional write) → arada başka bir yazma olduysa 412 ile başarısız olur ve üzerine yazılmaz

Dry run'da 3. adım yapılmaz: session commit ve upload edilmez, artifact'lar yine yazılır.

Ek korumalar: bucket versioning açık, noncurrent version'lar lifecycle ile 30 günde silinir. `runs/` altındaki dosyalar 180 günde silinir. `runs/` arşivi threshold ve kota tune'lamasının ham verisi olur.

Neden DynamoDB değil: SQLite home lab'e birebir taşınır, lokal geliştirmede aynı dosya kullanılır; günde tek writer olduğu için S3 üzerinde dosya yeterli.

## Telegram teslimi
- `sendMessage`, `parse_mode=HTML`
- Mesaj sınırı 4096 karakter (entity parsing sonrası). Render edilen mesaj sınıra göre bölünür ve parçalar sırayla gönderilir
- Ana bülten: kanal ya da grup; healthcheck ve hata uyarıları: Boran'ın özel chat'i

## IAM (least privilege)
- **Lambda execution role:** `s3:GetObject`/`s3:PutObject` yalnızca state bucket'ında; `ssm:GetParameter` yalnızca `/feedmemore/*`; ilgili KMS decrypt; `bedrock:InvokeModel` yalnızca Haiku 5.5 inference profile'ı; CloudWatch Logs
- **Scheduler role:** yalnızca bu function için `lambda:InvokeFunction`
- **Deploy role:** GitHub Actions için OIDC ile assume edilen role; trust policy repo ve branch ile sınırlı; uzun ömürlü access key yok

## Kod yapısı ve taşınabilirlik
- Pipeline düz bir Python paketi + CLI: `feedmemore run-daily`, `feedmemore healthcheck`. Kaynak kontrolü için `check-sources --all`
- Lambda handler bu CLI'ın ince bir sarmalayıcısı; storage bir interface arkasında (`S3SqliteStore` / `LocalSqliteStore`)
- Lokal geliştirme: aynı image Docker Compose ile, lokal SQLite dosyası ve `.env` ile
- Home lab'e geçiş: aynı image + cron/systemd timer + `LocalSqliteStore`

## CI/CD (GitHub Actions)
- PR: lint + test
- `main`'e merge: test → `cdk deploy` (image'ı build edip ECR'a push eder)
- AWS kimlik doğrulaması OIDC ile (`AWS_DEPLOY_ROLE_ARN` secret'ı); alarm e-postası `ALERT_EMAIL` variable'ından `--context alertEmail` ile geçer

## Tahmini maliyet
| Kalem | Beklenti |
|---|---|
| Lambda, EventBridge Scheduler | Always-free tier içinde |
| SSM Parameter Store (standard) | Ücretsiz |
| S3, ECR | Birkaç MB–yüz MB; ihmal edilebilir |
| CloudWatch Logs | Retention ayarıyla ihmal edilebilir |
| Bedrock (Haiku 5.5, `global`) | $0.10 / $0.50 per 1M token (≤100K prompt); günde 2 + haftada 1 call → aylık cent seviyesi |

İlk tam dry run (prompt çalışmasından önce, Haiku 4.5): iki call toplamında yaklaşık 14.9K input ve 5.5K output token. Haiku 5.5 fiyatıyla bu, günde yarım cent'in altında.

## Açık konular
- Haiku 5.5 quota'sı için AWS support case'i
- Merge'den önce: GitHub'da `ALERT_EMAIL` variable'ı ve `AWS_DEPLOY_ROLE_ARN` secret'ı. İlk deploy'dan sonra SNS abonelik e-postası onaylanmalı
- Reserved concurrency: concurrency kotası artınca `reservedConcurrency: 1`
- ECR'da eski image'lar için lifecycle policy (bootstrap asset repo'su paylaşımlı olduğu için ayrı bir repo gerekebilir)
