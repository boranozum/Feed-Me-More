<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo/fmm-horizontal-reversed.svg">
    <img alt="Feed Me More" src="brand/logo/fmm-horizontal.svg" width="520">
  </picture>
</h1>

Her sabah 07:30'da (Europe/Istanbul) kısa ve akılda kalıcı teknoloji haberlerini Telegram'a gönderen pipeline.

```
Scheduler → Fetch → Pre-filter (LLM'siz) → LLM ranking → Full-text fetch → LLM summarization → Telegram
                         ↑                      ↑                                                    │
                         └──── story store (SQLite, S3 üzerinde) ◄───────────────────────────────────┘
```

Sabit bir pipeline, agent loop yok: günde 2 LLM call (ranking + summarization), Cuma günleri
discovery lane için +1. Toplam score'u kod hesaplar; weight'ler ve threshold'lar `config/` altında.

## Yapı

| Yol | İçerik |
|---|---|
| `src/feedmemore/` | Python paketi: sources, pipeline (prefilter, ranking, scoring, summarize), store, delivery, CLI, Lambda handler |
| `config/sources.yaml` | Source listesi (`verified: false` olanlar henüz kapalı) |
| `config/taxonomy.yaml` | Konu kapsamı: core ve edge kategoriler (`alt_konu` kapalı listesi) |
| `config/scoring.yaml` | Weight'ler, gündem bucket'ları, threshold, kotalar |
| `config/profile.md` | Kişisel etki profili (ranking prompt'una gider) |
| `infra/` | AWS CDK (Python): `FeedMeMoreStack`, `GithubOidcStack` |
| `brand/` | Logo kiti: SVG master'lar (`build.py` ile üretilir), Telegram avatarı, web ikonları, kullanım kılavuzu |
| `.github/workflows/` | CI (lint, test, synth, image build) ve deploy (OIDC + `cdk deploy`) |

## Lokal çalıştırma

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest

cp .env.example .env   # Telegram bilgileri; FMM_DRY_RUN=true iken mesaj gönderilmez
feedmemore discover                # discovery adayları (LLM ve Telegram yok; GITHUB_TOKEN gerekir)
feedmemore check-sources --all     # feed'leri doğrula (verified: false olanlar dahil)
feedmemore run-daily --dry-run     # data/runs/<gün>/ altında candidates, ranking, message.html
```

Docker ile (Lambda image'ının aynısı):

```bash
docker compose run --rm feedmemore run-daily --dry-run
```

Bedrock çağrısı için lokal AWS kimlik bilgileri ve Claude Haiku 5.5 model erişimi gerekir.

## AWS'ye ilk kurulum

1. **CDK bootstrap** (hesap/region başına bir kez):
   ```bash
   cd infra && pip install -r requirements.txt
   cdk bootstrap aws://<ACCOUNT_ID>/eu-central-1
   ```
2. **Bedrock model erişimi:** konsoldan Claude Haiku 5.5 erişimini aç (eu-central-1).
3. **Secret'lar** (CloudFormation SecureString oluşturamadığı için elle):
   ```bash
   aws ssm put-parameter --name /feedmemore/secrets --type SecureString --value '{
     "telegram_bot_token": "...",
     "telegram_bulletin_chat_id": "...",
     "telegram_admin_chat_id": "...",
     "github_token": "..."
   }'
   ```
4. **GitHub OIDC role** (bir kez, elle):
   ```bash
   cdk deploy GithubOidcStack
   ```
   Çıktıdaki `DeployRoleArn` değerini repo'da `AWS_DEPLOY_ROLE_ARN` secret'ı olarak kaydet.
   Alarm ve bütçe e-postaları için `ALERT_EMAIL` repository variable'ını tanımla.
   Role yalnızca `production` environment'ındaki job'lara güvenir: environment'ı oluştur ve
   "Deployment branches" ayarını yalnızca `main` yap.
   ```bash
   gh api -X PUT repos/<owner>/<repo>/environments/production
   ```
5. **Deploy:** `main`'e push → `Deploy` workflow'u `cdk deploy FeedMeMoreStack` çalıştırır.

### Notlar

- `infra/cdk.json`'da `"reservedConcurrency": 0` (reserve yok) ile başlıyor, çünkü yeni AWS
  hesaplarında concurrency kotası (10) reserve etmeye izin vermiyor. Tek writer garantisini
  S3 conditional write (`If-Match`) veriyor; kota yükseltildiğinde `1` yapmak ikinci koruma ekler.
- `daily` job idempotent: bugünün bülteni gönderildiyse retry'lar atlanır.
- `healthcheck` 08:30'da çalışır; bugünün başarılı run'ı yoksa admin chat'e uyarı atar.

## Durum

- [x] Haber pipeline'ı: fetch (RSS/Atom, HN), pre-filter, ranking, scoring/selection, summarization, Telegram
- [x] Store: lokal SQLite ve S3 (conditional write), run arşivi
- [x] AWS stack, CI/CD
- [ ] Source URL'lerinin doğrulanması (`check-sources --all`) ve açılması
- [ ] Discovery lane: aday toplama hazır (`feedmemore discover`), LLM seçimi ve bültene bağlama kaldı (`docs/discovery-yol-haritasi.md`)
- [ ] OSV stack watcher
- [ ] İlk günlerin verisiyle threshold ve kota tune'lama
