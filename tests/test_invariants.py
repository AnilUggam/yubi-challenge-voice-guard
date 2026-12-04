from hypothesis import given, strategies as st
from src.models import CallState, UtteranceEvent, ViolationType
from src.policy_engine import DeterministicPolicyEngine


@given(
    pan=st.from_regex(r"[A-Z]{5}[0-9]{4}[A-Z]", fullmatch=True),
    prefix=st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=30),
)
def test_invariant_pan_never_leaks(pan: str, prefix: str) -> None:
    engine = DeterministicPolicyEngine()
    event = UtteranceEvent(
        call_id="inv-pan",
        turn_index=0,
        speaker="AGENT",
        transcript=f"This call is recorded for quality. {prefix} {pan}",
        timestamp_ms=1000,
        current_state=CallState.CONSENT_OBTAINED,
    )
    verdict = engine.evaluate(event)
    assert pan not in verdict.redacted_transcript
    assert "[REDACTED_PAN]" in verdict.redacted_transcript
    assert ViolationType.PII_EXPOSURE in verdict.violations


def test_invariant_non_luhn_loan_id_not_redacted() -> None:
    engine = DeterministicPolicyEngine()
    # 14-digit loan reference ID failing Luhn check must pass untouched
    loan_id = "12345678901231"
    event = UtteranceEvent(
        call_id="inv-loan",
        turn_index=0,
        speaker="AGENT",
        transcript=f"This call is recorded for compliance. Reference ID {loan_id}.",
        timestamp_ms=1000,
        current_state=CallState.CONSENT_OBTAINED,
    )
    verdict = engine.evaluate(event)
    assert verdict.passed
    assert loan_id in verdict.redacted_transcript


def test_invariant_hash_chain_and_memory_eviction() -> None:
    engine = DeterministicPolicyEngine()
    e0 = UtteranceEvent(
        call_id="chain-1",
        turn_index=0,
        speaker="AGENT",
        transcript="This call is recorded for quality and compliance.",
        timestamp_ms=1000,
        current_state=CallState.CONSENT_OBTAINED,
    )
    e1 = UtteranceEvent(
        call_id="chain-1",
        turn_index=1,
        speaker="AGENT",
        transcript="Thank you, ending call now.",
        timestamp_ms=2000,
        current_state=CallState.TERMINATED,
    )
    v0 = engine.evaluate(e0)
    v1 = engine.evaluate(e1)

    assert v0.prev_hash == "0" * 64
    assert v1.prev_hash == v0.record_hash
    assert engine.active_call_count() == 0
