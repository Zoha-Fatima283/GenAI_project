
"""Load the ASVS knowledge base and filter it by level and capability tags."""

import json
from pathlib import Path
from typing import Iterable, List, Optional

from securespec.schemas import AsvsRequirement

DATA_PATH = Path("data/asvs_v5.jsonl")


def load_asvs(path: Path = DATA_PATH) -> List[AsvsRequirement]:
    """Load ASVS requirements from a JSONL file."""
    reqs = []

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                reqs.append(AsvsRequirement(**json.loads(line)))

    return reqs


def filter_requirements(
    reqs: List[AsvsRequirement],
    tags: Optional[Iterable[str]] = None,
    max_level: int = 1,
) -> List[AsvsRequirement]:
    """Filter requirements by maximum ASVS level and capability tags."""

    out = [r for r in reqs if r.level <= max_level]

    if tags:
        wanted = set(tags)
        out = [
            r for r in out
            if wanted & set(r.capability_tags)
        ]

    return out
