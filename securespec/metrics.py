"""Metrics for requirement derivation (Table 13). Pure functions, no API, no model."""
from typing import Hashable, Iterable, List, Sequence, Set, Tuple


def recall_at_k(gold: Set[str], ranked: Sequence[str], k: int) -> float:
    """Share of gold requirements found in the top k of the ranked candidate list."""
    if not gold:
        raise ValueError("gold set is empty")
    return len(set(gold) & set(ranked[:k])) / len(gold)


def set_counts(pred: Set[str], gold: Set[str]) -> Tuple[int, int, int]:
    """(true positives, false positives, false negatives)."""
    return len(pred & gold), len(pred - gold), len(gold - pred)


def prf(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    """(precision, recall, F1); a zero denominator gives 0.0."""
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def item_f1(pred: Set[str], gold: Set[str]) -> float:
    """F1 for one description; predicting nothing when nothing is expected is a perfect 1.0."""
    if not pred and not gold:
        return 1.0
    return prf(*set_counts(pred, gold))[2]


def class_accuracy(pred_m: Set[str], pred_r: Set[str],
                   gold_m: Set[str], gold_r: Set[str]) -> Tuple[int, int]:
    """Mandatory-vs-Recommended accuracy over requirements that are in the gold lists AND
    were predicted as Mandatory or Recommended. Returns (correct, total)."""
    correct = total = 0
    for i in (gold_m | gold_r) & (pred_m | pred_r):
        total += 1
        correct += int((i in gold_m) == (i in pred_m))
    return correct, total


def cohen_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float:
    """Cohen's kappa for two labellers' labels over the same items."""
    if len(a) != len(b) or not a:
        raise ValueError("label lists must be non-empty and the same length")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(l) / n) * (b.count(l) / n) for l in set(a) | set(b))
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def valid_id_rate(judge_results: Iterable) -> float:
    """Share of IDs returned by the judge that were real candidates (not invented).
    Uses JudgeResult.judgements and the 'unknown id ignored' warnings."""
    valid = unknown = 0
    for r in judge_results:
        unknown += sum(w.startswith("unknown id ignored") for w in r.warnings)
        valid += len(r.judgements) + sum(w.startswith("duplicate judgement ignored") for w in r.warnings)
    total = valid + unknown
    return 1.0 if total == 0 else valid / total


def citation_correctness(judge_results: Iterable) -> float:
    """Among requirements judged applicable, the share whose quoted trigger phrase is
    really in the description."""
    applies = valid = 0
    for r in judge_results:
        for j in r.judgements.values():
            if j.applies:
                applies += 1
                valid += int(j.phrase_valid)
    return 1.0 if applies == 0 else valid / applies