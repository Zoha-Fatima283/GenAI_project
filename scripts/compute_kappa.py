"""Agreement between two AI raters (e1 and e2) on the applicability judge's decisions.

    python -m scripts.compute_kappa --e1 docs/human_rating/ratings_e1.csv --e2 docs/human_rating/ratings_e2.csv \
        --key docs/human_rating/judge_key.csv --write docs/human_rating/results_rating.md

e1 = Claude, e2 = Gemini (a different model from the judge being checked). Both are AI raters used instead of human raters
with the teacher's approval. This is NOT inter-annotator agreement between humans and must never be described as such.

Questions: Q1 "does the requirement apply to the feature?" (30 items). Q2 "does the judge's quoted phrase support the requirement?"
(only the items where the judge gave a quote). Prints percent agreement, Cohen's kappa and the number of items for each.
"""
import argparse
import csv
import json
from pathlib import Path

KEY_SENTENCE = ("e1 = Claude ({m1}), e2 = Gemini ({m2}); both are AI raters used instead of human raters with the teacher's approval. "
                "This is agreement between two AI raters, not human or inter-annotator agreement. AI raters used instead of human raters with teacher's approval; agreement between AIs only.")


def percent_agreement(a: list[bool], b: list[bool]) -> float:
    if len(a) != len(b) or not a:
        raise ValueError("need two non-empty lists of equal length")
    return sum(x == y for x, y in zip(a, b)) / len(a)


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa for two binary raters. None when it is undefined (chance agreement is 1: no variation in the labels)."""
    n = len(a)
    po = percent_agreement(a, b)
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    if pe == 1.0:
        return None
    return (po - pe) / (1 - pe)


def _b(v: str) -> bool | None:
    v = (v or "").strip().lower()
    return True if v == "true" else False if v == "false" else None


def read_ratings(path: Path) -> dict[int, dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return {int(r["sample_no"]): {"applies": _b(r["applies"]), "supports": _b(r.get("quote_supports", "")), "note": r.get("note", "")}
                for r in csv.DictReader(f)}


def read_key(path: Path) -> dict[int, dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return {int(r["sample_no"]): {"desc": r["desc_id"], "asvs": r["asvs_id"], "applies": _b(r["judge_applies"]),
                                      "quote": r["judge_quote"], "phrase_valid": _b(r["judge_phrase_valid"])} for r in csv.DictReader(f)}


def fmt(x: float | None) -> str:
    return "undefined (no variation)" if x is None else f"{x:.3f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", type=Path, required=True)
    ap.add_argument("--e2", type=Path, required=True)
    ap.add_argument("--key", type=Path, required=True, help="the judge's own decisions (judge_key.csv)")
    ap.add_argument("--meta-e1", type=Path, default=Path("docs/human_rating/rater_e1.json"))
    ap.add_argument("--meta-e2", type=Path, default=Path("docs/human_rating/rater_e2.json"))
    ap.add_argument("--write", type=Path)
    a = ap.parse_args()
    r1, r2, key = read_ratings(a.e1), read_ratings(a.e2), read_key(a.key)
    m1 = json.loads(a.meta_e1.read_text(encoding="utf-8"))
    m2 = json.loads(a.meta_e2.read_text(encoding="utf-8"))
    ids = sorted(set(r1) & set(r2) & set(key))
    q1 = [i for i in ids if r1[i]["applies"] is not None and r2[i]["applies"] is not None]
    q2 = [i for i in ids if r1[i]["supports"] is not None and r2[i]["supports"] is not None]
    lines = ["# Agreement between two AI raters on the applicability judge's decisions", "", KEY_SENTENCE.format(m1=m1["model"], m2=m2["model"]), "",
             "Questions: Q1 = does the requirement apply to the feature? Q2 = does the judge's quoted phrase support the requirement? "
             "Sample: fixed seed, see `sample_manifest.json`; raters worked alone with the same instructions and never saw each other's answers, "
             "the judge's answers or the gold lists. The judge is `gemini-3.5-flash-lite`; e2 is a different Gemini model.", "",
             "| question | items | percent agreement e1-e2 | Cohen's kappa e1-e2 |", "|---|---|---|---|"]
    out = {}
    for name, sel, field in (("Q1 applies?", q1, "applies"), ("Q2 quote supports?", q2, "supports")):
        if not sel:
            lines.append(f"| {name} | 0 | n/a | n/a |")
            continue
        x, y = [r1[i][field] for i in sel], [r2[i][field] for i in sel]
        pa, k = percent_agreement(x, y), cohen_kappa(x, y)
        out[name] = (len(sel), pa, k)
        lines.append(f"| {name} | {len(sel)} | {pa:.3f} | {fmt(k)} |")
    lines += ["", "## Agreement of each rater with the judge itself (Q1 only)", "",
              "The judge gives no answer to Q2: its quotes are only checked by code for being verbatim in the description.", "",
              "| rater | items | percent agreement with the judge | Cohen's kappa with the judge |", "|---|---|---|---|"]
    for tag, r in (("e1", r1), ("e2", r2)):
        sel = [i for i in q1 if key[i]["applies"] is not None]
        x, j = [r[i]["applies"] for i in sel], [key[i]["applies"] for i in sel]
        lines.append(f"| {tag} | {len(sel)} | {percent_agreement(x, j):.3f} | {fmt(cohen_kappa(x, j))} |")
    def cnt(vals):
        return f"{sum(1 for v in vals if v)} true / {sum(1 for v in vals if v is False)} false"
    jq1 = [i for i in q1 if key[i]["applies"] is not None]
    lines += ["", "## Counts per class", "", "| | Q1 applies? (" + str(len(q1)) + " items) | Q2 supports? (" + str(len(q2)) + " items) |", "|---|---|---|",
              f"| e1 (Claude) | {cnt([r1[i]['applies'] for i in q1])} | {cnt([r1[i]['supports'] for i in q2])} |",
              f"| e2 (Gemini) | {cnt([r2[i]['applies'] for i in q1])} | {cnt([r2[i]['supports'] for i in q2])} |",
              f"| judge | {cnt([key[i]['applies'] for i in jq1])} | (no answer) |", "",
              "2x2 tables for Q1 (rows = first rater, columns = second rater):", "",
              "| pair | both true | first true, second false | first false, second true | both false |", "|---|---|---|---|---|"]
    for name, xa, xb in (("e1 vs e2", [r1[i]["applies"] for i in q1], [r2[i]["applies"] for i in q1]),
                         ("e1 vs judge", [r1[i]["applies"] for i in jq1], [key[i]["applies"] for i in jq1]),
                         ("e2 vs judge", [r2[i]["applies"] for i in jq1], [key[i]["applies"] for i in jq1])):
        lines.append(f"| {name} | {sum(1 for x, y in zip(xa, xb) if x and y)} | {sum(1 for x, y in zip(xa, xb) if x and not y)} | "
                     f"{sum(1 for x, y in zip(xa, xb) if not x and y)} | {sum(1 for x, y in zip(xa, xb) if not x and not y)} |")
    lines += ["", "Q2 2x2 (e1 vs e2): both true " + str(sum(1 for i in q2 if r1[i]['supports'] and r2[i]['supports'])) +
              ", e1 true / e2 false " + str(sum(1 for i in q2 if r1[i]['supports'] and not r2[i]['supports'])) +
              ", e1 false / e2 true " + str(sum(1 for i in q2 if not r1[i]['supports'] and r2[i]['supports'])) +
              ", both false " + str(sum(1 for i in q2 if not r1[i]['supports'] and not r2[i]['supports'])) + ".", ""]
    n_valid = sum(1 for i in q2 if key[i]["phrase_valid"])
    lines += ["", f"Judge quotes rated in Q2: {len(q2)}; of these the quote is verbatim in the description (deterministic check): {n_valid}.", ""]

    def table(title, rows, header):
        lines.extend([f"## {title}", ""])
        if not rows:
            lines.extend(["None.", ""])
            return
        lines.extend([header, "|" + "---|" * (header.count("|") - 1)])
        lines.extend(rows)
        lines.append("")

    def label(i):
        return f"{i} | {key[i]['desc']} | {key[i]['asvs']}"

    table("Q1 disagreements e1 vs e2", [f"| {label(i)} | {r1[i]['applies']} | {r2[i]['applies']} | {key[i]['applies']} |" for i in q1 if r1[i]["applies"] != r2[i]["applies"]],
          "| item | description | requirement | e1 | e2 | judge |")
    table("Q1 disagreements e1 vs the judge", [f"| {label(i)} | {r1[i]['applies']} | {key[i]['applies']} | {r1[i]['note'][:140]} |" for i in q1 if r1[i]["applies"] != key[i]["applies"]],
          "| item | description | requirement | e1 | judge | e1's note |")
    table("Q1 disagreements e2 vs the judge", [f"| {label(i)} | {r2[i]['applies']} | {key[i]['applies']} | {r2[i]['note'][:140]} |" for i in q1 if r2[i]["applies"] != key[i]["applies"]],
          "| item | description | requirement | e2 | judge | e2's note |")
    table("Q2 disagreements e1 vs e2", [f"| {label(i)} | {r1[i]['supports']} | {r2[i]['supports']} |" for i in q2 if r1[i]["supports"] != r2[i]["supports"]],
          "| item | description | requirement | e1 | e2 |")
    lines += ["## Failed rating calls", "", f"e1 (Claude): {m1.get('failed_calls', 'not recorded')} failed of {m1.get('calls', 'not recorded')}. "
              f"e2 (Gemini): {m2.get('failed_calls', 'not recorded')} failed of {m2.get('calls', 'not recorded')}.", ""]
    text = "\n".join(lines)
    print(text)
    if a.write:
        a.write.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
