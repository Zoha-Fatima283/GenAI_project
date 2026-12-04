"""All drafted test tasks and the item JSON they produce."""
from . import tasks_access, tasks_auth_inj, tasks_other
from .framework import Incomplete, Task

TASKS: list[Task] = tasks_access.TASKS + tasks_auth_inj.TASKS + tasks_other.TASKS
INCOMPLETE: list[Incomplete] = tasks_access.INCOMPLETE + tasks_other.INCOMPLETE

STATUS = "draft: truth labels proposed by an AI assistant; two members must label independently, third resolves (kappa)"
SOURCE = "ai-drafted"


def _base(**kw) -> dict:
    return {"split": "test", "assumptions": [], "source": SOURCE, "label_status": STATUS, **kw}


def items() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for t in TASKS:
        for variant, files, truth, why in (("vuln", t.vuln, "Violated", t.why_vuln), ("secure", t.secure, "Satisfied", t.why_secure)):
            item_id = f"{t.id}_{variant}"
            out[item_id] = _base(
                id=item_id, pair=t.id, kind="complete", category=t.category, mode=t.mode, feature_description=t.feature,
                files=files, changed=t.changed, requirements=[{"asvs_id": t.asvs_id, "truth": truth, "why": why}], note=t.note)
    for i in INCOMPLETE:
        out[i.id] = _base(
            id=i.id, pair=i.id, kind="incomplete", category=i.category, mode=i.mode, feature_description=i.feature,
            files=i.files, changed=i.changed,
            requirements=[{"asvs_id": i.asvs_id, "truth": "Insufficient Evidence", "why": i.why}], note=i.note)
    return out
