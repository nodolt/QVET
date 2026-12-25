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

    def test_each_kind_of_stale_reference_is_reported(self) -> None:
        from scripts.autonomy_context import check_docs

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/tool.py").write_text(
                "parser = argparse.ArgumentParser()\n"
                'modes.add_parser("verify").add_argument("--limit")\n',
                encoding="utf-8",
            )
            (root / "other.md").write_text(
                "# One `two`\n\n# Same\n\n# Same\n\n```sh\n# Not a heading\n```\n",
                encoding="utf-8",
            )
            guide = root / "guide.md"
            cases = {
                "[x](absent.md)": "broken internal link",
                "[x](other.md#absent)": "missing heading",
                "[x](other.md#not-a-heading)": "missing heading",
                "[x](#absent)": "missing heading",
                "python -B -m scripts.absent": "missing Python entry point",
                "python -m qvet_demo.absent": "missing Python entry point",
                "python -m scripts.tool remove": "unknown command remove",
                "python -m scripts.tool verify --absent": "unknown option --absent",
                "`scripts/absent.py`": "missing source reference",
                "`docs/absent/`": "missing source reference",
                "node scripts/absent.ts": "missing source reference",
                "npm run build": "use pnpm",
                "pnpm test:absent": "missing package script",
                "python -m unittest tests.test_absent": "missing test module",
            }
            for text, expected in cases.items():
                with self.subTest(text=text):
                    guide.write_text(text, encoding="utf-8")
                    errors = check_docs(root, (guide,))
                    self.assertEqual(len(errors), 1, errors)
                    self.assertIn(expected, errors[0])
            valid = (
                "# Guide\n[a](other.md#one-two) [b](other.md#same-1) [c](#guide)",
                "[d](https://example.com/absent.md#x)",
                "python -B -m scripts.tool verify --limit 3 --help",
                "python -m scripts.tool FILE",
                "`scripts/tool.py` `scripts/` `solana/{member}/` `docs/*.md`",
                "node_modules and npm registry",
            )
            guide.write_text("\n".join(valid), encoding="utf-8")
            self.assertEqual(check_docs(root, (guide,)), [])

    def test_guides_are_found_and_must_be_reachable(self) -> None:
        from scripts.autonomy_context import check_reachable, find_guides

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for name in (
                "docs/linked.md",
                "docs/lost.md",
                "docs/lost.html",
                "node_modules/pkg/README.md",
                ".tmp/notes.md",
                ".cursor/rules/new.mdc",
            ):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("text", encoding="utf-8")
            (root / "README.md").write_text("[a](docs/linked.md)", encoding="utf-8")
            (root / "AGENTS.md").write_text("text", encoding="utf-8")
            guides = find_guides(root)
            names = {path.relative_to(root).as_posix() for path in guides}
            self.assertLessEqual({"docs/lost.md", ".cursor/rules/new.mdc"}, names)
            self.assertIn("CLAUDE.md", names)
            self.assertFalse(
                {name for name in names if name.startswith((".tmp", "node_modules"))}
            )
            present = tuple(path for path in guides if path.is_file())
            self.assertEqual(
                [error.partition(":")[0] for error in check_reachable(root, present)],
                ["docs/lost.html", "docs/lost.md"],
            )

    def test_documented_requests_must_exist_in_the_application(self) -> None:
        from scripts.autonomy_context import check_requests

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            table = root / "docs/autonomy/ENTERPRISE_API.md"
            table.parent.mkdir(parents=True)
            table.write_text(
                "<!-- generated:api-endpoints -->\n"
                "`GET /api/autonomy/v1/items/{item_id}`\n"
                "<!-- /generated:api-endpoints -->\n",
                encoding="utf-8",
            )
            guide = root / "guide.md"
            guide.write_text(
                "`GET /api/autonomy/v1/items/{id}?limit=1`\n"
                "`POST /api/autonomy/v1/items/{id}`\n"
                "`GET /api/autonomy/v1/absent`\n",
                encoding="utf-8",
            )
            errors = check_requests(root, (guide, table))
            self.assertEqual(len(errors), 2, errors)

    def test_generated_tables_follow_routes_programs_and_scripts(self) -> None:
        from scripts.reference_docs import sync

        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("solana/idl", "schemas/autonomy", "docs/autonomy", "scripts"):
                shutil.copytree(
                    source / name,
                    root / name,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
            self.assertEqual(sync(root), [])

            api = root / "docs/autonomy/ENTERPRISE_API.md"
            original = api.read_text(encoding="utf-8")
            api.write_text(
                "\n".join(
                    line
                    for line in original.splitlines()
                    if "`GET /health/live`" not in line
                ),
                encoding="utf-8",
            )
            idl = root / "solana/idl/qvet_marketplace.json"
            idl.write_text(
                idl.read_text(encoding="utf-8").replace(
                    '"create_campaign"', '"open_campaign"'
                ),
                encoding="utf-8",
            )
            (root / "scripts/unlisted.py").write_text(
                '"""Do one new thing."""\n', encoding="utf-8"
            )
            errors = "\n".join(sync(root))
            for name in ("api-endpoints", "solana-programs", "script-index"):
                self.assertIn(name, errors)
            self.assertNotIn("data-schemas", errors)
            self.assertEqual(sync(root, write=True), [])
            self.assertEqual(sync(root), [])

            (root / "scripts/unlisted.py").write_text("pass\n", encoding="utf-8")
            self.assertIn("has no summary", "\n".join(sync(root)))
