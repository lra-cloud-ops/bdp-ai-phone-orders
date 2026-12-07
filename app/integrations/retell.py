import hashlib
import hmac
import re
import time

SIGNATURE_PATTERN = re.compile(r"v=(\d+),d=([0-9a-f]{64})")
FIVE_MINUTES_MS = 5 * 60 * 1000


def verify_retell_signature(raw_body: bytes, signature: str, api_key: str) -> bool:
    """Verify Retell's documented webhook signature and timestamp window."""
    match = SIGNATURE_PATTERN.fullmatch(signature)
    if match is None:
        return False
    timestamp, digest = match.groups()
    if len(timestamp) != 13:
        return False
    try:
        timestamp_ms = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time() * 1000) - timestamp_ms) > FIVE_MINUTES_MS:
        return False
    try:
        signed_content = raw_body.decode("utf-8") + timestamp
    except UnicodeDecodeError:
        return False
    expected = hmac.new(
        api_key.encode("utf-8"), signed_content.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, digest)
