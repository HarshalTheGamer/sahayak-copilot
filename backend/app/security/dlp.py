import re
from typing import Any

# Aadhaar: 12 digits optionally grouped 4-4-4 (never match UTR/Ticket IDs)
_AADHAAR_RE = re.compile(r"(?<![A-Z0-9-])\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b(?![\d-])")
# Indian PAN: 5 letters + 4 digits + 1 letter
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
# Indian 10-digit mobile numbers starting 6-9, optional +91
_MOBILE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")
# Long account / card numbers (11 to 18 digits)
_ACCOUNT_RE = re.compile(r"(?<![A-Z0-9-])\b\d{11,18}\b")
# Sensitive PIN/OTP disclosures
_SECRET_RE = re.compile(r"(?i)\b(otp|m?pin|cvv)\s*(?:is|=|:)?\s*\d{3,6}\b")


def _mask_aadhaar(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return f"XXXX-XXXX-{digits[-4:]}"


def _mask_pan(match: re.Match) -> str:
    val = match.group(0)
    return f"XXXXX{val[5:]}"


def _mask_mobile(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return f"+91-XXXXXX{digits[-4:]}"


def _mask_account(match: re.Match) -> str:
    digits = match.group(0)
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def redact_pii(text: str) -> str:
    """Mask Aadhaar, PAN, mobile numbers, account numbers, and OTP/PIN before audit persistence."""
    if not text:
        return text
    cleaned = _SECRET_RE.sub(r"\1 [REDACTED]", text)
    cleaned = _PAN_RE.sub(_mask_pan, cleaned)
    cleaned = _ACCOUNT_RE.sub(_mask_account, cleaned)
    cleaned = _AADHAAR_RE.sub(_mask_aadhaar, cleaned)
    cleaned = _MOBILE_RE.sub(_mask_mobile, cleaned)
    return cleaned


def sanitize_payload(obj: Any) -> Any:
    """Recursively mask PII across dicts/lists prior to writing audit logs."""
    if isinstance(obj, str):
        return redact_pii(obj)
    if isinstance(obj, list):
        return [sanitize_payload(item) for item in obj]
    if isinstance(obj, dict):
        return {k: sanitize_payload(v) for k, v in obj.items()}
    return obj
