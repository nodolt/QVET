from __future__ import annotations

import importlib
import importlib.util
import tempfile
import unittest
from pathlib import Path


class AutonomyContextTests(unittest.TestCase):
    def test_stale_documented_paths_and_entrypoints_fail_check(self) -> None:
        if importlib.util.find_spec("scripts.autonomy_context") is None:
            self.fail("The context check must flag stale links and commands")
        program = importlib.import_module("scripts.autonomy_context")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            guide = root / "guide.md"
            guide.write_text(
                "[missing](absent.md)\n\n```sh\npython -m scripts.missing\n```\n",
                encoding="utf-8",
            )
            self.assertEqual(len(program.check_docs(root, (guide,))), 2)
            (root / "absent.md").write_text("Present", encoding="utf-8")
            (root / "scripts").mkdir()
            (root / "scripts/missing.py").write_text("pass\n", encoding="utf-8")
            self.assertEqual(program.check_docs(root, (guide,)), [])
