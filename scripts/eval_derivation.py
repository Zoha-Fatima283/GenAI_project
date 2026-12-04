"""Evaluate requirement derivation on the gold set (Table 13, first row).

    python -m scripts.eval_derivation                       # uses cached LLM output where possible
    python -m scripts.eval_derivation --rerank --errors --write docs/results_derivation.md

Gold file: benchmark/derivation/descriptions.json (see benchmark/derivation/README.md).
LLM output (capabilities, judge results) is cached in benchmark/derivation/cache.json, keyed by
a hash of the description and of the candidate IDs, so changing the classifier or the target
level costs no API calls. Delete the cache to force fresh LLM calls.
"""
import argparse
import hashlib
import json
import re
import time
from pathlib import Path

from securespec.capabilities import extract_capabilities
from securespec.classify import classify_candidates
from securespec.derive import default_retriever, derive_candidates
from securespec.judge import JudgeResult, judge_candidates
from securespec.metrics import citation_correctness, class_accuracy, item_f1, prf, recall_at_k, set_counts, valid_id_rate
from securespec.schemas import ReqClass

GOLD = Path("benchmark/derivation/descriptions.json")
CACHE = Path("benchmark/derivation/cache.json")
TOP_K = 20


def h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def load_cache() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {"caps": {}, "judge": {}}


def save_cache(cache: dict) -> None:
    CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")


def load_gold(known_ids: set) -> list:
    items = json.loads(GOLD.read_text(encoding="utf-8"))
    ids = [it["id"] for it in items]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate item ids in the gold file")
    for it in items:
        m, r = set(it["gold_mandatory"]), set(it.get("gold_recommended", []))
        if m & r:
            raise SystemExit(f"{it['id']}: an ID is both mandatory and recommended: {sorted(m & r)}")
        bad = sorted((m | r) - known_ids)
        if bad:
            raise SystemExit(f"{it['id']}: gold IDs not in the ASVS index: {bad}")
        if not (m | r):
            raise SystemExit(f"{it['id']}: no gold requirements")
    return items


