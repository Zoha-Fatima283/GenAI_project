"""Live run (needs GEMINI_API_KEY): feature description -> classified ASVS requirements.

    python -m scripts.run_derivation "Users can access another customer's invoice by ID" --level 1
    python -m scripts.run_derivation "..." --rerank --json out.json
"""
import argparse
import json
from pathlib import Path

from securespec.pipeline import derive_requirements


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("description")
    ap.add_argument("--level", type=int, default=1, choices=(1, 2, 3), help="target ASVS level")
    ap.add_argument("--top-k", type=int, default=20)
    ap.add_argument("--rerank", action="store_true", help="use the cross-encoder reranker")
    ap.add_argument("--json", help="also write the run to this file")
    args = ap.parse_args()

    run = derive_requirements(args.description, target_level=args.level,
                              top_k=args.top_k, rerank=args.rerank)
    print("capabilities:", run.capabilities)
    for d in run.requirements:
        print(f"[{d.cls.value:<14}] {d.requirement.asvs_id} (L{d.requirement.level}) "
              f"{d.requirement.text[:70]}...")
        print(f"                 {d.reason}")
        if d.trigger_phrase:
            print(f"                 trigger: \"{d.trigger_phrase}\"")
    for w in run.warnings:
        print("warning:", w)
    if args.json:
        Path(args.json).write_text(run.model_dump_json(indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()