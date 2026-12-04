"""Convert the official OWASP ASVS 5.0.0 export (CSV or JSON) into data/asvs_v5.jsonl.
Usage:  python scripts/import_asvs.py path/to/asvs.csv
The official column names may differ: edit COLUMN_MAP after running with --show-columns."""
import csv
import json
import pathlib
import sys

COLUMN_MAP = {            # our field -> candidate column names in the official file
    "chapter": ["chapter_name", "chapter", "Chapter"],
    "section": ["section_name", "section", "Section"],
    "number":  ["req_id", "shortcode", "id", "ID"],
    "text":    ["req_description", "description", "Description", "text"],
    "level":   ["L", "level", "Level"],
}

def pick(row, names):
    for n in names:
        if n in row and row[n] not in (None, ""):
            return row[n]
    return ""

def level_of(row):
    v = str(pick(row, COLUMN_MAP["level"])).strip()
    if v.isdigit(): return int(v)
    for lv in (1, 2, 3):                         # some exports use columns L1/L2/L3
        if str(row.get(f"L{lv}", "")).strip() not in ("", "0", "False", "false"):
            return lv
    return 3

def main(path):
    p = pathlib.Path(path)
    rows = json.load(open(p, encoding="utf-8")) if p.suffix == ".json" else list(csv.DictReader(open(p, encoding="utf-8-sig")))
    if isinstance(rows, dict):
        rows = rows.get("requirements", rows.get("Requirements", []))
    if "--show-columns" in sys.argv:
        print(list(rows[0].keys())); return
    out = pathlib.Path("data/asvs_v5.jsonl"); n = 0
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            num = str(pick(r, COLUMN_MAP["number"])).strip()
            text = pick(r, COLUMN_MAP["text"]).strip()
            if not num or not text: continue
            f.write(json.dumps({"asvs_id": f"v5.0.0-{num.lstrip('vV').replace('5.0.0-','')}",
                "chapter": pick(r, COLUMN_MAP["chapter"]), "section": pick(r, COLUMN_MAP["section"]),
                "text": text, "level": level_of(r), "capability_tags": [], "verifiability": "code"}) + "\n"); n += 1
    print(f"wrote {n} requirements to {out}")

if __name__ == "__main__":
    main(sys.argv[1])
