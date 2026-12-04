"""Re-score EXISTING runs on the answerable subset (the items whose true label is not 'Insufficient Evidence'). No API calls.

The saved result JSON holds a confusion matrix (truth->prediction counts), not per-item rows. Removing every row whose truth is
'Insufficient Evidence' from that matrix gives exactly the answerable-only matrix, and the metrics are recomputed with the same
function as the original runs (securespec.verify.bench.metrics). Cost and time are not recoverable and are not shown.
Check of the method: B1 was also run directly with --answerable-only; the re-score of its 60-item JSON must equal that run.

    python -m scripts.rescore_answerable --write docs/results_answerable_rescored.md
"""
import argparse
import json
from pathlib import Path

from securespec.verify.bench import Row, metrics

DOCS = Path("docs")
RUNS = [("B2", "b2"), ("S run 2 (decision v1, catalog requirement text)", "s_run2_reqtext"),
        ("S run 1 (decision v1, requirement text = bare ASVS id: harness defect)", "s_run1")]
COLS = ["n", "accuracy", "macro_f1", "violation_precision", "violation_recall", "false_assurance_rate", "unsafe_satisfied_rate", "abstention_rate"]


def rows_from_confusion(conf: dict, answerable_only: bool) -> list[Row]:
    rows = []
    for key, count in conf.items():
        truth, pred = key.split("->")
        if answerable_only and truth == "Insufficient Evidence":
            continue
        rows += [Row("-", "-", truth, pred)] * count
    return rows


def rescore(stem: str) -> tuple[dict, dict]:
    conf = json.loads((DOCS / f"results_verification_test_{stem}.json").read_text(encoding="utf-8"))["summaries"][0]["confusion"]
    return metrics(rows_from_confusion(conf, False)), metrics(rows_from_confusion(conf, True))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", type=Path)
    a = ap.parse_args()
    full_b1, sub_b1 = rescore("b1")
    direct = json.loads((DOCS / "results_verification_test_b1_answerable.json").read_text(encoding="utf-8"))["summaries"][0]
    same = all(abs(sub_b1[c] - direct[c]) < 1e-12 for c in COLS)
    lines = ["# Answerable-only metrics (52 items): re-scored subset of existing runs, NOT new runs", "",
             "No API call was made. Each row takes the saved confusion matrix of an existing 60-item run (`results_verification_test_<run>.json`) and removes the "
             "8 rows whose true label is Insufficient Evidence (the incomplete items), then recomputes the metrics with the same function as the original run. "
             "The prediction for every remaining item is exactly the one the original run gave; nothing was re-run, re-judged or tuned. Single runs; "
             "test items and labels were drafted and labelled by an AI assistant and confirmed by exploit tests (no independent human labellers).", "",
             f"Method check: re-scoring B1's 60-item JSON gives the same numbers as B1's direct `--answerable-only` run: **{'yes' if same else 'NO'}** "
             "(all eight metrics in the table).", "",
             "| run | items | accuracy | macro-F1 | violation precision | violation recall | false assurance | unsafe-Satisfied | abstention |", "|---|---|---|---|---|---|---|---|---|"]
    for label, stem in RUNS:
        full, sub = rescore(stem)
        for tag, m in (("60 items (original)", full), ("52 answerable (re-scored)", sub)):
            lines.append(f"| {label}: {tag} | {m['n']} | " + " | ".join(f"{m[c]:.3f}" for c in COLS[1:]) + " |")
    lines += ["", "False assurance = Violated items answered Satisfied (count in the original JSON: " +
              ", ".join(f"{lab.split(' (')[0]} {rescore(st)[0]['false_assurance_count']}" for lab, st in RUNS) + "); it does not change when incomplete items are removed.", ""]
    text = "\n".join(lines)
    print(text)
    if a.write:
        a.write.write_text(text, encoding="utf-8")
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())
