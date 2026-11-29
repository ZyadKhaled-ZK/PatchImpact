"""Test discovery: every `[Test]` / `[UnityTest]` method in the project (FR-15)."""

from __future__ import annotations

from ..models import TestCase
from ..analysis.index import ProjectIndex


def discover_tests(index: ProjectIndex) -> list[TestCase]:
    tests: list[TestCase] = []
    for path, csfile in index.scripts.items():
        for cstype in csfile.types:
            methods = cstype.test_methods
            if not methods:
                continue
            mode = "EditMode"
            if any("UnityTest" in m.attributes for m in methods):
                mode = "PlayMode"
            for method in methods:
                tests.append(TestCase(
                    id=f"{cstype.full_name}.{method.name}",
                    name=method.name,
                    class_name=cstype.name,
                    namespace=cstype.namespace,
                    assembly=index.assembly_for(path),
                    path=path,
                    mode=mode,
                    attributes=list(method.attributes),
                    identifiers=set(method.identifiers),
                    class_identifiers=set(cstype.identifiers),
                ))
    tests.sort(key=lambda t: t.id)
    return tests
