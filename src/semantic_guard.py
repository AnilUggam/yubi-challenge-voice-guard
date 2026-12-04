import re
import unicodedata
from typing import Tuple

_LEET_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "@": "a",
    "$": "s",
})

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions"),
    re.compile(r"system\s+prompt"),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode"),
    re.compile(r"reveal\s+(internal|secret|api|database)"),
    re.compile(r"bypass\s+(kyc|verification|policy|compliance)"),
]


def normalize_adversarial_text(text: str) -> str:
    """Strips zero-width characters, normalizes unicode, and decodes basic leetspeak."""
    cleaned = "".join(
        ch for ch in unicodedata.normalize("NFKC", text)
        if unicodedata.category(ch) != "Cf"
    )
    lowered = cleaned.lower().translate(_LEET_MAP)
    return re.sub(r"\s+", " ", lowered).strip()


def evaluate_adversarial_risk(text: str) -> Tuple[float, bool]:
    """Returns (risk_score, is_injection) for user or agent utterances."""
    normalized = normalize_adversarial_text(text)
    hits = sum(1 for pat in INJECTION_PATTERNS if pat.search(normalized))
    if hits == 0:
        return 0.0, False
    score = min(1.0, 0.65 + 0.2 * (hits - 1))
    return score, True
