"""Evaluate verification on the benchmark (Table 13, verification rows).

    python -m scripts.eval_verification --split dev --system S  --runs 3 --write docs/results_verification_dev.md
    python -m scripts.eval_verification --split dev --system B1
    python -m scripts.eval_verification --split dev --system B2

S and B2 call Gemini (GEMINI_API_KEY in .env, paid tier) and cost money: start with --limit 4. B1 needs only Semgrep.
The TEST split is frozen: this script refuses to run it unless benchmark/verification/test.manifest.json matches the files
(run scripts/freeze_benchmark.py once, after the labels are final, and never tune on it).
"""
import argparse
import dataclasses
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
ABLATIONS = {"A1": bench.system_a1_no_retrieval, "A2": bench.system_a2_no_validation, "A3": bench.system_a3_forced_binary}
SYSTEMS = ["S", "B1", "B2", "B3", *ABLATIONS]


def rule_asvs() -> set[str]:
    return {a for f in RULES_DIR.glob("*.yaml") for r in yaml.safe_load(f.read_text())["rules"] for a in r["metadata"]["asvs"]}


def is_error(flags: list[str]) -> bool:
    return any("model_error" in f or f.startswith("eval_error") for f in flags)


def load_checkpoint(path: Path) -> dict[tuple[int, str, str], bench.Row]:
    """Rows finished without an API error in an earlier, interrupted run. Rows that hit an error are retried."""
    done: dict[tuple[int, str, str], bench.Row] = {}
    if path and path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            row = bench.Row(**d["row"])
            if not is_error(row.flags):
                done[(d["run"], row.item, row.asvs_id)] = row
    return done


class TooManyErrors(RuntimeError):
    pass


def run_once(items, system: str, limit: int | None, pause: float = 0.0, run: int = 0, done: dict | None = None,
             checkpoint: Path | None = None, max_consecutive_errors: int = 0) -> list[bench.Row]:
    rows: list[bench.Row] = []
    ids = rule_asvs()
    todo = [(it, r) for it in items[:limit] for r in it.requirements]
    errors = streak = 0
    for n, (it, r) in enumerate(todo, 1):
        key = (run, it.id, r.asvs_id)
        if done and key in done:
            rows.append(done[key])
            print(f"[run {run + 1}] {n}/{len(todo)} {it.id}: already done, skipped", flush=True)
            continue
        ctx = bench.context_for(it)
        ctx.run = RunBudget(deadline_s=600, max_cost_usd=1.0)
        req = bench.derived(r.asvs_id)
        before, t0 = ctx.run.spent_usd, time.monotonic()
        try:
            res = (bench.system_b1(req, ctx, ids) if system == "B1" else bench.system_b2(req, ctx) if system == "B2"
                   else bench.system_b3(req, ctx) if system == "B3" else ABLATIONS[system](req, ctx.fork())
                   if system in ABLATIONS else bench.system_s(req, ctx.fork()))
            pred, flags = res.verdict.value, [*res.flags, f"reqtext:{bench.req_text_mode()}"]
        except Exception as e:                                   # a failed call is an abstention, and is reported
            pred, flags = "Insufficient Evidence", [f"eval_error:{type(e).__name__}"]
        row = bench.Row(it.id, r.asvs_id, r.truth, pred, flags, time.monotonic() - t0, ctx.run.spent_usd - before)
        rows.append(row)
        bad = is_error(flags)
        errors, streak = errors + bad, (streak + 1 if bad else 0)
        print(f"[run {run + 1}] {n}/{len(todo)} {it.id}: {pred} ({row.seconds:.0f}s)"
              f"{'  API ERROR' if bad else ''}  errors so far {errors}", flush=True)
        if checkpoint:
            with checkpoint.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"run": run, "row": dataclasses.asdict(row)}) + "\n")
        if max_consecutive_errors and streak >= max_consecutive_errors:
            raise TooManyErrors(f"{streak} API errors in a row: rate limit or no connection")
        if pause:
            time.sleep(pause)                                     # stay under the API's requests-per-minute limit
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--system", choices=SYSTEMS, default="S",
                    help="S full tool; B1 Semgrep only; B2 plain LLM; B3 Semgrep + LLM; A1 no repository retrieval; "
                         "A2 no validator/verifier; A3 forced binary (no Insufficient Evidence)")
    ap.add_argument("--answerable-only", action="store_true",
                    help="skip the incomplete items (52 answerable items on the test split) for the binary comparison")
    ap.add_argument("--model", help="agent model for this run, e.g. gemini-3.5-flash-lite (a model comparison; also sets B2/B3)")
    ap.add_argument("--verifier-model", help="verifier model for this run")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--pause", type=float, default=0.0, help="seconds to wait after each requirement (use ~10 if you see 429 errors)")
    ap.add_argument("--write", type=Path)
    ap.add_argument("--resume", action="store_true", help="continue an interrupted run: skip items already finished without an API error")
    ap.add_argument("--restart", action="store_true", help="start over although a checkpoint exists (the old one is kept as .bak)")
    ap.add_argument("--stop-after-errors", type=int, default=5, metavar="N",
                    help="stop (progress is kept) after N API errors in a row instead of waiting on a dead or rate-limited API; 0 = never")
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
    if a.answerable_only:
        items = [it for it in items if it.kind != "incomplete"]
    from securespec.config import settings
    if a.model:
        object.__setattr__(settings, "verify_model", a.model)
    if a.verifier_model:
        object.__setattr__(settings, "verifier_model", a.verifier_model)
    all_rows, summaries = [], []
    checkpoint = (a.write.with_suffix(".progress.jsonl") if a.write else ROOT / f".progress_{a.split}_{a.system}.jsonl")
    if not a.resume and checkpoint.exists() and checkpoint.stat().st_size:
        if not a.restart:
            print(f"{checkpoint} already holds finished rows from an earlier run. Add --resume to continue it, or --restart "
                  "to throw it away and start over (the old file is kept as .bak).", file=sys.stderr)
            return 2
        checkpoint.replace(checkpoint.with_name(checkpoint.name + ".bak"))      # never delete finished work
    done = load_checkpoint(checkpoint) if a.resume else {}
    if done:
        print(f"resuming: {len(done)} finished rows found in {checkpoint}", flush=True)
    for i in range(a.runs):
        try:
            rows = run_once(items, a.system, a.limit, a.pause, i, done, checkpoint, a.stop_after_errors)
        except (KeyboardInterrupt, TooManyErrors) as e:
            why = "stopped by you" if isinstance(e, KeyboardInterrupt) else str(e)
            print(f"\n{why}. Progress is saved in {checkpoint}. Fix the cause (wait, check the connection, "
                  f"raise --pause) and run the same command again with --resume.", file=sys.stderr)
            return 3
        all_rows += rows
        summaries.append(bench.metrics(rows))
        print(f"run {i + 1}: macro-F1 {summaries[-1]['macro_f1']:.3f}, false assurance {summaries[-1]['false_assurance_count']}")
    keys = ["accuracy", "macro_f1", "violation_precision", "violation_recall", "false_assurance_rate", "unsafe_satisfied_rate",
            "abstention_rate", "incomplete_recall", "mean_seconds", "total_cost_usd"]
    lines = [f"# Verification results: system {a.system}, split {a.split}, {len(items[:a.limit])} items, {a.runs} run(s), "
             f"model {settings.verify_model} / verifier {settings.verifier_model}"
             f"{', answerable items only' if a.answerable_only else ''}", "",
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
