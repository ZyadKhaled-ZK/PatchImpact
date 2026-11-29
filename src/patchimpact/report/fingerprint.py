"""Issue deduplication fingerprints (FR-32).

The fingerprint must be stable across runs of the same logical failure, so it
deliberately ignores volatile details (durations, values inside assertion
messages) and keys on: test id + classification + exception type + top suspect.
"""

from __future__ import annotations

import hashlib
import re

_EXCEPTION_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*Exception)")


def failure_type(message: str) -> str:
    match = _EXCEPTION_RE.search(message or "")
    return match.group(1).split(".")[-1] if match else "Assertion"


def fingerprint(
    test_id: str,
    classification: str,
    message: str,
    suspects: list[str],
    extra: str = "",
) -> str:
    payload = "|".join([
        test_id.strip(),
        classification.strip(),
        failure_type(message),
        suspects[0] if suspects else "unknown",
        extra.strip(),
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]
