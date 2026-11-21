"""Recall@k of gold ASVS requirements for four retrieval variants."""
import argparse
import json
from pathlib import Path
from securespec.capabilities import extract_capabilities
from securespec.derive import build_query, default_retriever

DEV = Path("benchmark/dev/descriptions.json")
CAP_CACHE = Path("benchmark/dev/capability_cache.json")
VARIANTS = [("BM25 only", "bm25", False), ("Dense only", "dense", False),
            ("Hybrid (RRF)", "hybrid", False), ("Hybrid + tag filter", "hybrid", True)]
KS = (10, 20)


def recall(gold, ranked_ids, k):
    return len(set(gold) & set(ranked_ids[:k])) / len(gold)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", help="write the markdown table to this file")
    args = ap.parse_args()

    items = json.loads(DEV.read_text(encoding="utf-8"))
    retriever = default_retriever()
    known = {r.asvs_id for r in retriever.reqs}
    bad = [(it["id"], g) for it in items for g in it["gold_ids"] if g not in known]
    if bad:
        raise SystemExit(f"Gold IDs not in the ASVS index: {bad}")

    caps = json.loads(CAP_CACHE.read_text()) if CAP_CACHE.exists() else {}
    totals = {name: {k: 0.0 for k in KS} for name, _, _ in VARIANTS}
    for it in items:
        if it["id"] not in caps:
            caps[it["id"]] = extract_capabilities(it["description"])[0]   # one API call per item
            CAP_CACHE.write_text(json.dumps(caps, indent=1))
        tags = caps[it["id"]]
        query = build_query(it["description"], tags)
        for name, mode, use_tags in VARIANTS:
            res = retriever.search(query, tags=tags if use_tags else None,
                                   max_level=3, top_k=max(KS), mode=mode)
            ids = [h.req.asvs_id for h in res.hits]
            for k in KS:
                totals[name][k] += recall(it["gold_ids"], ids, k)

    n = len(items)
    lines = ["| Variant | " + " | ".join(f"Recall@{k}" for k in KS) + " |",
             "|---|" + "---|" * len(KS)]
    for name, _, _ in VARIANTS:
        lines.append(f"| {name} | " + " | ".join(f"{totals[name][k] / n:.3f}" for k in KS) + " |")
    table = "\n".join(lines) + f"\n\n{n} dev descriptions, max level 3."
    print(table)
    if args.write:
        Path(args.write).parent.mkdir(parents=True, exist_ok=True)
        Path(args.write).write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()