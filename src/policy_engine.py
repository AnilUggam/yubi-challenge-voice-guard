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
    def __init__(self) -> None:
        self._call_states: Dict[str, CallState] = {}
        self._disclosed: Dict[str, bool] = {}
        self._last_turn: Dict[str, int] = {}
        self._last_hash: Dict[str, str] = {}

    def evaluate(self, event: UtteranceEvent) -> AuditVerdict:
        t0 = time.perf_counter_ns()
        violations: List[ViolationType] = []
        risk_score = 0.0

        prev_state = self._call_states.get(event.call_id, CallState.INIT)
        disclosed = self._disclosed.get(event.call_id, False)
        expected_turn = self._last_turn.get(event.call_id, -1) + 1

        # Invariant 0: Strict turn monotonicity
        if event.turn_index != expected_turn:
            violations.append(ViolationType.OUT_OF_ORDER_TURN)

        # Invariant 1: Mandatory recording disclosure on turn 0 by AGENT
        if event.speaker == "AGENT":
            if event.turn_index == 0:
                if DISCLOSURE_PHRASE.search(event.transcript):
                    disclosed = True
                else:
                    violations.append(ViolationType.MISSING_DISCLOSURE)
            elif not disclosed:
                violations.append(ViolationType.MISSING_DISCLOSURE)

        # Invariant 2: Strict FSM state transition enforcement
        if event.current_state not in ALLOWED_TRANSITIONS[prev_state]:
            violations.append(ViolationType.STATE_TRANSITION_BREACH)

        # Invariant 3: Zero unredacted PII/secrets in agent output
        redacted_text, pii_found = scan_and_redact(event.transcript)
        if pii_found and event.speaker == "AGENT":
            violations.append(ViolationType.PII_EXPOSURE)
            risk_score = max(risk_score, 0.95)

        # Invariant 4: Regulatory speech compliance & adversarial injection defense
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

        # Update state (evict completed calls to bound memory at 100k+ scale)
        if event.current_state == CallState.TERMINATED:
            self._call_states.pop(event.call_id, None)
            self._disclosed.pop(event.call_id, None)
            self._last_turn.pop(event.call_id, None)
        else:
            self._call_states[event.call_id] = event.current_state
            self._disclosed[event.call_id] = disclosed
            self._last_turn[event.call_id] = event.turn_index

        # Tamper-evident SHA-256 hash chain per call
        prev_hash = self._last_hash.get(event.call_id, "0" * 64)
        payload = f"{prev_hash}|{event.call_id}|{event.turn_index}|{redacted_text}|{violations}"
        record_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        if event.current_state == CallState.TERMINATED:
            self._last_hash.pop(event.call_id, None)
        else:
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
        return len(self._call_states)
