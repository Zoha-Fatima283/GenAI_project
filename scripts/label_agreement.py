"""Cohen's kappa between two labellers, and the list of disagreements for the third person.

    python -m scripts.label_agreement benchmark/derivation/labels_a.json benchmark/derivation/labels_b.json

Each file has the gold format: a list of items with id, description, gold_mandatory and
gold_recommended. Kappa is computed over the requirement IDs that EITHER labeller chose for an
item (an ID chosen by only one of them counts as "None" for the other). Requirements nobody
chose are left out, because they would inflate agreement.
"""
import json
import sys
from pathlib import Path

from securespec.metrics import cohen_kappa


def load(path):
    return {it["id"]: it for it in json.loads(Path(path).read_text(encoding="utf-8"))}


def label(item, asvs_id):
    if asvs_id in item["gold_mandatory"]:
        return "Mandatory"
    if asvs_id in item.get("gold_recommended", []):
        return "Recommended"
    return "None"


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    a, b = load(sys.argv[1]), load(sys.argv[2])
    if set(a) != set(b):
        raise SystemExit(f"item ids differ: only in A {sorted(set(a) - set(b))}, only in B {sorted(set(b) - set(a))}")

    la, lb, disagreements = [], [], []
    for item_id in sorted(a):
        pool = (set(a[item_id]["gold_mandatory"]) | set(a[item_id].get("gold_recommended", []))
                | set(b[item_id]["gold_mandatory"]) | set(b[item_id].get("gold_recommended", [])))
        for asvs_id in sorted(pool):
            x, y = label(a[item_id], asvs_id), label(b[item_id], asvs_id)
            la.append(x)
            lb.append(y)
            if x != y:
                disagreements.append((item_id, asvs_id, x, y))

    print(f"{len(a)} items, {len(la)} labelled decisions")
    print(f"kappa (Mandatory / Recommended / None): {cohen_kappa(la, lb):.3f}")
    print(f"kappa (applicable vs None):             "
          f"{cohen_kappa([x != 'None' for x in la], [y != 'None' for y in lb]):.3f}")
    print(f"\n{len(disagreements)} disagreement(s) for the third labeller to resolve:")
    for item_id, asvs_id, x, y in disagreements:
        print(f"  {item_id}  {asvs_id}  A={x}  B={y}")


if __name__ == "__main__":
    main()