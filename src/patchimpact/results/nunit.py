"""NUnit3 XML parsing — the same code path for Unity and the dotnet shim (FR-26)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from ..models import TestOutcome

_RESULT_MAP = {
    "passed": "passed",
    "failed": "failed",
    "skipped": "skipped",
    "inconclusive": "skipped",
    "warning": "skipped",
}


def _local(tag: str) -> str:
    return tag.split("}")[-1]


def _first_text(element: ET.Element, name: str) -> str:
    for child in element.iter():
        if _local(child.tag) == name:
            return (child.text or "").strip()
    return ""


def parse_nunit(path: str | Path) -> dict[str, TestOutcome]:
    """Parse an NUnit3 `test-results.xml` into `{test_id: TestOutcome}`."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return {}

    outcomes: dict[str, TestOutcome] = {}
    for element in root.iter():
        if _local(element.tag) != "test-case":
            continue
        fullname = element.get("fullname") or element.get("name") or ""
        if not fullname:
            continue
        classname = element.get("classname") or ""
        name = element.get("name") or ""
        test_id = fullname
        if "." not in test_id and classname:
            test_id = f"{classname}.{name}"
        raw_result = (element.get("result") or "Inconclusive").lower()
        status = _RESULT_MAP.get(raw_result, "skipped")
        try:
            duration = float(element.get("duration") or 0.0)
        except ValueError:
            duration = 0.0
        message = _first_text(element, "message") if status == "failed" else ""
        stack = _first_text(element, "stack-trace") if status == "failed" else ""
        if not message and status == "failed":
            message = _first_text(element, "reason") or "test failed"
        outcomes[test_id] = TestOutcome(
            test_id=test_id, status=status, duration=duration,
            message=message, stack_trace=stack,
        )
    return outcomes
