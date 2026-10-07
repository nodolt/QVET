from __future__ import annotations

import ast
import unittest
from pathlib import Path


AUTONOMY_ROOT = Path(__file__).resolve().parents[2] / "qvet_autonomy"
ALLOWED_QVET_DEMO_IMPORTS = {"qvet_demo.perception.radar.models"}
FORBIDDEN_PREFIXES = (
    "qvet_demo.integration",
    "qvet_demo.decision_engine",
    "qvet_demo.simulation",
    "qvet_demo.state",
    "qvet_demo.network",
)


class AutonomyBoundaryTests(unittest.TestCase):
    def test_autonomy_imports_only_the_narrow_radar_model_adapter(self) -> None:
        violations: list[str] = []
        python_files = sorted(AUTONOMY_ROOT.rglob("*.py"))
        self.assertTrue(python_files, "qvet_autonomy package must contain Python modules")
        for path in python_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                modules: tuple[str, ...] = ()
                if isinstance(node, ast.Import):
                    modules = tuple(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    modules = (node.module,)
                for module in modules:
                    if module.startswith("qvet_demo.") and (
                        module not in ALLOWED_QVET_DEMO_IMPORTS
                        or module.startswith(FORBIDDEN_PREFIXES)
                    ):
                        violations.append(f"{path.name}:{node.lineno}:{module}")
        self.assertEqual(violations, [])

    def test_autonomy_source_contains_no_traffic_controller_vocabulary(self) -> None:
        forbidden = ("ntcip", "ring_barrier", "cabinet_io", "signal_plan")
        violations: list[str] = []
        for path in sorted(AUTONOMY_ROOT.rglob("*.py")):
            source = path.read_text(encoding="utf-8").lower()
            for term in forbidden:
                if term in source:
                    violations.append(f"{path.name}:{term}")
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
