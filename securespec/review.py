"""Developer review of the derived list (F3): promote, demote, remove, confirm. Every change is logged.

Only confirmed requirements go on to verification. Not-applicable items (including
process-only ones) are listed but cannot be promoted or confirmed, because the product
cannot verify them from source code.
"""
from datetime import datetime, timezone
from typing import List, Optional, Sequence

from securespec.classify import MAX_MANDATORY
from securespec.pipeline import DerivationRun, EditEvent
from securespec.schemas import DerivedRequirement, ReqClass

MAX_CONFIRMED = MAX_MANDATORY
_ORDER = {ReqClass.MANDATORY: 0, ReqClass.RECOMMENDED: 1, ReqClass.NOT_APPLICABLE: 2}


def _find(run: DerivationRun, asvs_id: str) -> DerivedRequirement:
    for d in run.requirements:
        if d.requirement.asvs_id == asvs_id:
            return d
    raise KeyError(f"{asvs_id} is not in the list")


def _log(run: DerivationRun, action: str, asvs_id: str, frm: Optional[ReqClass], to: Optional[ReqClass]):
    run.edit_log.append(EditEvent(
        time=datetime.now(timezone.utc).isoformat(timespec="seconds"), action=action, asvs_id=asvs_id,
        from_cls=frm.value if frm else None, to_cls=to.value if to else None))


def _resort(run: DerivationRun) -> None:
    run.requirements.sort(key=lambda d: _ORDER[d.cls])   # stable: keeps rank order inside a class


def _count(run: DerivationRun, cls: ReqClass) -> int:
    return sum(1 for d in run.requirements if d.cls == cls)


def promote(run: DerivationRun, asvs_id: str) -> None:
    d = _find(run, asvs_id)
    if d.cls != ReqClass.RECOMMENDED:
        raise ValueError(f"only Recommended items can be promoted ({asvs_id} is {d.cls.value})")
    if _count(run, ReqClass.MANDATORY) >= MAX_MANDATORY:
        raise ValueError(f"at most {MAX_MANDATORY} Mandatory requirements per run")
    d.cls = ReqClass.MANDATORY
    _log(run, "promote", asvs_id, ReqClass.RECOMMENDED, ReqClass.MANDATORY)
    _resort(run)


def demote(run: DerivationRun, asvs_id: str) -> None:
    d = _find(run, asvs_id)
    if d.cls != ReqClass.MANDATORY:
        raise ValueError(f"only Mandatory items can be demoted ({asvs_id} is {d.cls.value})")
    d.cls = ReqClass.RECOMMENDED
    d.confirmed = False
    _log(run, "demote", asvs_id, ReqClass.MANDATORY, ReqClass.RECOMMENDED)
    _resort(run)


def remove(run: DerivationRun, asvs_id: str) -> None:
    d = _find(run, asvs_id)
    run.requirements.remove(d)
    _log(run, "remove", asvs_id, d.cls, None)


def confirm(run: DerivationRun, asvs_ids: Optional[Sequence[str]] = None) -> None:
    """Confirm the given IDs, or every Mandatory item when none are given."""
    if asvs_ids is None:
        targets = [d for d in run.requirements if d.cls == ReqClass.MANDATORY]
    else:
        targets = [_find(run, i) for i in asvs_ids]
        bad = [d.requirement.asvs_id for d in targets if d.cls == ReqClass.NOT_APPLICABLE]
        if bad:
            raise ValueError(f"not-applicable items cannot be confirmed: {', '.join(bad)}")
    total = len({d.requirement.asvs_id for d in run.requirements if d.confirmed}
                | {d.requirement.asvs_id for d in targets})
    if total > MAX_CONFIRMED:
        raise ValueError(f"at most {MAX_CONFIRMED} requirements can be confirmed per run")
    for d in targets:
        if not d.confirmed:
            d.confirmed = True
            _log(run, "confirm", d.requirement.asvs_id, d.cls, d.cls)


def confirmed_requirements(run: DerivationRun) -> List[DerivedRequirement]:
    return [d for d in run.requirements if d.confirmed]