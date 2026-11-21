"""Recall@k of gold ASVS requirements for the retrieval variants (Table 10, row 1)."""
import argparse
import json
from pathlib import Path

from securespec.capabilities import extract_capabilities
from securespec.derive import build_query, default_retriever
from securespec.rerank import RERANK_POOL, get_reranker, rerank_hits

DEV = Path("benchmark/dev/descriptions.json")
CAP_CACHE = Path("benchmark/dev/capability_cache.json")
# (name, mode, use_tag_filter, use_rerank)
VARIANTS = [
    ("BM25 only", "bm25", False, False),
    ("Dense only", "dense", False, False),
    ("Hybrid (RRF)", "hybrid", False, False),
    ("Hybrid + tag filter", "hybrid", True, False),
    ("Hybrid + rerank", "hybrid", False, True),
    ("Hybrid + tag filter + rerank", "hybrid", True, True),
]
KS = (10, 20)


def recall(gold, ranked_ids, k):
    return len(set(gold) & set(ranked_ids[:k])) / len(gold)


def ranked_ids(retriever, item, tags, mode, use_tags, use_rerank, reranker):
    query = build_query(item["description"], tags)
    kw = dict(tags=tags if use_tags else None, max_level=3, mode=mode)
    if not use_rerank:
        res = retriever.search(query, top_k=max(KS), **kw)
        return [h.req.asvs_id for h in res.hits]
    # wide pool; min_pool keeps the tag-filter fallback rule identical to the non-rerank runs
    res = retriever.search(query, top_k=RERANK_POOL, min_pool=max(KS), **kw)
    hits = rerank_hits(item["description"], res.hits, reranker, top_k=max(KS))
    return [h.req.asvs_id for h in hits]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", help="write the markdown table to this file")
    ap.add_argument("--skip-rerank", action="store_true", help="do not load the reranker model")
    args = ap.parse_args()

    variants = [v for v in VARIANTS if not (args.skip_rerank and v[3])]
    items = json.loads(DEV.read_text(encoding="utf-8"))
    retriever = default_retriever()
    known = {r.asvs_id for r in retriever.reqs}
    bad = [(it["id"], g) for it in items for g in it["gold_ids"] if g not in known]
    if bad:
        raise SystemExit(f"Gold IDs not in the ASVS index: {bad}")

    reranker = None if args.skip_rerank else get_reranker()
    caps = json.loads(CAP_CACHE.read_text()) if CAP_CACHE.exists() else {}
    totals = {v[0]: {k: 0.0 for k in KS} for v in variants}
    for it in items:
        if it["id"] not in caps:
            caps[it["id"]] = extract_capabilities(it["description"])[0]   # one API call per item
            CAP_CACHE.write_text(json.dumps(caps, indent=1))
        tags = caps[it["id"]]
        for name, mode, use_tags, use_rerank in variants:
            ids = ranked_ids(retriever, it, tags, mode, use_tags, use_rerank, reranker)
            for k in KS:
                totals[name][k] += recall(it["gold_ids"], ids, k)

    n = len(items)
    lines = ["| Variant | " + " | ".join(f"Recall@{k}" for k in KS) + " |",
             "|---|" + "---|" * len(KS)]
    for name, *_ in variants:
        lines.append(f"| {name} | " + " | ".join(f"{totals[name][k] / n:.3f}" for k in KS) + " |")
    table = "\n".join(lines) + f"\n\n{n} dev descriptions, max level 3, rerank pool {RERANK_POOL}."
    print(table)
    if args.write:
        Path(args.write).parent.mkdir(parents=True, exist_ok=True)
        Path(args.write).write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()