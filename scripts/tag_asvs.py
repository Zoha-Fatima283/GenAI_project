"""Ask the LLM to propose capability tags + verifiability for each ASVS requirement.
Output: data/asvs_tagged.jsonl. A human must review L1/L2 code-verifiable rows afterwards."""
import json, sys
from typing import List
from pydantic import BaseModel
from securespec.asvs_index import load_asvs
from securespec.llm import generate_structured
from securespec.taxonomy import CAPABILITIES, VERIFIABILITY, validate_tags

class Item(BaseModel):
    asvs_id: str
    capability_tags: List[str]
    verifiability: str

class Batch(BaseModel):
    items: List[Item]

SYSTEM = ("You classify OWASP ASVS requirements. For each requirement choose capability tags "
          f"ONLY from {CAPABILITIES} (empty list if none apply) and a verifiability class from "
          f"{VERIFIABILITY}: code = checkable by reading application source, configuration = "
          "deployment/config only, process = organisational or design process only.")

def main(batch_size: int = 10):
    reqs = load_asvs()
    out = open("data/asvs_tagged.jsonl", "w", encoding="utf-8")
    for i in range(0, len(reqs), batch_size):
        chunk = reqs[i:i + batch_size]
        prompt = "\n".join(f"{r.asvs_id}: {r.text}" for r in chunk)
        result = generate_structured(prompt, Batch, SYSTEM)
        by_id = {it.asvs_id: it for it in result.items}
        for r in chunk:
            it = by_id.get(r.asvs_id)
            tags, _ = validate_tags(it.capability_tags) if it else ([], [])
            r.capability_tags = tags
            r.verifiability = it.verifiability if it and it.verifiability in VERIFIABILITY else "code"
            out.write(r.model_dump_json() + "\n")
        print(f"{min(i + batch_size, len(reqs))}/{len(reqs)}")
    out.close()

if __name__ == "__main__":
    main()