"""CLI: `feedmemore run-daily`, `feedmemore healthcheck`.

Lambda handler'ı ve lokal/home lab çalıştırma aynı fonksiyonları kullanır.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import sys

from feedmemore.config import AppConfig, Settings
from feedmemore.jobs import notify_failure, run_daily, run_healthcheck
from feedmemore.sources import check_sources

# httpx her isteği INFO'da tam URL ile log'lar; Telegram bot token'ı URL'de olduğu için
# token CloudWatch log'larına düşerdi. handler.py bu modülü import ettiği için Lambda'yı
# da kapsar.
logging.getLogger("httpx").setLevel(logging.WARNING)

JOBS = {"run-daily": ("daily", run_daily), "healthcheck": ("healthcheck", run_healthcheck)}


def run_job(job: str, settings: Settings) -> dict:
    name, fn = JOBS[job]
    try:
        return fn(settings)
    except Exception as e:
        if name != "healthcheck":
            notify_failure(settings, name, e)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="feedmemore")
    parser.add_argument("job", choices=sorted([*JOBS, "check-sources"]))
    parser.add_argument("--dry-run", action="store_true", help="Telegram'a gönderme")
    parser.add_argument(
        "--all", action="store_true", help="check-sources: enabled olmayanları da kontrol et"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    if args.job == "check-sources":
        cfg = AppConfig(settings.config_dir)
        report = check_sources(cfg.all_sources if args.all else cfg.sources)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.dry_run:
        settings = dataclasses.replace(settings, dry_run=True)
    result = run_job(args.job, settings)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
