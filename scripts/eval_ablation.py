"""Compare the requirement-derivation alternatives of Table 10 (row 1) on the gold set.

    python -m scripts.eval_ablation --write docs/results_ablation.md

Approaches: (1) LLM only, no retrieval; (2) dense retrieval only; (3) hybrid + rerank;
(4) hybrid + capability-tag filter + rerank; plus hybrid + tag filter without rerank (the
default pipeline) for reference. Retrieval approaches share the same judge and classifier, so
the only difference is how candidates are found.

Needs benchmark/derivation/descriptions.json. Capabilities, judgements (per requirement) and
LLM-only answers are cached in benchmark/derivation/cache.json, so a second run is free.
"""
import argparse
from pathlib import Path

from scripts.eval_derivation import TOP_K, h, load_cache, load_gold, save_cache
from securespec.baseline import LlmOnlyOutput, llm_only_requirements, ordered_ids
from securespec.capabilities import extract_capabilities
from securespec.classify import classify_candidates
from securespec.derive import Candidate, build_query, default_retriever
from securespec.judge import Judgement, JudgeResult, judge_candidates
from securespec.metrics import (citation_correctness, class_accuracy, prf, recall_at_k,
                                set_counts)
from securespec.rerank import RERANK_POOL, get_reranker, rerank_hits
from securespec.schemas import ReqClass

# (name, None for the LLM-only baseline, else retrieval settings)
VARIANTS = [
    ("(1) LLM only, no retrieval", None),
    ("(2) Dense only", dict(mode="dense", tags=False, rerank=False)),
    ("(3) Hybrid + rerank", dict(mode="hybrid", tags=False, rerank=True)),
    ("(4) Hybrid + tag filter + rerank", dict(mode="hybrid", tags=True, rerank=True)),
    ("Hybrid + tag filter (default pipeline)", dict(mode="hybrid", tags=True, rerank=False)),
]


def candidates_for(retriever, desc, tags, spec, reranker):
    query = build_query(desc, tags)
    kw = dict(tags=tags if spec["tags"] else None, max_level=3, mode=spec["mode"])
    if spec["rerank"]:
        res = retriever.search(query, top_k=RERANK_POOL, min_pool=TOP_K, **kw)
        hits = rerank_hits(desc, res.hits, reranker, top_k=TOP_K)
    else:
        res = retriever.search(query, top_k=TOP_K, **kw)
        hits = res.hits
    return [Candidate(requirement=x.req, score=x.score, bm25_rank=x.bm25_rank,
                      dense_rank=x.dense_rank, rerank_score=getattr(x, "rerank_score", None))
            for x in hits]


def judge_cached(desc, item_id, caps, cands, cache):
    """Judge only requirements not judged before for this description; the variants overlap a lot."""
    base = f"{item_id}|{h(desc)}|"
    missing = [c for c in cands if base + c.requirement.asvs_id not in cache["judge_req"]]
    if missing:
        res = judge_candidates(desc, caps, missing)
        for asvs_id, j in res.judgements.items():
            cache["judge_req"][base + asvs_id] = j.model_dump()
        save_cache(cache)
    return JudgeResult(judgements={
        c.requirement.asvs_id: Judgement.model_validate(cache["judge_req"][base + c.requirement.asvs_id])
        for c in cands if base + c.requirement.asvs_id in cache["judge_req"]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, default=1, help="target level when an item has none")
    ap.add_argument("--skip-baseline", action="store_true", help="skip the LLM-only approach")
    ap.add_argument("--write", help="write the markdown table to this file")
    args = ap.parse_args()

    retriever = default_retriever()
    known = {r.asvs_id for r in retriever.reqs}
    items = load_gold(known)
    cache = load_cache()
    cache.setdefault("judge_req", {})
    cache.setdefault("llm_only", {})
    reranker = get_reranker()

    rows = []
    for name, spec in VARIANTS:
        if spec is None and args.skip_baseline:
            continue
        r10, tot, ok, n_cls, ids_total, ids_bad, judged_all = [], [0, 0, 0], 0, 0, 0, []
        for it in items:
            desc, level = it["description"], it.get("target_level", args.level)
            gold_m, gold_r = set(it["gold_mandatory"]), set(it.get("gold_recommended", []))

            if spec is None:
                key = f"{it['id']}|{h(desc)}|L{level}"
                if key not in cache["llm_only"]:
                    cache["llm_only"][key] = llm_only_requirements(desc, level).model_dump()
                    save_cache(cache)
                out = LlmOnlyOutput.model_validate(cache["llm_only"][key])
                ranked = ordered_ids(out)
                pred_m, pred_r = set(out.mandatory), set(out.recommended) - set(out.mandatory)
                ids_total += len(ranked)
                ids_bad += sum(i not in known for i in ranked)
            else:
                ckey = f"{it['id']}|{h(desc)}"
                if ckey not in cache["caps"]:
                    cache["caps"][ckey] = extract_capabilities(desc)[0]
                    save_cache(cache)
                caps = cache["caps"][ckey]
                cands = candidates_for(retriever, desc, caps, spec, reranker)
                judged = judge_cached(desc, it["id"], caps, cands, cache)
                judged_all.append(judged)
                derived = classify_candidates(cands, judged, caps, level)
                ranked = [c.requirement.asvs_id for c in cands]
                pred_m = {d.requirement.asvs_id for d in derived if d.cls == ReqClass.MANDATORY}
                pred_r = {d.requirement.asvs_id for d in derived if d.cls == ReqClass.RECOMMENDED}

            r10.append(recall_at_k(gold_m | gold_r, ranked, 10))
            for i, v in enumerate(set_counts(pred_m, gold_m)):
                tot[i] += v
            a, b = class_accuracy(pred_m, pred_r, gold_m, gold_r)
            ok += a
            n_cls += b

        p, r, f = prf(*tot)
        rows.append((name, sum(r10) / len(items), p, r, f,
                     ok / n_cls if n_cls else float("nan"),
                     "n/a" if spec is None else f"{citation_correctness(judged_all):.3f}",
                     f"{1 - ids_bad / ids_total:.3f}" if spec is None and ids_total else "1.000 (by construction)"))

    lines = ["| Approach | Recall@10 | Mandatory P | Mandatory R | Mandatory F1 | Class accuracy | Citation correctness | Valid-ID rate |",
             "|---|---|---|---|---|---|---|---|"]
    for name, rec, p, r, f, acc, cit, vid in rows:
        lines.append(f"| {name} | {rec:.3f} | {p:.3f} | {r:.3f} | {f:.3f} | {acc:.3f} | {cit} | {vid} |")
    table = "\n".join(lines) + f"\n\n{len(items)} descriptions, top-{TOP_K}, same judge and classifier for retrieval approaches."
    print(table)
    if args.write:
        Path(args.write).parent.mkdir(parents=True, exist_ok=True)
        Path(args.write).write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()