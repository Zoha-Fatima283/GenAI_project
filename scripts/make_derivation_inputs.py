"""Write benchmark/derivation/inputs.json: the 50 feature descriptions of the requirement-derivation gold set, with EMPTY gold lists.

    python -m scripts.make_derivation_inputs

26 descriptions are the feature texts of the verification benchmark tasks (proposal, Table 11: "the 26 benchmark tasks plus 24 more
descriptions"); 24 are new and cover areas the tasks do not. The gold requirement sets are NOT drafted here: two members label
them independently (benchmark/derivation/README.md) and the system's output must not be looked at while labelling.
"""
import json
from pathlib import Path

from benchmark.verification.authoring.catalog import TASKS

OUT = Path("benchmark/derivation/inputs.json")

NEW = [
    ("Users can reset a forgotten password by receiving a reset link by email.", 1),
    ("Users can sign in with their Google account using OAuth 2.0 and are sent back to the application afterwards.", 1),
    ("A support page lets staff impersonate a customer so they can reproduce a problem the customer reported.", 2),
    ("Users can export their order history as a CSV file.", 1),
    ("Users can post comments on articles, and the comment text is shown to other readers with basic formatting.", 1),
    ("Users can upload a profile picture that is resized and shown on their public profile.", 1),
    ("The API issues a personal API key to a user, who then uses it to call the API from scripts.", 1),
    ("An endpoint receives webhooks from the payment provider and updates the status of the matching order.", 1),
    ("Users can turn on two-factor authentication with an authenticator app and must enter the code when they sign in.", 2),
    ("An admin endpoint takes a CSV file of new users and creates the accounts in the database.", 1),
    ("Users can create a public share link for a document so that anyone with the link can open it.", 1),
    ("The application stores each customer's saved payment cards so that checkout is faster next time.", 2),
    ("Users can invite teammates to their workspace by email and give each of them a role.", 1),
    ("Users can delete their account together with all of their data.", 1),
    ("An endpoint lets users search the product catalogue with filters for price and category.", 1),
    ("The application records every login attempt and every refused action so that security staff can review them.", 2),
    ("Users can send private messages to each other, and an unread counter is shown in the navigation bar.", 1),
    ("A scheduled job sends a weekly summary email to every subscribed user.", 1),
    ("The application generates a PDF invoice for an order and lets the customer download it.", 1),
    ("A mobile app signs in once and then uses a refresh token to obtain short-lived access tokens.", 2),
    ("An endpoint accepts a JSON document that describes a form and stores it so that other users can fill it in.", 1),
    ("Admins can change the role of any user, including promoting other users to admin.", 1),
    ("Users can add an external calendar by entering the address of its feed, which the server downloads every hour.", 1),
    ("A health endpoint reports to the load balancer whether the database and the cache connections are working.", 1),
]


def levels() -> dict[str, int]:
    rows = (json.loads(line) for line in Path("data/asvs_tagged.jsonl").read_text(encoding="utf-8").splitlines())
    return {r["asvs_id"]: r["level"] for r in rows}


def build() -> list[dict]:
    lv = levels()
    out = [{"id": f"drv-{n:02d}", "description": t.feature, "target_level": max(1, min(2, lv[t.asvs_id])),
            "gold_mandatory": [], "gold_recommended": [], "origin": f"verification task {t.id}"}
           for n, t in enumerate(TASKS, 1)]
    out += [{"id": f"drv-{n:02d}", "description": text, "target_level": level,
             "gold_mandatory": [], "gold_recommended": [], "origin": "new"}
            for n, (text, level) in enumerate(NEW, len(out) + 1)]
    return out


if __name__ == "__main__":
    data = build()
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"wrote {len(data)} descriptions to {OUT} ({sum(d['origin'] == 'new' for d in data)} new)")
