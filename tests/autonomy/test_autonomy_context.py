from __future__ import annotations

import importlib
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


class AutonomyContextTests(unittest.TestCase):
    def test_skill_and_package_references_are_checked_without_execution(self) -> None:
        from scripts.autonomy_context import check_docs

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            guide = root / "guide.md"
            guide.write_text("`.agents/skills/example/SKILL.md`\n`pnpm test:demo`")
            self.assertEqual(len(check_docs(root, (guide,))), 2)
            entry = root / ".agents/skills/example/SKILL.md"
            entry.parent.mkdir(parents=True)
            entry.touch()
            (root / "package.json").write_text('{"scripts":{"test:demo":"exit 1"}}')
            self.assertEqual(check_docs(root, (guide,)), [])

    def test_solana_defaults_and_protected_verification_detect_material_drift(
        self,
    ) -> None:
        from scripts.autonomy_context import check_solana

        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                "solana/idl",
                "solana/programs",
                "lib/solana/marketplace",
            ):
                shutil.copytree(source / name, root / name)
            for name in (
                "solana/Anchor.toml",
                "solana/Cargo.toml",
                "solana/Cargo.lock",
                "package.json",
                "pnpm-lock.yaml",
                "AGENTS.md",
                ".github/workflows/autonomy.yml",
            ):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, root / name)
            self.assertEqual(check_solana(root), [])
            anchor = root / "solana/Anchor.toml"
            raw = anchor.read_text(encoding="utf-8")
            anchor.write_text(
                raw.replace('cluster = "localnet"', 'cluster = "devnet"').replace(
                    "Feiwg3cZwtX7kWznaonNdSwqYokuze3cnN6ZotEb957N",
                    "11111111111111111111111111111111",
                ),
                encoding="utf-8",
            )
            ci = root / ".github/workflows/autonomy.yml"
            ci.write_text(
                ci.read_text(encoding="utf-8")
                .replace("--device-proof", "--skipped")
                .replace("22.23.3", "24.0.0"),
                encoding="utf-8",
            )
            errors = "\n".join(check_solana(root))
            self.assertIn("localnet", errors)
            self.assertIn("qvet_device_registry", errors)
            self.assertIn("protected", errors)
            self.assertIn("CI Node version", errors)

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
