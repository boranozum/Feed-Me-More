"""Ranking stabilite ölçümü: kayıtlı bir candidates.json'ı N kez rank eder ve run'lar
arasındaki tutarlılığı raporlar.

Kullanım (AWS credential'ı ve Bedrock erişimi gerekir; her run ~15k input token):
    python scripts/ranking_stability.py data/runs/2026-12-09/candidates.json \
        --runs 5 --model global.anthropic.claude-haiku-4-5-20251001-v1:0 [--out runs.json]

Raporlanan metrikler:
- boyut uyumu: tüm run'larda aynı article kümesiyle çıkan olaylarda, boyutun bütün
  run'larda aynı olduğu olay oranı.
- seçim: score_and_select'in her run'da seçtiği olay kümeleri (article id kümesiyle),
  modal seçimle aynı olan run sayısı ve ortalama pairwise Jaccard.
- clustering ihlalleri: sanitize_clusters'ın düzelttiği hatalar.
"""

from __future__ import annotations

import argparse
import collections
import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from feedmemore.config import DEFAULT_CONFIG_DIR, AppConfig, Settings
from feedmemore.llm import BedrockClient
from feedmemore.models import Article
from feedmemore.pipeline.ranking import rank
from feedmemore.pipeline.scoring import score_and_select
from feedmemore.sources.rss import apply_title_prefix

DIMS = ["sektorel_etki", "kisisel_etki", "yenilik", "somutluk"]


def load_candidates(path: str, sources: dict[str, dict]) -> list[Article]:
    arts = []
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    for d in raw:
        d["published_at"] = datetime.fromisoformat(d["published_at"]) if d["published_at"] else None
        a = Article(**d)
        # Eski run'lardaki candidates.json title_prefix'ten önce kaydedilmiş olabilir.
        a.title = apply_title_prefix(a.title, sources.get(a.source_id, {}))
        arts.append(a)
    return arts


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("candidates")
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--model", default=Settings.from_env().bedrock_model_id)
    p.add_argument("--region", default=Settings.from_env().bedrock_region)
    p.add_argument("--out")
    args = p.parse_args()

    cfg = AppConfig(DEFAULT_CONFIG_DIR)
    sources = {s["id"]: s for s in cfg.sources}
    arts = load_candidates(args.candidates, sources)
    by_id = {a.id: a for a in arts}
    llm = BedrockClient(args.model, args.region)

    def one(_):
        return rank(llm, arts, cfg.profile, cfg.taxonomy, [])

    with ThreadPoolExecutor(args.runs) as ex:
        results = list(ex.map(one, range(args.runs)))

    runs, selections, violations = [], [], []
    for events, raw in results:
        violations.append(len(raw.get("_dogrulama", {}).get("ihlaller", [])))
        selected, _ = score_and_select(
            events, by_id, sources, cfg.scoring, cfg.edge_ids, set(cfg.category_ids)
        )
        runs.append(events)
        selections.append(frozenset(frozenset(e.article_ids) for e in selected))

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump([[e.to_dict() for e in r] for r in runs], f, ensure_ascii=False, indent=1)

    n = args.runs
    keyed = [{frozenset(e.article_ids): e for e in r} for r in runs]
    common = set.intersection(*(set(k) for k in keyed))
    print(f"model: {args.model}  runs: {n}  olay/run: {[len(r) for r in runs]}")
    print(f"clustering ihlali/run: {violations}")
    print(f"tüm run'larda aynı cluster'la çıkan olay: {len(common)}")
    for d in DIMS:
        same = sum(len({getattr(k[c], d) for k in keyed}) == 1 for c in common)
        print(f"  {d:14} uyum: {same}/{len(common)}")

    modal, modal_n = collections.Counter(selections).most_common(1)[0]
    jac = [
        len(a & b) / len(a | b) if a | b else 1.0 for a, b in itertools.combinations(selections, 2)
    ]
    print(f"seçim: modal seçimle aynı run {modal_n}/{n}, ort. Jaccard {sum(jac) / len(jac):.2f}")
    titles = {frozenset(e.article_ids): e.title for r in runs for e in r}
    hits = collections.Counter(s for sel in selections for s in sel)
    for s, c in hits.most_common():
        print(f"  {c}/{n}  {titles[s][:70]}")
    if modal_n < n:
        print("  (modal seçim:", [titles[s][:40] for s in modal], ")")


if __name__ == "__main__":
    main()
