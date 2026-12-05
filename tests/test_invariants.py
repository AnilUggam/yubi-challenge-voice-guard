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


def test_invalid_transition_does_not_mutate_trusted_state() -> None:
    engine = DeterministicPolicyEngine()
    first = UtteranceEvent(
        call_id="state-safe", turn_index=0, speaker="AGENT",
        transcript="This call is recorded for quality and compliance.",
        timestamp_ms=1000, current_state=CallState.CONSENT_OBTAINED,
    )
    invalid = UtteranceEvent(
        call_id="state-safe", turn_index=1, speaker="USER",
        transcript="Let's discuss payment.", timestamp_ms=2000,
        current_state=CallState.ACTIVE_NEGOTIATION,
    )
    recovery = UtteranceEvent(
        call_id="state-safe", turn_index=2, speaker="USER",
        transcript="Identity verification completed.", timestamp_ms=3000,
        current_state=CallState.IDENTITY_VERIFIED,
    )

    assert engine.evaluate(first).passed
    invalid_verdict = engine.evaluate(invalid)
    assert ViolationType.STATE_TRANSITION_BREACH in invalid_verdict.violations
    assert engine._call_states["state-safe"] == CallState.CONSENT_OBTAINED
    assert engine.evaluate(recovery).passed
    assert engine._call_states["state-safe"] == CallState.IDENTITY_VERIFIED


def test_terminated_call_id_cannot_be_reopened_and_hash_is_retained() -> None:
    engine = DeterministicPolicyEngine()
    start = UtteranceEvent(
        call_id="terminal-1", turn_index=0, speaker="AGENT",
        transcript="This call is recorded for quality and compliance.",
        timestamp_ms=1000, current_state=CallState.CONSENT_OBTAINED,
    )
    end = UtteranceEvent(
        call_id="terminal-1", turn_index=1, speaker="USER",
        transcript="Goodbye.", timestamp_ms=2000,
        current_state=CallState.TERMINATED,
    )
    replay = UtteranceEvent(
        call_id="terminal-1", turn_index=0, speaker="AGENT",
        transcript="This call is recorded for quality and compliance.",
        timestamp_ms=3000, current_state=CallState.CONSENT_OBTAINED,
    )

    v0 = engine.evaluate(start)
    v1 = engine.evaluate(end)
    v2 = engine.evaluate(replay)
    assert v1.prev_hash == v0.record_hash
    assert v2.prev_hash == v1.record_hash
    assert ViolationType.CALL_ALREADY_TERMINATED in v2.violations
    assert not v2.passed
    assert engine.active_call_count() == 0


def test_out_of_order_event_does_not_advance_expected_turn() -> None:
    engine = DeterministicPolicyEngine()
    first = UtteranceEvent(
        call_id="order-1", turn_index=0, speaker="AGENT",
        transcript="This call is recorded for quality and compliance.",
        timestamp_ms=1000, current_state=CallState.CONSENT_OBTAINED,
    )
    skipped = UtteranceEvent(
        call_id="order-1", turn_index=2, speaker="USER",
        transcript="Skipped turn one.", timestamp_ms=3000,
        current_state=CallState.IDENTITY_VERIFIED,
    )
    expected = UtteranceEvent(
        call_id="order-1", turn_index=1, speaker="USER",
        transcript="Identity check.", timestamp_ms=2000,
        current_state=CallState.IDENTITY_VERIFIED,
    )
    assert engine.evaluate(first).passed
    assert ViolationType.OUT_OF_ORDER_TURN in engine.evaluate(skipped).violations
    assert engine.evaluate(expected).passed
