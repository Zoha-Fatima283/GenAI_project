"""Per-run limits shared by every requirement of one run: wall-clock deadline, cancellation, and a cost cap.
Thread-safe. A tripped budget never fails the run: the remaining requirements simply become Insufficient Evidence."""
import threading
import time
from dataclasses import dataclass, field


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0            # includes thinking tokens, which are billed as output
    cached_tokens: int = 0


@dataclass
class RunBudget:
    deadline_s: float = 600.0
    max_cost_usd: float = 1.0
    # Checked 2026-12-01 against Google's price list (paid tier, standard). One pair prices BOTH the agent and the verifier calls, so it is
    # set to the dearer model (gemini-3.5-flash-lite: 0.30 in / 2.50 out; the verifier gemini-3.1-flash-lite is 0.25 / 1.50). Estimates run slightly high.
    price_in_per_m: float = 0.30       # USD per million input tokens
    price_out_per_m: float = 2.50      # USD per million output tokens (thinking tokens are billed as output)
    cached_input_factor: float = 0.10  # cached input costs 10% of the normal input price
    cancel_event: threading.Event = field(default_factory=threading.Event)
    started: float = field(default_factory=time.monotonic)
    _spent: float = 0.0
    _calls: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def remaining_s(self) -> float:
        return max(0.0, self.deadline_s - (time.monotonic() - self.started))

    def charge(self, u: Usage) -> float:
        cost = (max(0, u.input_tokens - u.cached_tokens) * self.price_in_per_m
                + u.cached_tokens * self.price_in_per_m * self.cached_input_factor + u.output_tokens * self.price_out_per_m) / 1_000_000
        with self._lock:
            self._spent += cost
            self._calls += 1
        return cost

    @property
    def spent_usd(self) -> float:
        with self._lock:
            return self._spent

    @property
    def calls(self) -> int:
        with self._lock:
            return self._calls

    def stop_reason(self) -> str | None:
        if self.cancel_event.is_set():
            return "cancelled"
        if self.remaining_s() <= 1.0:
            return "timeout"
        if self.spent_usd >= self.max_cost_usd:
            return "cost_cap"
        return None
