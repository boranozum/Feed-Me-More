# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A daily tech-news bulletin pipeline. It runs at 07:30 Europe/Istanbul and sends a short bulletin to Telegram. It is a **fixed pipeline, not an agent loop**. It makes exactly 2 LLM calls a day (ranking + summarization) through Amazon Bedrock (Claude Haiku), plus 1 more on Fridays for the discovery lane. It runs as an AWS Lambda container image. The same image also works as a local CLI.

The project language is Turkish. Comments, docstrings, log messages, LLM prompts, LLM JSON keys (`olaylar`, `makale_idleri`, `alt_konu`, `gerekce`, `haberler`, `ne_oldu`, `neden_onemli` …) and some model fields (`sektorel_etki`, `gundem`, `devam_eden_hikaye`) are in Turkish. English technical terms stay untranslated. Keep this convention when editing.

## Commands

```bash
pip install -e ".[dev]"              # Python >= 3.13
ruff check .                         # lint (line-length 100; rules E,F,I,B,UP,SIM)
pytest -q                            # all tests (pythonpath=src is set in pyproject)
pytest tests/test_scoring.py::test_name   # single test

feedmemore run-daily --dry-run       # full pipeline, no Telegram send; artifacts in data/runs/<day>/
feedmemore healthcheck
feedmemore discover [--select]      # discovery lane candidates; --select adds the LLM pick (no Telegram)
feedmemore check-sources [--all]     # probe feeds; --all includes enabled: false sources
docker compose run --rm feedmemore run-daily --dry-run   # same image as Lambda, local SQLite in ./data

cd infra && pip install -r requirements.txt && CDK_DEFAULT_ACCOUNT=123456789012 python app.py   # synth check (as CI does)
```

CI (`.github/workflows/ci.yml`) runs ruff, pytest, CDK synth and a Docker build with a CLI smoke test. A push to `main` deploys `FeedMeMoreStack` via GitHub OIDC (`deploy.yml`). Scheduling lives in EventBridge Scheduler, not in GitHub Actions.

Running a real (non-test) pipeline needs AWS credentials with Bedrock access. With `FMM_DRY_RUN=true` (the `.env.example` default), nothing is sent to Telegram.

## Architecture

Entry points: `cli.py` (`feedmemore` script) and `handler.py` (Lambda, event `{"job": "daily"|"healthcheck"}`). Both call `cli.run_job`, which dispatches to `jobs.py`. If a non-healthcheck job fails, it sends a Telegram alert to the admin chat.

`jobs.run_daily` holds the whole pipeline in one store session:

1. **Idempotency guard.** If `run_status(day, "daily") == "success"`, the run is skipped. Retries are safe.
2. `sources.fetch_all` → RSS/Atom (`sources/rss.py`) and HN Algolia (`sources/hn.py`).
3. `pipeline/prefilter.py`: no LLM. URL normalization, dedup against already-sent URLs, freshness, per-source include/exclude keywords, `max_items_per_day`.
4. `pipeline/ranking.py`: one LLM call. It clusters articles into events and returns **only per-dimension scores (0–3) and tags**. The model never computes the total.
5. `pipeline/scoring.py`: code computes the `gundem` (number of independent sources), the total score, elimination rules, threshold, `max_items` and per-`alt_konu`/hype quotas. All weights live in `config/scoring.yaml`.
6. `pipeline/fulltext.py` (trafilatura) fetches the body of the best `role: text` article.
7. `pipeline/summarize.py`: one LLM call. The model may `drop` an item. Dropped items are not marked as sent.
8. `delivery/telegram.py` renders HTML and splits it to fit Telegram's message limit. Then: sent URLs are marked, stories are upserted (used for "ongoing story" detection in the next rankings), and `record_run` is written.

Every stage writes a debug/tuning artifact through `store.save_artifact(day, name, ...)` (`fetch.json`, `candidates.json`, `ranking_raw.json`, `ranking.json`, `summary.json`, `message.html`). These are the data for tuning thresholds.

**LLM layer** (`llm.py`): the `LLMClient` protocol has one method, `complete_json(system, user, max_tokens)`. `BedrockClient` uses the Converse API with temperature 0 and tolerant JSON parsing. Tests inject a `FakeLLM` that branches on the system prompt text. `run_daily(settings, now=, llm=)` accepts both for testing. Tests also monkeypatch `jobs.fetch_all` / `jobs.fetch_fulltext`.

