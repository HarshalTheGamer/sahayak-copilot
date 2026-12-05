from app.security.dlp import redact_pii, sanitize_payload


def test_redacts_aadhaar_pan_mobile_account_and_otp():
    raw = (
        "Customer Aadhaar 4321 8765 9012, PAN ABCDE1234F, "
        "mobile +91 9876543210, account 30910023456789, OTP is 491823."
    )
    redacted = redact_pii(raw)

    assert "4321 8765 9012" not in redacted
    assert "XXXX-XXXX-9012" in redacted
    assert "ABCDE1234F" not in redacted
    assert "XXXXX1234F" in redacted
    assert "9876543210" not in redacted
    assert "XXXXXX3210" in redacted
    assert "30910023456789" not in redacted
    assert "491823" not in redacted
    assert "[REDACTED]" in redacted


def test_preserves_utr_and_ticket_identifiers():
    raw = "Transaction UTR-433591 failed; ticket #UPI-88412 created for Rs. 18500."
    redacted = redact_pii(raw)
    assert "UTR-433591" in redacted
    assert "#UPI-88412" in redacted
    assert "18500" in redacted


def test_sanitize_payload_nested():
    payload = {"notes": ["PAN ABCDE1234F"], "meta": {"phone": "9876543210"}}
    cleaned = sanitize_payload(payload)
    assert cleaned["notes"][0] == "PAN XXXXX1234F"
    assert cleaned["meta"]["phone"] == "+91-XXXXXX3210"
