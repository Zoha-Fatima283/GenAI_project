"""Write the drafted TEST items.   python -m benchmark.verification.authoring.build
Refuses to overwrite a frozen split (benchmark/verification/test.manifest.json exists) unless --force is given."""
import json
import sys
from pathlib import Path

from .catalog import INCOMPLETE, TASKS, items

ROOT = Path("benchmark/verification")


def main(argv: list[str]) -> int:
    out = ROOT / "test"
    if (ROOT / "test.manifest.json").exists() and "--force" not in argv:
        print("test split is frozen (test.manifest.json exists); refusing to overwrite. Use --force on purpose.")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    data = items()
    for item_id, item in data.items():
        (out / f"{item_id}.json").write_text(json.dumps(item, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"wrote {len(data)} items ({len(TASKS)} tasks x 2 + {len(INCOMPLETE)} incomplete) to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
