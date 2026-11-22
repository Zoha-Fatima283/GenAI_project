"""Live check (needs GEMINI_API_KEY): derive candidates for one description and judge them.

    python -m scripts.smoke_judge "Users can access another customer's invoice by changing the ID"
"""
import sys

from securespec.derive import derive_candidates
from securespec.judge import judge_candidates

DEFAULT = ("Users can access another customer's invoice by changing the invoice ID in the URL. "
           "Ensure every requested record is checked against the authenticated user's permissions.")


def main():
    desc = " ".join(sys.argv[1:]) or DEFAULT
    cs = derive_candidates(desc, top_k=12)
    res = judge_candidates(desc, cs.capabilities, cs.candidates)
    print("capabilities:", cs.capabilities)
    for c in cs.candidates:
        j = res.judgements.get(c.requirement.asvs_id)
        if j is None:
            print(f"  ?  {c.requirement.asvs_id}  (not judged)")
            continue
        flag = "YES" if j.applies else "no "
        ok = "" if not j.applies else (" [phrase ok]" if j.phrase_valid else " [PHRASE NOT FOUND]")
        print(f"  {flag} {c.requirement.asvs_id}{ok}  {j.reason}")
    for w in res.warnings:
        print("warning:", w)


if __name__ == "__main__":
    main()