def retry_failed_batches(entry: dict, desc: str, cs, pause: float = 0.0, call=None) -> dict:
    """Attempt 2: re-judge only the batches whose warning says 'judge batch N failed' (same candidates, same prompt, same batch size).
    One retry per batch: a batch that already carries an 'attempt 2' note is left alone. Nothing else in the entry changes."""
    from securespec.judge import BATCH_SIZE
    jr = JudgeResult.model_validate(entry)
    failed = [int(m.group(1)) for w in jr.warnings if (m := re.match(r"judge batch (\d+) failed(?!.*attempt 2)", w))]
    if not failed:
        return entry
    cands = list(cs.candidates)
    for b in failed:
        batch = cands[(b - 1) * BATCH_SIZE: b * BATCH_SIZE]
        retry = judge_candidates(desc, cs.capabilities, batch, call=call)
        old = f"judge batch {b} failed"
        jr.warnings = [w for w in jr.warnings if not w.startswith(old)]
        if retry.judgements:
            jr.judgements.update(retry.judgements)
            jr.warnings.append(f"judge batch {b}: attempt 1 failed, attempt 2 answered")
        else:
            jr.warnings.append(f"judge batch {b}: attempt 1 failed, attempt 2 failed too (left unjudged, no further retry)")
        jr.warnings += [w for w in retry.warnings if not w.startswith("judge batch")]
        time.sleep(pause)
    jr.unjudged = [c.requirement.asvs_id for c in cands if c.requirement.asvs_id not in jr.judgements]
    return jr.model_dump()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerank", action="store_true")
    ap.add_argument("--level", type=int, default=1, help="target level when an item has none")
    ap.add_argument("--errors", action="store_true", help="list missed and extra Mandatory items")
    ap.add_argument("--write", help="write the markdown table to this file")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds to wait after each live LLM call (free-tier quota)")
    ap.add_argument("--retry-failed-judge", action="store_true",
                    help="attempt 2: re-run ONLY the judge batches that failed in attempt 1, once each (no other change)")
    args = ap.parse_args()

    retriever = default_retriever()
    items = load_gold({r.asvs_id for r in retriever.reqs})
    cache = load_cache()

    tot = {"tp": 0, "fp": 0, "fn": 0, "ok": 0, "cls_total": 0}
    r10, r20, f1s, judge_results = [], [], [], []
    for it in items:
        desc = it["description"]
        gold_m, gold_r = set(it["gold_mandatory"]), set(it.get("gold_recommended", []))

        ckey = f"{it['id']}|{h(desc)}"
        if ckey not in cache["caps"]:
            cache["caps"][ckey] = extract_capabilities(desc)[0]
            save_cache(cache)
            time.sleep(args.pause)
        cs = derive_candidates(desc, top_k=TOP_K, retriever=retriever, rerank=args.rerank,
                               capabilities=cache["caps"][ckey])
        ranked = [c.requirement.asvs_id for c in cs.candidates]

        jkey = f"{ckey}|{h(','.join(ranked))}"
        if jkey not in cache["judge"]:
            cache["judge"][jkey] = judge_candidates(desc, cs.capabilities, cs.candidates).model_dump()
            save_cache(cache)
            time.sleep(args.pause)
        if args.retry_failed_judge:
            cache["judge"][jkey] = retry_failed_batches(cache["judge"][jkey], desc, cs, args.pause)
            save_cache(cache)
        judged = JudgeResult.model_validate(cache["judge"][jkey])
        judge_results.append(judged)

        derived = classify_candidates(cs.candidates, judged, cs.capabilities,
                                      it.get("target_level", args.level))
        pred_m = {d.requirement.asvs_id for d in derived if d.cls == ReqClass.MANDATORY}
        pred_r = {d.requirement.asvs_id for d in derived if d.cls == ReqClass.RECOMMENDED}

        gold_all = gold_m | gold_r
        r10.append(recall_at_k(gold_all, ranked, 10))
        r20.append(recall_at_k(gold_all, ranked, 20))
        tp, fp, fn = set_counts(pred_m, gold_m)
        tot["tp"] += tp; tot["fp"] += fp; tot["fn"] += fn
        f1s.append(item_f1(pred_m, gold_m))
        ok, n = class_accuracy(pred_m, pred_r, gold_m, gold_r)
        tot["ok"] += ok; tot["cls_total"] += n
        if args.errors and (pred_m != gold_m):
            print(f"{it['id']}: missed Mandatory {sorted(gold_m - pred_m)}  extra Mandatory {sorted(pred_m - gold_m)}")

    n = len(items)
    p, r, f = prf(tot["tp"], tot["fp"], tot["fn"])
    rows = [
        ("Recall@10 (all gold requirements)", sum(r10) / n, ">= 0.90"),
        ("Recall@20 (all gold requirements)", sum(r20) / n, ""),
        ("Mandatory precision (micro)", p, ""),
        ("Mandatory recall (micro)", r, ""),
        ("Mandatory F1 (micro)", f, ">= 0.80"),
        ("Mandatory F1 (mean per description)", sum(f1s) / n, ""),
        ("Mandatory vs Recommended accuracy", tot["ok"] / tot["cls_total"] if tot["cls_total"] else float("nan"), ""),
        ("Valid-ID rate", valid_id_rate(judge_results), "100%"),
        ("Citation correctness", citation_correctness(judge_results), ">= 0.90"),
    ]
    lines = ["| Metric | Value | Target |", "|---|---|---|"]
    lines += [f"| {name} | {val:.3f} | {tgt} |" for name, val, tgt in rows]
    from securespec.config import settings
    failed_batches = [(r_i, w) for r_i, jr in enumerate(judge_results) for w in jr.warnings
                      if re.match(r"judge batch \d+ failed", w) or "attempt 2 failed too" in w]   # batches still unanswered
    recovered = [(r_i, w) for r_i, jr in enumerate(judge_results) for w in jr.warnings if "attempt 2 answered" in w]
    unjudged = sum(len(jr.unjudged) for jr in judge_results)
    failures = (f"**Failed judge calls: {len(failed_batches)}** ({'; '.join(f'{items[i]['id']}: {w}' for i, w in failed_batches) or 'none'}); "
                f"requirements left unjudged by them: {unjudged} (the classifier treats these as Recommended, so they can only lower Mandatory recall)."
                + (f" Batches that failed in attempt 1 and were answered in attempt 2: {len(recovered)} "
                   f"({'; '.join(f'{items[i]['id']}: {w}' for i, w in recovered)})." if recovered else ""))
    print(failures)
    table = "\n".join(lines) + (f"\n\n{n} descriptions, rerank={args.rerank}, top-{TOP_K}. Model for capabilities and judge: "
                                f"{settings.llm_model}. Gold lists were written by an AI assistant (no human labellers).\n\n{failures}\n\n"
                                "## Which parts of these numbers depend on an LLM\n\n"
                                "The **applicability judge is an LLM** (it is not a matcher against the gold list). For each of the top-20 candidate "
                                "requirements it answers `applies` yes/no, gives a reason and quotes a trigger phrase from the description. "
                                "Deterministic code then drops unknown or duplicate IDs and checks that the quoted phrase appears verbatim in the description; "
                                "the classifier (no LLM) assigns Mandatory/Recommended/Not applicable from level, verifiability, capability overlap and "
                                "a cap of 12 Mandatory. The comparison with the gold list is plain set arithmetic.\n\n"
                                "| Metric | Depends on |\n|---|---|\n"
                                "| Recall@10, Recall@20 | capability extraction (LLM, sets the tag filter) and the retriever (deterministic); **not** the judge |\n"
                                "| Mandatory precision, recall, F1 (micro and per description) | the judge's `applies` and quoted phrase (LLM) plus the deterministic classifier |\n"
                                "| Mandatory vs Recommended accuracy | the same as above |\n"
                                "| Valid-ID rate | the judge's output, checked by code: measures whether the LLM invents IDs |\n"
                                "| Citation correctness | the judge's quoted phrase, checked by code: it only shows that the quote exists in the description, "
                                "**not** that it justifies the requirement |\n\n"
                                "Not done: no sample of judge decisions has been rated by a human. The gold lists are AI-written, so these numbers compare "
                                "one AI output with another; only a human rating of a sample of `applies` decisions and trigger phrases would be independent.")
    print(table)
    if args.write:
        Path(args.write).parent.mkdir(parents=True, exist_ok=True)
        Path(args.write).write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()