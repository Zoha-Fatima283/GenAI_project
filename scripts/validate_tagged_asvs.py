
import json
from collections import Counter

from securespec.taxonomy import CAPABILITIES, VERIFIABILITY

path = "data/asvs_tagged.jsonl"

with open(path, encoding="utf-8") as f:
    rows = [json.loads(line) for line in f if line.strip()]

print("Total records:", len(rows))

ids = [r["asvs_id"] for r in rows]
print("Duplicate IDs:", len(ids) - len(set(ids)))

print("\nVerifiability distribution:")
print(Counter(r["verifiability"] for r in rows))

print("\nLevel distribution:")
print(Counter(r["level"] for r in rows))

print("\nCapability distribution:")
print(Counter(
    tag
    for r in rows
    for tag in r["capability_tags"]
))

review = [
    r for r in rows
    if r["level"] in (1, 2)
    and r["verifiability"] == "code"
]

print("\nL1/L2 code-verifiable records to review:", len(review))

allowed_tags = set(CAPABILITIES)
allowed_verifiability = set(VERIFIABILITY)

invalid_tags = [
    (r["asvs_id"], tag)
    for r in rows
    for tag in r["capability_tags"]
    if tag not in allowed_tags
]

invalid_verifiability = [
    (r["asvs_id"], r["verifiability"])
    for r in rows
    if r["verifiability"] not in allowed_verifiability
]

invalid_levels = [
    (r["asvs_id"], r["level"])
    for r in rows
    if r["level"] not in (1, 2, 3)
]

print("\nInvalid capability tags:", invalid_tags)
print("Invalid verifiability:", invalid_verifiability)
print("Invalid levels:", invalid_levels)