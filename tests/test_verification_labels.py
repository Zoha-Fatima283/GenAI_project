import json

import pytest

from scripts import verification_labels as vl


def test_sheet_hides_the_answer_and_covers_all_items():
    sheet, key = vl.make_sheet()
    assert len(sheet) == 60 and len(key) == 60 and len(set(key.values())) == 60
    text = json.dumps(sheet).lower()
    for row in sheet:
        assert row["verdict"] == "" and set(row) >= {"requirement", "files", "feature_description"}
        assert "_vuln" not in row["id"] and "_secure" not in row["id"]
    for word in ("violated\"", "truth", "why_vuln", "vulnerable variant", "label_status", "ai-drafted"):
        assert word not in text.replace('"verdict": ""', "")


def test_sheet_order_is_shuffled_and_stable():
    a, ka = vl.make_sheet()
    b, kb = vl.make_sheet()
    assert ka == kb
    assert list(ka.values()) != sorted(ka.values())


def test_agreement_reports_kappa_and_disagreements():
    a = {"T01": "Violated", "T02": "Satisfied", "T03": "Insufficient Evidence", "T04": "Violated"}
    b = {"T01": "Violated", "T02": "Violated", "T03": "Insufficient Evidence", "T04": "Violated"}
    kappa, diffs = vl.agreement(a, b)
    assert diffs == [("T02", "Satisfied", "Violated")] and 0 < kappa < 1
    perfect, none = vl.agreement(a, a)
    assert perfect == 1.0 and none == []


def test_invalid_verdict_is_rejected(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps([{"id": "T01", "verdict": "Maybe"}]))
    with pytest.raises(SystemExit):
        vl.load_labels(p)


def test_apply_writes_truth_and_refuses_when_frozen(tmp_path):
    root = tmp_path
    (root / "test").mkdir()
    item = {"id": "a_vuln", "requirements": [{"asvs_id": "v5.0.0-1.2.4", "truth": "Violated", "why": ""}]}
    (root / "test" / "a_vuln.json").write_text(json.dumps(item))
    changes = vl.apply_final({"T01": "Insufficient Evidence"}, {"T01": "a_vuln"}, root)
    assert changes == [("a_vuln", "Violated", "Insufficient Evidence")]
    assert json.loads((root / "test" / "a_vuln.json").read_text())["requirements"][0]["truth"] == "Insufficient Evidence"
    (root / "test.manifest.json").write_text("{}")
    with pytest.raises(SystemExit):
        vl.apply_final({"T01": "Violated"}, {"T01": "a_vuln"}, root)


def test_derivation_inputs_are_50_unique_descriptions_with_empty_gold():
    from scripts import make_derivation_inputs as mdi
    data = mdi.build()
    assert len(data) == 50 and len({d["description"] for d in data}) == 50
    assert [d["id"] for d in data] == [f"drv-{n:02d}" for n in range(1, 51)]
    assert sum(d["origin"] == "new" for d in data) == 24
    assert all(d["gold_mandatory"] == [] and d["gold_recommended"] == [] for d in data)
    assert all(d["target_level"] in (1, 2) for d in data)


def test_apply_records_the_given_provenance_instead_of_claiming_two_members(tmp_path):
    (tmp_path / "test").mkdir()
    item = {"id": "a", "requirements": [{"asvs_id": "v5.0.0-1.2.4", "truth": "Violated", "why": ""}]}
    (tmp_path / "test" / "a.json").write_text(json.dumps(item))
    vl.apply_final({"T01": "Violated"}, {"T01": "a"}, tmp_path, status="labelled by an AI assistant only")
    assert json.loads((tmp_path / "test" / "a.json").read_text())["label_status"] == "labelled by an AI assistant only"
