"""Draw the fixed-seed sample of applicability-judge decisions that two AI raters (e1, e2) rate.

    python -m scripts.rating_sample --seed 4009 --n 30 --hold-dir <outside the repo> --exclude drv-01:v5.0.0-10.5.2

Reads the judge decisions from benchmark/derivation/cache.json (written by scripts.eval_derivation) and the descriptions from
benchmark/derivation/descriptions.json. Only the description id and text are used: the AI-written gold lists are never read into
the sheet. Writes:

  docs/human_rating/items_part_a.json, sheet_part_a.md   what the raters see first: description + requirement text. NO judge
                                                         answer, NO quote, NO gold label.
  <hold-dir>/items_part_b.json, sheet_part_b.md          only items where the judge gave a quote; shown to a rater AFTER its
                                                         Part A answers are saved (a quote would reveal "applies")
  <hold-dir>/judge_key.csv                               the judge's own decisions; opened only after both raters are done
  docs/human_rating/sample_manifest.json                 seed, method, pool sizes, excluded pairs

Sampling: pool = every (description, requirement) decision in the cache; split by the judge's `applies`; take n/2 from each
(fewer if a pool is smaller, the rest from the other pool); seeded `random.Random(seed)` over lists sorted by (description id, requirement id);
the final order is shuffled with the same generator so the order carries no information.
"""
import argparse
import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "benchmark" / "derivation" / "cache.json"
GOLD = ROOT / "benchmark" / "derivation" / "descriptions.json"
ASVS = ROOT / "data" / "asvs_v5.jsonl"
OUT = ROOT / "docs" / "human_rating"


def load_pool(cache: dict, descriptions: dict[str, str], exclude: set[tuple[str, str]]) -> list[dict]:
    pool = []
    for key, res in cache["judge"].items():
        desc_id = key.split("|")[0]
        if desc_id not in descriptions:
            continue
        for asvs_id, j in res["judgements"].items():
            if (desc_id, asvs_id) in exclude:
                continue
            pool.append({"desc_id": desc_id, "asvs_id": asvs_id, "applies": bool(j["applies"]),
                         "quote": j.get("trigger_phrase", "") if j["applies"] else "", "reason": j.get("reason", ""),
                         "phrase_valid": bool(j.get("phrase_valid", False))})
    return sorted(pool, key=lambda r: (r["desc_id"], r["asvs_id"]))


def draw(pool: list[dict], n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    yes = [r for r in pool if r["applies"]]
    no = [r for r in pool if not r["applies"]]
    k_yes = min(n // 2, len(yes))
    k_no = min(n - k_yes, len(no))
    k_yes = min(n - k_no, len(yes))
    chosen = rng.sample(yes, k_yes) + rng.sample(no, k_no)
    rng.shuffle(chosen)
    return [{"sample_no": i + 1, **r} for i, r in enumerate(chosen)]


def render_part_a(items: list[dict]) -> str:
    out = ["# Part A: does the requirement apply to the feature?", ""]
    for it in items:
        out += [f"## Item {it['sample_no']}", "", "Feature description:", "", f"> {it['description']}", "",
                f"Requirement {it['asvs_id']}: {it['requirement_text']}", ""]
    return "\n".join(out)


def render_part_b(items: list[dict]) -> str:
    out = ["# Part B: does the quoted phrase support the requirement?", ""]
    for it in items:
        out += [f"## Item {it['sample_no']}", "", "Feature description:", "", f"> {it['description']}", "",
                f"Requirement {it['asvs_id']}: {it['requirement_text']}", "", f"Quoted phrase: \"{it['quote']}\"", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--hold-dir", type=Path, required=True, help="outside the repository; holds Part B and the judge key until the raters are done")
    ap.add_argument("--exclude", action="append", default=[], help="desc_id:asvs_id pairs the sampler must not use (seen by a rater beforehand)")
    a = ap.parse_args()
    if ROOT in a.hold_dir.resolve().parents or a.hold_dir.resolve() == ROOT:
        raise SystemExit("--hold-dir must be outside the repository")
    exclude = {tuple(x.split(":", 1)) for x in a.exclude}
    cache = json.loads(CACHE.read_text(encoding="utf-8"))
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    descriptions = {g["id"]: g["description"] for g in gold}          # id and text only: gold lists are not touched
    if len(cache["judge"]) < len(descriptions):
        raise SystemExit(f"the judge cache holds {len(cache['judge'])} of {len(descriptions)} descriptions: wait for the derivation run to finish")
    texts = {}
    for line in ASVS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            texts[r["asvs_id"]] = r["text"]
    pool = load_pool(cache, descriptions, exclude)
    sample = draw(pool, a.n, a.seed)
    for it in sample:
        it["description"] = descriptions[it["desc_id"]]
        it["requirement_text"] = texts[it["asvs_id"]]
    a.hold_dir.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    part_a = [{k: it[k] for k in ("sample_no", "asvs_id", "description", "requirement_text")} for it in sample]
    part_b = [{k: it[k] for k in ("sample_no", "asvs_id", "description", "requirement_text", "quote")} for it in sample if it["quote"]]
    (OUT / "items_part_a.json").write_text(json.dumps(part_a, indent=1), encoding="utf-8")
    (OUT / "sheet_part_a.md").write_text(render_part_a(part_a), encoding="utf-8")
    (a.hold_dir / "items_part_b.json").write_text(json.dumps(part_b, indent=1), encoding="utf-8")
    (a.hold_dir / "sheet_part_b.md").write_text(render_part_b(part_b), encoding="utf-8")
    with (a.hold_dir / "judge_key.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sample_no", "desc_id", "asvs_id", "judge_applies", "judge_quote", "judge_phrase_valid", "judge_reason"])
        for it in sample:
            w.writerow([it["sample_no"], it["desc_id"], it["asvs_id"], str(it["applies"]).lower(), it["quote"],
                        str(it["phrase_valid"]).lower(), it["reason"]])
    manifest = {"seed": a.seed, "n_requested": a.n, "n_drawn": len(sample), "pool_size": len(pool),
                "pool_judge_applies_true": sum(r["applies"] for r in pool), "pool_judge_applies_false": sum(not r["applies"] for r in pool),
                "excluded_pairs": sorted(f"{d}:{r}" for d, r in exclude), "descriptions_in_cache": len(cache["judge"]),
                "method": "stratified by the judge's applies (n/2 each), random.Random(seed) over lists sorted by (desc id, requirement id), final order shuffled"}
    (OUT / "sample_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"drew {len(sample)} decisions from a pool of {len(pool)}; Part A written to {OUT}; Part B and the key to {a.hold_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
