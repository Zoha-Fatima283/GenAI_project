"""Blind two-person labelling of the verification TEST split, agreement, and writing the final labels.

    python -m scripts.verification_labels sheet                  # writes labels_sheet.json + label_key.json (do not share the key)
    python -m scripts.verification_labels agree labels_a.json labels_b.json
    python -m scripts.verification_labels apply labels_final.json [--status "who labelled"]

Each labeller copies labels_sheet.json to labels_a.json / labels_b.json and fills "verdict" for all 60 items using only the
sheet: not the item files (their names give the answer away), not the system's output, not each other's file.
The third member writes labels_final.json (same format) after reading the disagreements. `apply` then writes the final
verdicts into the items as their truth, records --status as the label provenance (default: AI assistant only; pass --status explicitly if humans really labelled), and refuses if the split is already frozen.
"""
import json
import random
import sys
from pathlib import Path

from securespec.metrics import cohen_kappa
from securespec.verify import bench

ROOT = Path("benchmark/verification")
VERDICTS = ["Satisfied", "Violated", "Insufficient Evidence"]


def requirement_text(asvs_id: str) -> str:
    for line in Path("data/asvs_tagged.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["asvs_id"] == asvs_id:
            return row["text"]
    raise SystemExit(f"unknown requirement {asvs_id}")


def make_sheet(root: Path = ROOT, seed: int = 4009) -> tuple[list[dict], dict[str, str]]:
    items = bench.load_items(root, "test")
    order = sorted(it.id for it in items)
    random.Random(seed).shuffle(order)                       # neutral, shuffled sheet ids; the key maps them back
    by_id = {it.id: it for it in items}
    sheet, key = [], {}
    for n, item_id in enumerate(order, 1):
        it = by_id[item_id]
        sid = f"T{n:02d}"
        key[sid] = item_id
        req = it.requirements[0]
        sheet.append({
            "id": sid, "feature_description": it.feature_description, "requirement_id": req.asvs_id,
            "requirement": requirement_text(req.asvs_id), "changed_files": it.changed, "files": it.files,
            "assumptions": it.assumptions, "verdict": "", "comment": ""})
    return sheet, key


def load_labels(path: Path) -> dict[str, str]:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {r["id"]: r["verdict"].strip() for r in rows}
    bad = {k: v for k, v in out.items() if v not in VERDICTS}
    if bad:
        raise SystemExit(f"{path}: verdicts must be one of {VERDICTS}; problems: {dict(list(bad.items())[:5])}")
    return out


def agreement(a: dict[str, str], b: dict[str, str]) -> tuple[float, list[tuple[str, str, str]]]:
    if set(a) != set(b):
        raise SystemExit(f"item ids differ: {sorted(set(a) ^ set(b))}")
    ids = sorted(a)
    kappa = cohen_kappa([a[i] for i in ids], [b[i] for i in ids])
    return kappa, [(i, a[i], b[i]) for i in ids if a[i] != b[i]]


DEFAULT_STATUS = "labelled by an AI assistant only (no independent human labellers; no inter-annotator agreement)"


def apply_final(final: dict[str, str], key: dict[str, str], root: Path = ROOT,
                status: str = DEFAULT_STATUS) -> list[tuple[str, str, str]]:
    if (root / "test.manifest.json").exists():
        raise SystemExit("the test split is frozen; delete test.manifest.json on purpose before changing labels")
    if set(final) != set(key):
        raise SystemExit(f"final labels cover {len(final)} items, expected {len(key)}")
    changes = []
    for sid, verdict in final.items():
        path = root / "test" / f"{key[sid]}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        old = data["requirements"][0]["truth"]
        if old != verdict:
            changes.append((key[sid], old, verdict))
        data["requirements"][0]["truth"] = verdict
        data["label_status"] = status
        path.write_text(json.dumps(data, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    return changes


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in ("sheet", "agree", "apply"):
        raise SystemExit(__doc__)
    cmd = argv[0]
    if cmd == "sheet":
        sheet, key = make_sheet()
        (ROOT / "labels_sheet.json").write_text(json.dumps(sheet, indent=1, ensure_ascii=True), encoding="utf-8")
        (ROOT / "label_key.json").write_text(json.dumps(key, indent=1, sort_keys=True), encoding="utf-8")
        print(f"wrote {len(sheet)} items to labels_sheet.json; label_key.json maps sheet ids to items - keep it from the labellers")
    elif cmd == "agree":
        kappa, diffs = agreement(load_labels(Path(argv[1])), load_labels(Path(argv[2])))
        print(f"kappa over 3 verdicts: {kappa:.3f}; {len(diffs)} disagreement(s) for the third member:")
        for sid, x, y in diffs:
            print(f"  {sid}  A={x}  B={y}")
    else:
        key = json.loads((ROOT / "label_key.json").read_text(encoding="utf-8"))
        status = argv[argv.index("--status") + 1] if "--status" in argv else DEFAULT_STATUS
        changes = apply_final(load_labels(Path(argv[1])), key, status=status)
        print(f"applied. {len(changes)} item(s) differ from the draft:")
        for item_id, old, new in changes:
            print(f"  {item_id}: draft {old} -> final {new}")


if __name__ == "__main__":
    main(sys.argv[1:])
