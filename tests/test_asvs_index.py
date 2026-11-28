
import json

from securespec.asvs_index import filter_requirements, load_asvs


def test_load_asvs(tmp_path):
    records = [
        {
            "asvs_id": "v5.0.0-1.1.1",
            "chapter": "Architecture",
            "section": "Authentication",
            "text": "Verify authentication.",
            "level": 1,
            "capability_tags": ["authentication"],
            "verifiability": "code",
        },
        {
            "asvs_id": "v5.0.0-1.1.2",
            "chapter": "Architecture",
            "section": "Authorization",
            "text": "Verify authorization.",
            "level": 2,
            "capability_tags": ["authorization"],
            "verifiability": "configuration",
        },
    ]

    path = tmp_path / "test_asvs.jsonl"
    path.write_text(
        "\n".join(json.dumps(r) for r in records),
        encoding="utf-8",
    )

    reqs = load_asvs(path)

    assert len(reqs) == 2
    assert reqs[0].asvs_id == "v5.0.0-1.1.1"
    assert reqs[0].level == 1


def test_filter_requirements(tmp_path):
    records = [
        {
            "asvs_id": "v5.0.0-1.1.1",
            "chapter": "Architecture",
            "section": "Authentication",
            "text": "Verify authentication.",
            "level": 1,
            "capability_tags": ["authentication"],
            "verifiability": "code",
        },
        {
            "asvs_id": "v5.0.0-1.1.2",
            "chapter": "Architecture",
            "section": "Authorization",
            "text": "Verify authorization.",
            "level": 2,
            "capability_tags": ["authorization"],
            "verifiability": "configuration",
        },
        {
            "asvs_id": "v5.0.0-1.1.3",
            "chapter": "Architecture",
            "section": "Sessions",
            "text": "Verify session management.",
            "level": 3,
            "capability_tags": ["authentication"],
            "verifiability": "code",
        },
    ]

    path = tmp_path / "test_asvs.jsonl"
    path.write_text(
        "\n".join(json.dumps(r) for r in records),
        encoding="utf-8",
    )

    reqs = load_asvs(path)

    # Only level 1 requirements
    level_filtered = filter_requirements(reqs, max_level=1)
    assert len(level_filtered) == 1

    # Requirements with the authentication tag
    tag_filtered = filter_requirements(
        reqs,
        tags=["authentication"],
        max_level=3,
    )
    assert len(tag_filtered) == 2

    # Authentication requirements up to level 1
    combined = filter_requirements(
        reqs,
        tags=["authentication"],
        max_level=1,
    )
    assert len(combined) == 1
