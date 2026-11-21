
from securespec.derive import load_knowledge_base

TARGET_IDS = {
    "v5.0.0-8.2.1",
    "v5.0.0-8.2.2",
    "v5.0.0-8.2.3",
    "v5.0.0-8.3.1",
    "v5.0.0-8.3.3",
    "v5.0.0-6.3.3",
    "v5.0.0-6.4.3",
    "v5.0.0-7.2.4",
    "v5.0.0-1.2.4",
    "v5.0.0-13.2.4",
    "v5.0.0-13.2.5",
    "v5.0.0-15.3.2",
    "v5.0.0-13.3.1",
    "v5.0.0-13.3.2",
    "v5.0.0-13.3.4",
    "v5.0.0-5.1.1",
    "v5.0.0-5.2.1",
    "v5.0.0-5.2.2",
    "v5.0.0-5.3.1",
    "v5.0.0-5.3.2",
    "v5.0.0-2.3.3",
    "v5.0.0-2.3.5",
    "v5.0.0-2.4.2",
    "v5.0.0-7.5.3",
}

requirements = load_knowledge_base()

for req in requirements:
    if req.asvs_id in TARGET_IDS:
        print(f"\n{'=' * 80}")
        print(f"ID: {req.asvs_id}")
        print(f"Level: {req.level}")
        print(f"Chapter: {req.chapter}")
        print(f"Section: {req.section}")
        print(f"Requirement: {req.text}")
