"""Build the usability-study materials. Nothing here is a result: no participant data is created.

    python -m scripts.make_usability_materials --out usability_build

Writes (all under --out):
  pr_repo/              a git repository: `main` (README only) plus six branches pr-1..pr-6, one small pull request each.
                        Branch names, commit messages and files carry no hint about the answer. Push it to a TEST repository.
  checklist.md          the baseline condition: every ASVS 5.0.0 Level 1 code-verifiable requirement (not tailored to the six PRs).
  answer_key.md         ORGANISER ONLY. Never give it to participants, never commit it (it is git-ignored).
The six PRs are chosen by a rule fixed before looking at any system result: the first item alphabetically in each of six
categories (authn, fla, idor, inj, ssrf, file), alternating vulnerable / secure in that order.
"""
import argparse
import json
import subprocess
from pathlib import Path

from securespec.verify import bench

PICKS = ["authn_jwt_signature_vuln", "fla_admin_delete_user_secure", "idor_document_delete_vuln",
         "inj_cmd_label_secure", "ssrf_image_proxy_vuln", "file_download_traversal_secure"]


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=Study", "-c", "user.email=study@example.invalid", *args], cwd=cwd, check=True,
                   capture_output=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("usability_build"))
    out = ap.parse_args().out
    items = {i.id: i for i in bench.load_items(Path("benchmark/verification"), "test")}
    repo = out / "pr_repo"
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# Review exercise\n\nEach pull request adds one small FastAPI feature. Review it for security problems.\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Initial commit")
    key = ["# ANSWER KEY - organiser only\n", "Truth = the label in the frozen benchmark, drafted by an AI assistant and confirmed by an exploit test "
           "(no independent human labeller). Do not show this file to participants.\n",
           "| PR | benchmark item | ASVS requirement | truth | what is wrong / right |", "|---|---|---|---|---|"]
    for n, item_id in enumerate(PICKS, 1):
        it = items[item_id]
        git(repo, "checkout", "-q", "main")
        git(repo, "checkout", "-q", "-b", f"pr-{n}")
        for path, text in it.files.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", it.feature_description)
        r = it.requirements[0]
        key.append(f"| PR {n} | {item_id} | {r.asvs_id} | {r.truth} | {r.why} |")
    git(repo, "checkout", "-q", "main")
    rows = [json.loads(line) for line in Path("data/asvs_tagged.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    l1 = sorted((r for r in rows if r["level"] == 1 and r["verifiability"] == "code"), key=lambda r: r["asvs_id"])
    lines = ["# ASVS 5.0.0 Level 1 checklist (code-verifiable requirements)\n",
             f"{len(l1)} requirements. For each pull request tick: applies / does not apply, and if it applies: met / not met / cannot tell.\n"]
    chapter = None
    for r in l1:
        if r["chapter"] != chapter:
            chapter = r["chapter"]
            lines.append(f"\n## {chapter}\n")
        lines.append(f"- [ ] **{r['asvs_id']}** {r['text']}")
    (out / "checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "answer_key.md").write_text("\n".join(key) + "\n", encoding="utf-8")
    print(f"wrote {repo} (6 branches), {out/'checklist.md'} ({len(l1)} requirements) and {out/'answer_key.md'} (ORGANISER ONLY)")


if __name__ == "__main__":
    main()
