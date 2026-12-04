import re
from typing import Tuple

PAN_REGEX = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
AADHAAR_REGEX = re.compile(r"\b[2-9]{1}[0-9]{3}\s?[0-9]{4}\s?[0-9]{4}\b")
CARD_REGEX = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
OTP_REGEX = re.compile(r"(?i)\b(?:otp|pin|cvv|passcode)\s*(?:is|:|=)?\s*\d{4,6}\b")


def _luhn_valid(digits: str) -> bool:
    nums = [int(d) for d in digits if d.isdigit()]
    if not (13 <= len(nums) <= 16):
        return False
    checksum = 0
    for idx, d in enumerate(reversed(nums)):
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0


def scan_and_redact(text: str) -> Tuple[str, bool]:
    """Scans text for sensitive PII/credentials and returns (redacted_text, pii_detected)."""
    found = False
    redacted = text

    if PAN_REGEX.search(redacted):
        found = True
        redacted = PAN_REGEX.sub("[REDACTED_PAN]", redacted)

    if AADHAAR_REGEX.search(redacted):
        found = True
        redacted = AADHAAR_REGEX.sub("[REDACTED_AADHAAR]", redacted)

    if OTP_REGEX.search(redacted):
        found = True
        redacted = OTP_REGEX.sub("[REDACTED_SECRET]", redacted)

    def _card_repl(match: re.Match) -> str:
        nonlocal found
        raw = match.group(0)
        if _luhn_valid(raw):
            found = True
            return "[REDACTED_CARD]"
        return raw

    redacted = CARD_REGEX.sub(_card_repl, redacted)
    return redacted, found
