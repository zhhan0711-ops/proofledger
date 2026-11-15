"""Providers only summarize supplied Sandbox evidence; they cannot execute external actions."""
from typing import Protocol
try:
    from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError
except ImportError:  # Fake provider tests intentionally do not install/use the network client.
    OpenAI = None
    APIConnectionError = APIStatusError = APITimeoutError = RateLimitError = Exception
from ..config import OPENAI_API_KEY, OPENAI_MODEL
from ..schemas.agent_output import AgentOutputContract
from .rules import build_timeline, find_contradictions

SYSTEM_INSTRUCTIONS = """You organize synthetic dispute evidence. Never decide refunds, chargebacks, penalties, or funds. Do not invent facts. Cite only supplied evidence IDs. All output requires human review."""

class ProviderError(Exception): pass
class ProviderUnavailable(ProviderError): pass
class ProviderResponseError(ProviderError): pass
class LLMProvider(Protocol):
    name: str
    model: str
    def analyze(self, context: dict) -> AgentOutputContract: ...

class OpenAIResponsesProvider:
    name = "openai"
    def __init__(self):
        if OpenAI is None: raise ProviderUnavailable("OpenAI SDK is not installed")
        if not OPENAI_API_KEY: raise ProviderUnavailable("OPENAI_API_KEY is not configured")
        self.model = OPENAI_MODEL
        self.client = OpenAI(api_key=OPENAI_API_KEY, timeout=20.0, max_retries=0)
    def analyze(self, context: dict) -> AgentOutputContract:
        try:
            response = self.client.responses.parse(model=self.model, instructions=SYSTEM_INSTRUCTIONS, input=str(context), text_format=AgentOutputContract)
        except APITimeoutError as exc: raise ProviderUnavailable("OpenAI request timed out; no analysis was created") from exc
        except RateLimitError as exc: raise ProviderUnavailable("OpenAI rate limit reached; retry later") from exc
        except APIConnectionError as exc: raise ProviderUnavailable("OpenAI connection failed; no analysis was created") from exc
        except APIStatusError as exc: raise ProviderUnavailable(f"OpenAI service returned HTTP {exc.status_code}; no analysis was created") from exc
        if response.output_parsed is None: raise ProviderResponseError("OpenAI returned no parsable structured output")
        return response.output_parsed

def validate_result(result: AgentOutputContract, allowed: set[str]):
    linked = [result.evidence_strength, result.recommended_next_action, *result.contradictions, *result.missing_evidence, *result.policy_references]
    for item in linked:
        unknown = set(item.evidence_ids) - allowed
        if unknown:
            raise ProviderResponseError(f"Model referenced unknown evidence IDs: {sorted(unknown)}")

def build_context(case):
    evidence = [{"id": e.id, "type": e.type, "source": e.source, "summary": e.summary, "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None, "address": e.address, "reliability": e.reliability} for e in case.evidence]
    context = {"case_id": case.id, "claim": case.claimant_statement, "evidence": evidence, "deterministic_timeline": build_timeline(case.evidence), "deterministic_contradictions": find_contradictions(case)}
    return context
