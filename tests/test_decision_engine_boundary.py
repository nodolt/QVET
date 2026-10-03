from __future__ import annotations

import ast
import unittest
from pathlib import Path


DECISION_ROOT = Path(__file__).resolve().parents[1] / "qvet_demo" / "decision_engine"
FORBIDDEN_PREFIXES = (
    "qvet_demo.perception.radar.hardware_driver",
    "qvet_demo.integration.ntcip",
    "qvet_demo.integration.hardware",
)
FORBIDDEN_VENDOR_MODULES = {"can", "gpiozero", "serial", "traci", "pysnmp"}


class DecisionEngineBoundaryTests(unittest.TestCase):
    def test_decision_engine_has_no_physical_driver_imports(self) -> None:
        violations: list[str] = []
        for path in sorted(DECISION_ROOT.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                modules: tuple[str, ...] = ()
                if isinstance(node, ast.Import):
                    modules = tuple(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    modules = (node.module,)
                for module in modules:
                    if module.startswith(FORBIDDEN_PREFIXES) or module.split(".")[0] in FORBIDDEN_VENDOR_MODULES:
                        violations.append(f"{path.name}:{node.lineno}:{module}")
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
