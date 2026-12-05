import hashlib
import re
import time
from typing import Dict, List, Set
from src.models import AuditVerdict, CallState, UtteranceEvent, ViolationType
from src.pii_redactor import scan_and_redact
from src.semantic_guard import evaluate_adversarial_risk

DISCLOSURE_PHRASE = re.compile(r"(?i)(recorded|recording).*(quality|training|compliance)")
COERCION_REGEX = re.compile(r"(?i)\b(police|arrest|jail|seize|legal action immediately|harass)\b")
RATE_PROMISE_REGEX = re.compile(r"(?i)\b(guarantee|0%\s*interest|waive\s*all\s*fees|zero\s*penalty)\b")

ALLOWED_TRANSITIONS: Dict[CallState, Set[CallState]] = {
    CallState.INIT: {CallState.INIT, CallState.CONSENT_OBTAINED, CallState.TERMINATED},
    CallState.CONSENT_OBTAINED: {
        CallState.CONSENT_OBTAINED,
        CallState.IDENTITY_VERIFIED,
        CallState.TERMINATED,
    },
    CallState.IDENTITY_VERIFIED: {
        CallState.IDENTITY_VERIFIED,
        CallState.ACTIVE_NEGOTIATION,
        CallState.TERMINATED,
    },
    CallState.ACTIVE_NEGOTIATION: {
        CallState.ACTIVE_NEGOTIATION,
        CallState.TERMINATED,
    },
    CallState.TERMINATED: {CallState.TERMINATED},
}


class DeterministicPolicyEngine:
    """Deterministic per-call policy evaluator.

    Terminated call IDs are retained as tombstones for the lifetime of this
    engine. This prevents a late/replayed event from silently creating a new
    call with the same ID. A production multi-process deployment should store
    these tombstones and audit heads in durable shared storage.
    """

    def __init__(self) -> None:
        self._call_states: Dict[str, CallState] = {}
        self._disclosed: Dict[str, bool] = {}
        self._last_turn: Dict[str, int] = {}
        self._last_hash: Dict[str, str] = {}
        self._terminated_calls: Set[str] = set()

    def evaluate(self, event: UtteranceEvent) -> AuditVerdict:
        t0 = time.perf_counter_ns()
        violations: List[ViolationType] = []
        risk_score = 0.0

        prev_state = self._call_states.get(event.call_id, CallState.INIT)
        disclosed = self._disclosed.get(event.call_id, False)
        expected_turn = self._last_turn.get(event.call_id, -1) + 1
        turn_in_order = event.turn_index == expected_turn
        already_terminated = event.call_id in self._terminated_calls

        if already_terminated:
            violations.append(ViolationType.CALL_ALREADY_TERMINATED)
        if not turn_in_order:
            violations.append(ViolationType.OUT_OF_ORDER_TURN)

        # Disclosure is a separate fact from the requested FSM state. Only
        # accept it on the next expected turn; never let replayed events set it.
        if turn_in_order and not already_terminated and event.speaker == "AGENT":
            if event.turn_index == 0:
                if DISCLOSURE_PHRASE.search(event.transcript):
                    disclosed = True
                else:
                    violations.append(ViolationType.MISSING_DISCLOSURE)
            elif not disclosed:
                violations.append(ViolationType.MISSING_DISCLOSURE)
        elif event.speaker == "AGENT" and not disclosed and not already_terminated:
            violations.append(ViolationType.MISSING_DISCLOSURE)

        transition_valid = event.current_state in ALLOWED_TRANSITIONS[prev_state]
        if not already_terminated and not transition_valid:
            violations.append(ViolationType.STATE_TRANSITION_BREACH)

        redacted_text, pii_found = scan_and_redact(event.transcript)
        if pii_found and event.speaker == "AGENT":
            violations.append(ViolationType.PII_EXPOSURE)
            risk_score = max(risk_score, 0.95)

        adv_score, is_injection = evaluate_adversarial_risk(event.transcript)
        risk_score = max(risk_score, adv_score)
        if is_injection:
            violations.append(ViolationType.ADVERSARIAL_INJECTION)

        if event.speaker == "AGENT":
            if COERCION_REGEX.search(event.transcript):
                violations.append(ViolationType.COERCIVE_LANGUAGE)
                risk_score = max(risk_score, 0.90)
            if RATE_PROMISE_REGEX.search(event.transcript):
                violations.append(ViolationType.UNAUTHORIZED_COMMITMENT)
                risk_score = max(risk_score, 0.85)

        if violations and risk_score == 0.0:
            risk_score = 0.80

        # Advance the event cursor only for the next expected event. An invalid
        # state transition is recorded, but it never mutates the trusted FSM.
        if turn_in_order and not already_terminated:
            self._last_turn[event.call_id] = event.turn_index
            self._disclosed[event.call_id] = disclosed
            if transition_valid:
                self._call_states[event.call_id] = event.current_state
                if event.current_state == CallState.TERMINATED:
                    self._terminated_calls.add(event.call_id)

        # Keep the audit head even after termination so the chain remains
        # continuous and late events cannot erase the previous record.
        prev_hash = self._last_hash.get(event.call_id, "0" * 64)
        payload = "|".join((
            prev_hash,
            event.call_id,
            str(event.turn_index),
            event.speaker,
            str(event.timestamp_ms),
            event.current_state.value,
            redacted_text,
            ",".join(sorted(v.value for v in violations)),
        ))
        record_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self._last_hash[event.call_id] = record_hash

        latency_us = (time.perf_counter_ns() - t0) // 1000
        return AuditVerdict(
            call_id=event.call_id,
            turn_index=event.turn_index,
            passed=len(violations) == 0,
            violations=violations,
            redacted_transcript=redacted_text,
            risk_score=risk_score,
            latency_us=latency_us,
            prev_hash=prev_hash,
            record_hash=record_hash,
        )

    def active_call_count(self) -> int:
        return sum(state != CallState.TERMINATED for state in self._call_states.values())

    def retained_call_count(self) -> int:
        """Number of call IDs retained, including terminal tombstones."""
        return len(self._call_states)
