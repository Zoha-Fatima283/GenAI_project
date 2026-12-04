"""Rater e2 (a Gemini model that is NOT the judge being checked): rate the sample items one call per item.

    python -m scripts.rate_with_gemini --part a --items docs/human_rating/items_part_a.json --model <gemini model> --pause 8
    python -m scripts.rate_with_gemini --part b --items <hold dir>/items_part_b.json --model <gemini model> --pause 8

Uses the same instructions as rater e1 (docs/human_rating/instructions_part_*.md). One call per item, nothing else in the prompt: the judge's
answer and the gold lists are never given. The exact prompt of every call and the raw model text are saved under docs/human_rating/raw_e2/.
A failed call is NOT retried here: it is written to raw_e2/ as an error file and counted in rater_e2.json (`failed_calls`). The CSV
docs/human_rating/ratings_e2.csv is updated with the rows that succeeded.
e2 is an AI rater used instead of a human rater, with the teacher's approval.
"""
import argparse
import csv
import datetime
import hashlib
import json
import time
from pathlib import Path

from pydantic import BaseModel

HR = Path(__file__).resolve().parents[1] / "docs" / "human_rating"
SYSTEM = "You are an independent rater. Follow the instructions exactly and answer in JSON."


class RatingA(BaseModel):
    applies: bool
    reason: str = ""


class RatingB(BaseModel):
    supports: bool
    reason: str = ""


def build_prompt(part: str, item: dict, instructions: str) -> str:
    body = (f"<feature_description>\n{item['description']}\n</feature_description>\n\n"
            f"Requirement {item['asvs_id']}: {item['requirement_text']}\n")
    if part == "b":
        body += f"\nQuoted phrase: \"{item['quote']}\"\n"
    return f"{instructions.strip()}\n\n{body}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["a", "b"], required=True)
    ap.add_argument("--items", type=Path, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--pause", type=float, default=8.0)
    ap.add_argument("--stop-on-quota", action="store_true", help="stop at the first 429/RESOURCE_EXHAUSTED and print its full message")
    ap.add_argument("--only-missing", action="store_true",
                    help="attempt 2: call only the items that have no answer yet in ratings_e2.csv (one retry, recorded as part '<x>_retry')")
    a = ap.parse_args()
    from securespec.llm import _call_gemini
    instructions = (HR / f"instructions_part_{a.part}.md").read_text(encoding="utf-8")
    items = json.loads(a.items.read_text(encoding="utf-8"))
    schema = RatingA if a.part == "a" else RatingB
    raw = HR / "raw_e2"
    raw.mkdir(parents=True, exist_ok=True)
    csv_path = HR / "ratings_e2.csv"
    rows: dict[int, dict] = {}
    if csv_path.exists():
        with csv_path.open(newline="", encoding="utf-8") as f:
            rows = {int(r["sample_no"]): r for r in csv.DictReader(f)}
    meta_path = HR / "rater_e2.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {
        "rater": "e2", "kind": "AI rater (Gemini) used instead of a human rater with the teacher's approval", "model": a.model,
        "calls": 0, "failed_calls": 0, "parts": {}}
    if meta["model"] != a.model:
        raise SystemExit(f"rater e2 must use one model throughout: {meta['model']} (asked for {a.model})")
    failed = 0
    col = "applies" if a.part == "a" else "quote_supports"
    if a.only_missing:
        items = [it for it in items if not rows.get(it["sample_no"], {}).get(col)]
        print(f"retrying {len(items)} item(s) without an answer: {[it['sample_no'] for it in items]}", flush=True)
    suffix = ".error2.txt" if a.only_missing else ".error.txt"
    for it in items:
        n = it["sample_no"]
        prompt = build_prompt(a.part, it, instructions)
        stem = f"part_{a.part}_{n:02d}"
        (raw / f"{stem}.prompt.txt").write_text(prompt, encoding="utf-8")
        meta["calls"] += 1
        try:
            text = _call_gemini(prompt, SYSTEM, schema, a.model)
            parsed = schema.model_validate_json(text)
            (raw / f"{stem}.response.json").write_text(text, encoding="utf-8")
            row = rows.setdefault(n, {"sample_no": n, "applies": "", "quote_supports": "", "note": ""})
            if a.part == "a":
                row["applies"] = str(parsed.applies).lower()
                row["note"] = parsed.reason.replace("\n", " ")[:300]
            else:
                row["quote_supports"] = str(parsed.supports).lower()
            print(f"{stem}: ok", flush=True)
        except Exception as e:                        # counted, never retried silently
            failed += 1
            meta["failed_calls"] += 1
            (raw / f"{stem}{suffix}").write_text(f"{type(e).__name__}: {str(e)[:2000]}\n", encoding="utf-8")
            print(f"{stem}: FAILED {type(e).__name__}", flush=True)
            if a.stop_on_quota and ("RESOURCE_EXHAUSTED" in str(e) or "429" in str(e)):
                print("QUOTA ERROR, stopping. Full message:", flush=True)
                print(str(e), flush=True)
                break
        time.sleep(a.pause)
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["sample_no", "applies", "quote_supports", "note"])
        w.writeheader()
        for n in sorted(rows):
            w.writerow({k: rows[n].get(k, "") for k in w.fieldnames})
    meta["parts"][a.part + ("_retry" if a.only_missing else "")] = {"date": datetime.date.today().isoformat(), "items": len(items), "failed": failed,
                             "instructions_sha256": hashlib.sha256(instructions.encode("utf-8")).hexdigest()[:16]}
    meta_path.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"done: {len(items)} calls, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
