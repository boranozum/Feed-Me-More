"""Discovery seçiminin stabilitesi: kayıtlı bir discovery_candidates.json üzerinde N koşu.

Kullanım (AWS credential'ı ve Bedrock erişimi gerekir; koşu başına ~45k input token):
    python scripts/discovery_stability.py data/runs/2026-12-22/discovery_candidates.json \
        --runs 5 --model global.anthropic.claude-haiku-4-5-20251001-v1:0 [--out runs.json]
"""

from __future__ import annotations

import argparse
import collections
import itertools
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from feedmemore.config import DEFAULT_CONFIG_DIR, AppConfig, Settings
from feedmemore.discovery import RepoCandidate
from feedmemore.discovery_select import DIMS, select_tools
from feedmemore.llm import BedrockClient


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("candidates", type=Path, help="runs/<gün>/discovery_candidates.json")
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--model", default=Settings.from_env().bedrock_model_id)
    p.add_argument("--region", default=Settings.from_env().bedrock_region)
    p.add_argument("--out", type=Path)
    args = p.parse_args()

    cfg = AppConfig(DEFAULT_CONFIG_DIR)
    day = date.fromisoformat(args.candidates.parent.name)
    raw = json.loads(args.candidates.read_text(encoding="utf-8"))
    shortlist = [RepoCandidate(**c) for c in raw["shortlist"]]
    llm = BedrockClient(args.model, args.region)

    def one(_):
        return select_tools(llm, shortlist, cfg.discovery["selection"], cfg.discovery_profile, day)

    started = time.monotonic()
    with ThreadPoolExecutor(args.runs) as ex:
        results = list(ex.map(one, range(args.runs)))
    elapsed = time.monotonic() - started

    if args.out:
        dump = [[t.to_dict() for t in tools] for _, tools, _ in results]
        args.out.write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")

    n = args.runs
    print(f"model: {args.model}  koşu: {n}  aday: {len(shortlist)}")
    print(f"en yavaş koşu: {elapsed:.0f} sn")
    print(f"token/koşu: {llm.usage.input_tokens // n} input, {llm.usage.output_tokens // n} output")
    columns = list(zip(*(tools for _, tools, _ in results), strict=True))
    for d in DIMS:
        same = sum(len({getattr(t, d) for t in col}) == 1 for col in columns)
        print(f"  {d:18} uyum: {same}/{len(shortlist)}")
    picks = [frozenset(t.repo for t in chosen) for chosen, _, _ in results]
    modal_n = collections.Counter(picks).most_common(1)[0][1]
    jac = [len(a & b) / len(a | b) if a | b else 1.0 for a, b in itertools.combinations(picks, 2)]
    print(f"seçim: modal {modal_n}/{n}, ort. Jaccard {sum(jac) / len(jac) if jac else 1:.2f}")
    for repo, c in collections.Counter(r for s in picks for r in s).most_common():
        print(f"  {c}/{n}  {repo}")


if __name__ == "__main__":
    main()
