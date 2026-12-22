"""CLI: `feedmemore run-daily`, `feedmemore healthcheck`, `feedmemore discover`.

Lambda handler'ı ve lokal/home lab çalıştırma aynı fonksiyonları kullanır.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import os
import sys

from feedmemore.config import AppConfig, Settings
from feedmemore.jobs import notify_failure, run_daily, run_discover, run_healthcheck
from feedmemore.sources import check_sources

# httpx her isteği INFO'da tam URL ile log'lar; Telegram bot token'ı URL'de olduğu için
# token CloudWatch log'larına düşerdi. handler.py bu modülü import ettiği için Lambda'yı
# da kapsar.
logging.getLogger("httpx").setLevel(logging.WARNING)

# Çenesi açık çip, bit akışını yutuyor (brand/ altındaki logonun metin hali).
# {c} çip rengi, {d} sönük, {m} vurgu, {r} sıfırlama.
BANNER = """\
{c}               ╭┴──┴──┴╮{r}
{d}  ▪ ▪ 1 0 1 1 0 {c}╲▼▼  ◣ ├─{r}   {b}FEED ME {m}MORE{r}
{c}                ╱▲▲    ├─{r}   {d}her sabah 07:30 · teknoloji bülteni{r}
{c}               ╰┬──┬──┬╯{r}
"""


def print_banner(stream=None) -> None:
    """Yalnızca terminalde (TTY) gösterilir: Lambda log'larına ve pipe'lanan çıktıya düşmez.
    Stdout JSON'a ayrıldığı için stderr'e yazar. NO_COLOR tanımlıysa renksiz."""
    stream = stream or sys.stderr
    if not stream.isatty():
        return
    if os.environ.get("NO_COLOR"):
        codes = dict.fromkeys("cdmbr", "")
    else:
        codes = {
            "c": "\033[38;2;255;74;28m",  # vermilion
            "d": "\033[2m",
            "m": "\033[1;38;2;255;74;28m",
            "b": "\033[1m",
            "r": "\033[0m",
        }
    stream.write(BANNER.format(**codes) + "\n")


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
    parser.add_argument("job", choices=sorted([*JOBS, "check-sources", "discover"]))
    parser.add_argument("--dry-run", action="store_true", help="Telegram'a gönderme")
    parser.add_argument(
        "--all", action="store_true", help="check-sources: enabled olmayanları da kontrol et"
    )
    parser.add_argument(
        "--select", action="store_true", help="discover: LLM ile 2-3 araç da seç (Bedrock gerekir)"
    )
    args = parser.parse_args(argv)
    print_banner()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    if args.job == "check-sources":
        cfg = AppConfig(settings.config_dir)
        report = check_sources(cfg.all_sources if args.all else cfg.sources)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.job == "discover":
        print(json.dumps(run_discover(settings, select=args.select), ensure_ascii=False, indent=2))
        return 0
    if args.dry_run:
        settings = dataclasses.replace(settings, dry_run=True)
    result = run_job(args.job, settings)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
