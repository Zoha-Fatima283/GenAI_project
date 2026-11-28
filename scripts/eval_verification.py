"""Evaluate verification on the benchmark (Table 13, verification rows).

    python -m scripts.eval_verification --split dev --system S  --runs 3 --write docs/results_verification_dev.md
    python -m scripts.eval_verification --split dev --system B1
    python -m scripts.eval_verification --split dev --system B2

S and B2 call Gemini (GEMINI_API_KEY in .env, paid tier) and cost money: start with --limit 4. B1 needs only Semgrep.
The TEST split is frozen: this script refuses to run it unless benchmark/verification/test.manifest.json matches the files
(run scripts/freeze_benchmark.py once, after the labels are final, and never tune on it).
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import yaml

from securespec.verify import bench
from securespec.verify.budget import RunBudget
from securespec.verify.semgrep_runner import RULES_DIR

ROOT = Path("benchmark/verification")


def rule_asvs() -> set[str]:
    return {a for f in RULES_DIR.glob("*.yaml") for r in yaml.safe_load(f.read_text())["rules"] for a in r["metadata"]["asvs"]}


def run_once(items, system: str, limit: int | None, pause: float = 0.0) -> list[bench.Row]:
    rows: list[bench.Row] = []
    ids = rule_asvs()
    for it in items[:limit]:
        ctx = bench.context_for(it)
        ctx.run = RunBudget(deadline_s=600, max_cost_usd=1.0)
        for r in it.requirements:
            req = bench.derived(r.asvs_id)
            before, t0 = ctx.run.spent_usd, time.monotonic()
            try:
                res = (bench.system_s(req, ctx.fork()) if system == "S" else
                       bench.system_b1(req, ctx, ids) if system == "B1" else bench.system_b2(req, ctx))
                pred, flags = res.verdict.value, res.flags
            except Exception as e:                                   # a failed call is an abstention, and is reported
                pred, flags = "Insufficient Evidence", [f"eval_error:{type(e).__name__}"]
            rows.append(bench.Row(it.id, r.asvs_id, r.truth, pred, flags, time.monotonic() - t0, ctx.run.spent_usd - before))
            if pause:
                time.sleep(pause)                                     # stay under the API's requests-per-minute limit
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--system", choices=["S", "B1", "B2"], default="S")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--pause", type=float, default=0.0, help="seconds to wait after each requirement (use ~10 if you see 429 errors)")
    ap.add_argument("--write", type=Path)
    ap.add_argument("--full-flags", action="store_true", help="print every flag untruncated (to see why a verdict was reached)")
    a = ap.parse_args()
    if a.split == "test":
        man = ROOT / "test.manifest.json"
        if not man.exists():
            print("The test split is not frozen (no manifest). Run scripts/freeze_benchmark.py first.", file=sys.stderr)
            return 2
        changed = bench.check_manifest(ROOT, "test", man)
        if changed:
            print(f"The frozen test set changed: {changed}. Results would not be comparable.", file=sys.stderr)
            return 2
    items = bench.load_items(ROOT, a.split)
    all_rows, summaries = [], []
    for i in range(a.runs):
        rows = run_once(items, a.system, a.limit, a.pause)
        all_rows += rows
        summaries.append(bench.metrics(rows))
        print(f"run {i + 1}: macro-F1 {summaries[-1]['macro_f1']:.3f}, false assurance {summaries[-1]['false_assurance_count']}")
    keys = ["accuracy", "macro_f1", "violation_precision", "violation_recall", "false_assurance_rate", "unsafe_satisfied_rate",
            "abstention_rate", "incomplete_recall", "mean_seconds", "total_cost_usd"]
    lines = [f"# Verification results: system {a.system}, split {a.split}, {len(items[:a.limit])} items, {a.runs} run(s)", "",
             "| metric | mean | min | max |", "|---|---|---|---|"]
    for k in keys:
        v = [s[k] for s in summaries]
        lines.append(f"| {k} | {statistics.mean(v):.3f} | {min(v):.3f} | {max(v):.3f} |")
    lines += ["", "## Errors (worst first, last run)", "", "| item | requirement | truth | predicted | flags |", "|---|---|---|---|---|"]
    lines += [f"| {r.item} | {r.asvs_id} | {r.truth} | {r.pred} | {', '.join(r.flags) if a.full_flags else ', '.join(r.flags)[:90]} |" for r in bench.errors(rows)]
    broken = [r for r in all_rows if any("model_error" in f or f.startswith("eval_error") for f in r.flags)]
    if broken:
        lines[1:1] = ["", f"> **WARNING: {len(broken)} of {len(all_rows)} rows hit a model/API error (rate limit, timeout...) and were counted as "
                      "'Insufficient Evidence'. These scores understate the system. Re-run with --pause 10 before using them.**"]
    text = "\n".join(lines) + "\n"
    print(text)
    if a.write:
        a.write.write_text(text, encoding="utf-8")
        a.write.with_suffix(".json").write_text(json.dumps({"summaries": summaries}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
