from enum import Enum
from typing import Dict, List
from pydantic import BaseModel, Field


class CallState(str, Enum):
    INIT = "INIT"
    CONSENT_OBTAINED = "CONSENT_OBTAINED"
    IDENTITY_VERIFIED = "IDENTITY_VERIFIED"
    ACTIVE_NEGOTIATION = "ACTIVE_NEGOTIATION"
    TERMINATED = "TERMINATED"


class UtteranceEvent(BaseModel):
    call_id: str = Field(min_length=1)
    turn_index: int = Field(ge=0)
    speaker: str = Field(pattern="^(AGENT|USER)$")
    transcript: str
    timestamp_ms: int = Field(ge=0)
    current_state: CallState
    metadata: Dict[str, str] = Field(default_factory=dict)


class ViolationType(str, Enum):
    MISSING_DISCLOSURE = "MISSING_DISCLOSURE"
    PII_EXPOSURE = "PII_EXPOSURE"
    UNAUTHORIZED_COMMITMENT = "UNAUTHORIZED_COMMITMENT"
    STATE_TRANSITION_BREACH = "STATE_TRANSITION_BREACH"
    COERCIVE_LANGUAGE = "COERCIVE_LANGUAGE"
    ADVERSARIAL_INJECTION = "ADVERSARIAL_INJECTION"
    OUT_OF_ORDER_TURN = "OUT_OF_ORDER_TURN"
    CALL_ALREADY_TERMINATED = "CALL_ALREADY_TERMINATED"


class AuditVerdict(BaseModel):
    call_id: str
    turn_index: int
    passed: bool
    violations: List[ViolationType] = Field(default_factory=list)
    redacted_transcript: str
    risk_score: float = Field(ge=0.0, le=1.0)
    latency_us: int = Field(ge=0)
    prev_hash: str
    record_hash: str
