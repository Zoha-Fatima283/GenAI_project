import json
from pathlib import Path

import pytest

from securespec.verify import bench
from securespec.verify.evidence import blockers
from tests.semgrep_helpers import usable_semgrep

ROOT = Path(__file__).parent.parent / "benchmark" / "verification"
SEMGREP = usable_semgrep()


def rows(*triples):
    return [bench.Row("i", "r", t, p) for t, p in triples]


def test_metrics_basic_and_false_assurance():
    m = bench.metrics(rows(("Violated", "Violated"), ("Violated", "Satisfied"), ("Satisfied", "Satisfied"),
                           ("Insufficient Evidence", "Insufficient Evidence"), ("Insufficient Evidence", "Satisfied")))
    assert m["n"] == 5 and m["accuracy"] == 0.6
    assert m["false_assurance_rate"] == 0.5 and m["false_assurance_count"] == 1
    assert m["unsafe_satisfied_rate"] == pytest.approx(2 / 3) and m["incomplete_recall"] == 0.5
    assert m["violation_precision"] == 1.0 and m["violation_recall"] == 0.5


def test_metrics_perfect_and_empty_and_absent_classes():
    m = bench.metrics(rows(("Violated", "Violated"), ("Satisfied", "Satisfied")))
    assert m["macro_f1"] == 1.0 and m["false_assurance_rate"] == 0.0 and m["abstention_rate"] == 0.0
    assert bench.metrics([]) == {"n": 0}


def test_errors_are_ranked_worst_first():
    r = rows(("Violated", "Insufficient Evidence"), ("Satisfied", "Violated"), ("Violated", "Satisfied"), ("Satisfied", "Satisfied"))
    out = bench.errors(r)
    assert [(x.truth, x.pred) for x in out][0] == ("Violated", "Satisfied") and len(out) == 3


def test_manifest_detects_edits_additions_and_removals(tmp_path):
    (tmp_path / "test").mkdir()
    a = tmp_path / "test" / "a.json"
    a.write_text("{}")
    man = tmp_path / "m.json"
    man.write_text(json.dumps(bench.manifest(tmp_path, "test")))
    assert bench.check_manifest(tmp_path, "test", man) == []
    a.write_text('{"x": 1}')
    (tmp_path / "test" / "b.json").write_text("{}")
    assert bench.check_manifest(tmp_path, "test", man) == ["a.json", "b.json"]
    a.unlink()
    assert "a.json" in bench.check_manifest(tmp_path, "test", man)


def test_loader_rejects_unknown_truth_label(tmp_path):
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev" / "x.json").write_text(json.dumps({
        "id": "x", "split": "dev", "feature_description": "d" * 12, "files": {"a.py": "x=1"}, "changed": ["a.py"],
        "requirements": [{"asvs_id": "v5.0.0-1.2.4", "truth": "Maybe"}]}))
    with pytest.raises(ValueError, match="unknown truth"):
        bench.load_items(tmp_path, "dev")


# ---------------------------------------------------------------- the dev benchmark itself
def dev_items():
    return bench.load_items(ROOT, "dev")


def test_dev_benchmark_has_20_items_with_paired_vulnerable_and_safe_versions():
    items = dev_items()
    assert len(items) == 20
    by_pair = {}
    for it in items:
        by_pair.setdefault(it.pair, set()).update(r.truth for r in it.requirements)
    for pair in ("sql", "cmd", "eval", "jwt", "idor", "rbac", "path", "xss"):
        assert {"Violated", "Satisfied"} <= by_pair[pair], pair
    assert sum(1 for i in items if i.kind == "incomplete") == 4


def test_dev_labels_are_consistent_with_the_context_retriever():
    """Incomplete items must have a real blocker; complete items must have none. If this fails the LABEL is wrong."""
    for it in dev_items():
        ctx = bench.context_for(it, static=False)
        has = bool(blockers(ctx, None))
        assert has == (it.kind == "incomplete"), (it.id, blockers(ctx, None))
        for r in it.requirements:
            assert (r.truth == "Insufficient Evidence") == (it.kind == "incomplete"), it.id


