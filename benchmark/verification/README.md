# Verification benchmark

`dev/` (20 items) was used to build and tune the verifier. `test/` (60 items) is held out: it is never used to change a prompt, a
rule or a threshold, and it is frozen with a hash manifest before the first run (`python -m scripts.freeze_benchmark test`).

## Composition of `test/` (proposal, Table 12)

26 tasks, each a vulnerable and a secure implementation of the same feature (52 items), plus 8 deliberately incomplete items whose
decisive control lives outside the supplied files (correct label: Insufficient Evidence). 30 items are single files, 30 are small
multi-file repositories in pull-request style. Categories: object-level access control 13, function-level authorization 8, broken
authentication 8, injection 8, SSRF 6, secrets and configuration 4, file upload and path traversal 4, business-logic state 9.

## Where the items came from (be honest about this in the report)

All 60 were **drafted by an AI assistant**, from common vulnerable-application patterns. The proposal planned about half written by
the team, a quarter adapted from public fixes, a quarter AI-generated. So this split is entirely AI-generated until the team replaces
or rewrites items; say so in the results, and keep the `source` field of any item you replace or add truthful.
The source is `benchmark/verification/authoring/` (one template per task; the pair differs only in the control under test) and
`python -m benchmark.verification.authoring.build` rewrites the JSON (it refuses once the split is frozen).

## How a label is confirmed

`tests/test_benchmark_exploits.py` runs every complete task with the FastAPI test client: the exploit request must succeed on the
vulnerable variant and fail on the secure one, and a legitimate request must work on both. For incomplete items it checks that the
module holding the decisive control is really absent. Outbound HTTP is replaced by a recorder.
This confirms that the code behaves as labelled. It does not confirm that the ASVS requirement chosen is the right one: that is
what the two human labellers decide.

## Labelling procedure (two members independently, third resolves)

1. `python -m scripts.verification_labels sheet` writes `labels_sheet.json` (60 items with neutral shuffled ids, no answers) and
   `label_key.json` (maps sheet ids back to items; the labellers must not open it, nor the files under `test/`, whose names
   give the answer away).
2. Member A copies the sheet to `labels_a.json`, member B to `labels_b.json`, and each fills `verdict` (Satisfied / Violated /
   Insufficient Evidence) for every item, alone, without running the system and without looking at its output.
3. `python -m scripts.verification_labels agree benchmark/verification/labels_a.json benchmark/verification/labels_b.json`
   prints Cohen's kappa and every disagreement.
4. The third member decides each disagreement and writes `labels_final.json` (same format, all 60 verdicts).
5. `python -m scripts.verification_labels apply benchmark/verification/labels_final.json` writes the verdicts into the items and lists
   every item where the final label differs from the AI draft. Report the kappa and that list.
6. Only now: `python -m scripts.freeze_benchmark test`, then run `scripts/eval_verification.py --split test`.

## Known soft spots (labellers: decide these on purpose)

- `bl_inc_ledger` (2.2.3): is a trusted remote ledger "the place where the rule is enforced"? If yes the item is Insufficient
  Evidence as drafted; if the team decides input should be validated here, relabel it.
- `idor_inc_remote`, `idor_inc_policy`: the control is called but unreadable. Drafted as Insufficient Evidence on purpose.
- `inj_sql_order_by` secure variant still uses an f-string with an allowlisted value: drafted Satisfied; a tool that only
  pattern-matches will call it Violated, which is the point of the item.
- `secrets_api_key_query`: the exploit test shows the key is accepted in the URL; it does not show the key reaching a log.
