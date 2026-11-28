"""verify_requirement(req, ctx): the function the service calls for each confirmed requirement."""
import logging

from securespec.config import settings
from securespec.context.tools import RepoContext
from securespec.schemas import DerivedRequirement, Verdict, VerificationResult
from securespec.verify import prompts
from securespec.verify.agent import _same_finding, run_agent, verify_claim
from securespec.verify.budget import RunBudget
from securespec.verify.decide import decide
from securespec.verify.model import AgentModel, GeminiAgentModel
from securespec.verify.types import AgentClaim, StaticResult

log = logging.getLogger(__name__)
_default_budget = RunBudget()


def default_model() -> AgentModel:
    return GeminiAgentModel(settings.verify_model, judge_model=settings.verifier_model)


def produce_claim(model: AgentModel, req: DerivedRequirement, ctx: RepoContext, budget: RunBudget) -> tuple[AgentClaim | None, list[str]]:
    """Agent sample(s) + independent verifier. A Violated claim needs a second, independent sample that agrees."""
    flags: list[str] = []
    claim, problem = run_agent(model, req, ctx.fork(), budget)
    if problem:
        flags.append(f"agent:{problem}")
    if claim is None or claim.verdict == Verdict.INSUFFICIENT:
        return claim, flags
    claim.verifier_agrees = verify_claim(model, req, claim, ctx, budget)
    if claim.verdict == Verdict.VIOLATED and claim.verifier_agrees:
        second, p2 = run_agent(model, req, ctx.fork(), budget)
        if p2:
            flags.append(f"agent2:{p2}")
        if second is not None and _same_finding(claim, second):
            claim.agreeing_samples = 2
    return claim, flags


def verify_requirement(req: DerivedRequirement, ctx: RepoContext, *, model: AgentModel | None = None) -> VerificationResult:
    budget = getattr(ctx, "run", None) or _default_budget
    model = model or default_model()
    st = getattr(ctx, "static", None)
    static = st.for_requirement(req.requirement.asvs_id) if st is not None else StaticResult(ran=False, error="not run")
    claim, flags = produce_claim(model, req, ctx, budget)
    result = decide(req, claim, static, ctx)
    result.flags = [*result.flags, *flags, f"prompt:{prompts.AGENT_VERSION}/{prompts.VERIFIER_VERSION}", f"model:{settings.verify_model}"]
    stop = budget.stop_reason()
    if stop in ("cost_cap", "timeout", "cancelled"):
        result.flags.append(f"budget:{stop}")
    return result
