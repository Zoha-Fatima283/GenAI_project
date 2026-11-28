"""Write the hash manifest that freezes a benchmark split.  python -m scripts.freeze_benchmark test
After this, any edit to a test item is detected and eval_verification.py refuses to run until you re-freeze on purpose."""
import json
import sys
from pathlib import Path

from securespec.verify import bench

ROOT = Path("benchmark/verification")
split = sys.argv[1] if len(sys.argv) > 1 else "test"
m = bench.manifest(ROOT, split)
(ROOT / f"{split}.manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True))
print(f"froze {len(m)} items of '{split}'")
