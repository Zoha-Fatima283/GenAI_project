"""The evaluation script must show progress, keep finished work, resume, and stop on a dead API (offline, fake system)."""
from types import SimpleNamespace

import pytest

from scripts import eval_verification as ev
from securespec.verify import bench


def items(n=4):
    return bench.load_items(ev.ROOT, "dev")[:n]


def fake_system(monkeypatch, fail=lambda n: False):
    calls = {"n": 0}

    def system_b1(req, ctx, ids):
        calls["n"] += 1
        if fail(calls["n"]):
            raise RuntimeError("boom")
        return SimpleNamespace(verdict=SimpleNamespace(value="Satisfied"), flags=[])
    monkeypatch.setattr(bench, "system_b1", system_b1)
    return calls


def test_progress_lines_and_checkpoint_are_written(monkeypatch, tmp_path, capsys):
    fake_system(monkeypatch)
    cp = tmp_path / "cp.jsonl"
    rows = ev.run_once(items(), "B1", None, 0, 0, None, cp, 0)
    out = capsys.readouterr().out
    assert f"1/{len(rows)}" in out and f"{len(rows)}/{len(rows)}" in out and "errors so far 0" in out
    assert len(cp.read_text().splitlines()) == len(rows)


def test_resume_skips_finished_rows_and_retries_errored_ones(monkeypatch, tmp_path):
    cp = tmp_path / "cp.jsonl"
    fake_system(monkeypatch, fail=lambda n: n == 2)                   # the 2nd call fails
    first = ev.run_once(items(), "B1", None, 0, 0, None, cp, 0)
    assert sum(ev.is_error(r.flags) for r in first) == 1
    done = ev.load_checkpoint(cp)
    assert len(done) == len(first) - 1                                  # the errored row is not counted as done
    calls = fake_system(monkeypatch)
    second = ev.run_once(items(), "B1", None, 0, 0, done, cp, 0)
    assert calls["n"] == 1                                              # only the errored row ran again
    assert not any(ev.is_error(r.flags) for r in second) and len(second) == len(first)


def test_stops_after_consecutive_api_errors_and_keeps_progress(monkeypatch, tmp_path):
    cp = tmp_path / "cp.jsonl"
    fake_system(monkeypatch, fail=lambda n: n >= 2)
    with pytest.raises(ev.TooManyErrors):
        ev.run_once(items(8), "B1", None, 0, 0, None, cp, 3)
    assert len(cp.read_text().splitlines()) == 4                        # 1 good + 3 errors, then it stopped


def test_main_returns_3_and_tells_how_to_resume(monkeypatch, tmp_path, capsys):
    fake_system(monkeypatch, fail=lambda n: True)
    out = tmp_path / "r.md"
    monkeypatch.setattr("sys.argv", ["x", "--split", "dev", "--system", "B1", "--stop-after-errors", "2", "--write", str(out)])
    assert ev.main() == 3
    assert "--resume" in capsys.readouterr().err
    assert out.with_suffix(".progress.jsonl").exists() and not out.exists()


def test_a_second_run_without_resume_refuses_and_keeps_the_checkpoint(tmp_path, monkeypatch):
    fake_system(monkeypatch)
    out = tmp_path / "r.md"
    cp = out.with_suffix(".progress.jsonl")
    cp.write_text('{"run": 0, "row": {}}\n')
    monkeypatch.setattr("sys.argv", ["x", "--split", "dev", "--system", "B1", "--write", str(out)])
    assert ev.main() == 2 and cp.read_text() == '{"run": 0, "row": {}}\n'
    monkeypatch.setattr("sys.argv", ["x", "--split", "dev", "--system", "B1", "--write", str(out), "--restart", "--limit", "1"])
    ev.main()
    assert cp.with_name(cp.name + ".bak").exists()
