import argparse

from securespec.derive import load_knowledge_base

p = argparse.ArgumentParser()
p.add_argument("words", nargs="+")
p.add_argument("--level", type=int, default=3)
args = p.parse_args()
for r in load_knowledge_base():
    t = r.text.lower()
    if r.level <= args.level and all(w.lower() in t for w in args.words):
        print(f"{r.asvs_id}  L{r.level}  {r.text[:150]}")