**Store** (`store/`): one SQLite schema (`store/db.py`, `Queries`) with two backends picked by `FMM_STORE_BACKEND`:
- `local`: a file on disk; artifacts go to `data/runs/`.
- `s3`: downloads the SQLite file to `/tmp`, runs, then uploads with `If-Match: <ETag>` (or `If-None-Match: *` on the first write). A conflict raises `ConcurrentWriteError`. Single-writer safety comes from this conditional write; `reservedConcurrency` in `infra/cdk.json` is 0 (new-account quota), and setting it to 1 adds a second guard. `session(write=False)` skips the upload.

**Config**: `Settings.from_env()` reads runtime settings from `FMM_*` env vars. `AppConfig` loads the repo's `config/` directory (`FMM_CONFIG_DIR` overrides it; the Docker image copies it in):
- `sources.yaml`: only sources with `enabled: true` are fetched. `verified: false` marks a guessed URL that is still to be validated with `check-sources --all`. `role: text|signal`, `owner` (one owner's outlets count once for gündem), `counts_for_gundem: false` for aggregators like HN.
- `taxonomy.yaml`: `core` and `edge` categories. The ranking model must use these ids for `alt_konu`; unknown ids are eliminated. Edge categories need `sektorel_etki == 3`.
- `scoring.yaml`: weights, gündem buckets, threshold and quotas. The values are placeholders that still need tuning.
- `profile.md`: the personal profile injected into the ranking prompt.

Secrets come from a single JSON SecureString in SSM (`FMM_SECRETS_PARAMETER`) on AWS, or from env vars / `.env` locally (`config.load_secrets`).

**Discovery lane** (`discovery.py`, plan in `docs/discovery-yol-haritasi.md`): the Friday "Haftanın araçları" section. `collect_candidates` (no LLM) builds a shortlist from GitHub Search and Show HN: cheap elimination, star velocity from GitHub's `stargazers/history` endpoint, per-group quotas, README excerpts. Settings live in `config/discovery.yaml`; `feedmemore discover` runs it alone and writes `discovery_candidates.json` (needs `github_token`). `discovery_select.py` (one LLM call) scores the shortlist against `config/discovery_profile.md`; code applies minimums, group quota and `max_tools` (`feedmemore discover --select`, artifact `discovery_ranking.json`; stability: `scripts/discovery_stability.py`). `run_daily` calls `jobs._weekly_tools` on `FMM_DISCOVERY_WEEKDAY` in a separate thread with a time limit: a discovery failure must never block the news; it is recorded as `discovery_error` and alerted to the admin chat. Shown repos go to `shown_repos` and are not suggested again.

**Brand** (`brand/`): the logo kit. `brand/build.py` generates every SVG from code, including `src/feedmemore/assets/` (favicon and header logo for the `message.html` preview, chip images for the admin alerts). `brand/render.sh` re-renders the PNGs. Admin alerts go out with `send_photo` and fall back to text if that fails. `brand/GUIDELINES.md` covers usage.

**Infra** (`infra/`, CDK Python): `FeedMeMoreStack` has the Docker Lambda, the S3 state bucket (versioned; `runs/` expires after 180 days), EventBridge Scheduler schedules for daily and healthcheck (Istanbul timezone), an error alarm and a monthly budget. `GithubOidcStack` is deployed once by hand. Tunables are context values in `infra/cdk.json`.

## Design docs

`docs/` holds the design docs (in Turkish). Code comments point to them:
- `mimari.md`: architecture, pipeline steps, summarization rules, discovery lane, design constraints.
- `siralama-rubrigi.md`: ranking rubric, calibration examples, scoring formula, stability measurements.
- `konu-kapsami.md`: taxonomy (core/edge/excluded), `user_behavior` definition, quotas.
- `kaynak-listesi.md`: source selection criteria and per-source status/reasons.
- `aws-altyapi.md`: AWS decisions, Bedrock quota status, IAM, cost.

The docs explain decisions and their reasons. Code and `config/` are authoritative where they differ (the prompts in `ranking.py`/`summarize.py` especially). Status notes in the docs ("not implemented yet" etc.) can lag the code; verify before relying on them.
