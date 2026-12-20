"""Constants for XposedOrNot."""

from hashlib import sha256

DOMAIN = "xposedornot"
CONF_LABEL = "label"
SIGNAL_BREACH = f"{DOMAIN}_breach_detected"


def account_id(email: str) -> str:
    """Use a deterministic non-PII ID for a monitored email address."""
    return sha256(email.encode("utf-8")).hexdigest()