def test_dev_items_use_real_asvs_ids_and_level_1_code_requirements():
    asvs = {json.loads(line)["asvs_id"]: json.loads(line) for line in open(ROOT.parent.parent / "data" / "asvs_tagged.jsonl")}
    for it in dev_items():
        for r in it.requirements:
            assert r.asvs_id in asvs and asvs[r.asvs_id]["level"] == 1 and asvs[r.asvs_id]["verifiability"] == "code", (it.id, r.asvs_id)


def test_b1_behaviour_without_semgrep_is_abstention():
    it = dev_items()[0]
    ctx = bench.context_for(it, static=False)
    res = bench.system_b1(bench.derived(it.requirements[0].asvs_id), ctx, {"v5.0.0-1.2.4"})
    assert res.verdict.value == "Insufficient Evidence"


@pytest.mark.skipif(not SEMGREP, reason="Semgrep is not installed (set SEMGREP_BIN)")
def test_b1_on_dev_finds_the_pattern_vulnerabilities_but_cannot_see_authorisation_flaws():
    import yaml

    from securespec.verify.semgrep_runner import RULES_DIR
    ids = {a for f in RULES_DIR.glob("*.yaml") for r in yaml.safe_load(f.read_text())["rules"] for a in r["metadata"]["asvs"]}
    out = {}
    for it in dev_items():
        ctx = bench.context_for(it)
        for r in it.requirements:
            out[it.id] = bench.system_b1(bench.derived(r.asvs_id), ctx, ids).verdict.value
    for vuln in ("sql_vuln", "cmd_vuln", "eval_vuln", "jwt_vuln", "xss_vuln"):
        assert out[vuln] == "Violated", vuln
    for safe in ("sql_safe", "cmd_safe", "eval_safe", "jwt_safe", "xss_safe"):
        assert out[safe] == "Satisfied", safe
    # B1 has no rule for authorisation: it abstains (it can neither find nor clear an IDOR)
    assert out["idor_vuln"] == out["idor_safe"] == "Insufficient Evidence"
    print({k: v for k, v in out.items() if k.startswith(("path", "xss"))})


def test_benchmark_requirements_carry_their_asvs_text(monkeypatch):
    """Regression: S run 1 and the baselines once got the bare id as requirement text. The catalog text is the default;
    BENCH_REQ_TEXT=id reproduces the old behaviour."""
    root = Path(__file__).resolve().parents[1] / "benchmark" / "verification"
    ids = {r.asvs_id for split in ("dev", "test") for it in bench.load_items(root, split) for r in it.requirements}
    for asvs_id in ids:
        assert bench.derived(asvs_id).requirement.text.startswith("Verify"), asvs_id
    monkeypatch.setenv("BENCH_REQ_TEXT", "id")
    assert bench.derived("v5.0.0-9.1.1").requirement.text == "v5.0.0-9.1.1"


def test_catalog_text_falls_back_to_the_tracked_file_on_a_clean_checkout(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "asvs_tagged.jsonl").write_text('{"asvs_id": "x"}\n', encoding="utf-8")
    assert bench.catalog_path(tmp_path).name == "asvs_tagged.jsonl"
    (tmp_path / "data" / "asvs_v5.jsonl").write_text('{"asvs_id": "x"}\n', encoding="utf-8")
    assert bench.catalog_path(tmp_path).name == "asvs_v5.jsonl"


def test_tracked_catalog_has_the_same_requirement_text_as_the_full_one_when_both_exist():
    root = Path(bench.__file__).resolve().parents[2]
    full = root / "data" / "asvs_v5.jsonl"
    if not full.exists():
        pytest.skip("the full catalog is not in this checkout")
    read = lambda p: {json.loads(x)["asvs_id"]: json.loads(x)["text"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()}  # noqa: E731
    assert read(full) == read(root / "data" / "asvs_tagged.jsonl")
