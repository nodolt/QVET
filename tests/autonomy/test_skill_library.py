from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any

from scripts.agent_skills import SkillError, check_skills
from scripts.skill_library import fetch_commit, update_library

_SKILL = "---\nname: {name}\ndescription: Do one thing.\n---\n\n{body}\n"


def _git(folder: Path, *args: str) -> str:
    environment = os.environ | {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    result = subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=folder,
        env=environment,
        check=True,
        capture_output=True,
    )
    return result.stdout.decode().strip()


class SkillLibraryTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "qvet"
        self.upstream = Path(directory.name) / "upstream"
        self.upstream.mkdir()
        _git(self.upstream, "init", "--quiet")
        self.put("LICENSE", "MIT License\n")
        self.put("skills/plain/SKILL.md", _SKILL.format(name="plain", body="One."))
        self.put("skills/plain/scripts/run.cmd", "echo one\n")
        self.put("skills/plain/scripts/tests/test_run.py", "assert True\n")
        self.put("skills/borrowed/SKILL.md", _SKILL.format(name="borrowed", body="A."))
        self.put("skills/extra/SKILL.md", _SKILL.format(name="extra", body="B."))
        self.put(
            "agents/helper.md",
            "---\nname: helper\ndescription: Help.\nmodel: large\n---\n\nHelp.\n",
        )
        self.first = self.commit()
        own = _SKILL.format(name="find-skill", body="Find.")
        path = self.root / ".agents/skills/find-skill/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(
            own.replace("one thing.\n", "one thing.\nmetadata:\n  group: qa\n"),
            encoding="utf-8",
        )
        self.save(
            {
                "repo": "https://example.com/skills",
                "commit": self.first,
                "licence": "MIT",
                "licence_files": ["LICENSE"],
                "copied": "2026-01-01",
                "skills": {
                    "plain": self.row("skills/plain"),
                    "borrowed": self.row("skills/borrowed", active="borrowed"),
                    "helper": self.row("agents/helper.md", active="helper"),
                },
            }
        )

    @staticmethod
    def row(upstream: str, **fields: str) -> dict[str, str]:
        return {"upstream": upstream, "group": "qa", "use": "Check."} | fields

    def put(self, name: str, text: str) -> None:
        path = self.upstream / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def commit(self) -> str:
        _git(self.upstream, "add", "--all")
        _git(self.upstream, "commit", "--quiet", "--message", "Change")
        return _git(self.upstream, "rev-parse", "HEAD")

    def save(self, source: dict[str, Any]) -> None:
        path = self.root / ".agents/library/sources.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"example": source}), encoding="utf-8")

    def source(self) -> dict[str, Any]:
        path = self.root / ".agents/library/sources.json"
        document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        source: dict[str, Any] = document["example"]
        return source

    def update(self, *, recorded: bool = False, dry_run: bool = False) -> list[str]:
        def fetch(repo: str, commit: str, target: Path) -> str:
            self.assertEqual(repo, "https://example.com/skills")
            return fetch_commit(str(self.upstream), commit, target)

        return update_library(
            self.root,
            recorded=recorded,
            dry_run=dry_run,
            today=date(2026, 2, 3),
            fetch=fetch,
        )

    def test_recorded_commits_are_copied_with_licence_and_origin(self) -> None:
        report = self.update(recorded=True)
        library = self.root / ".agents/library/example"
        self.assertEqual(
            (library / "plain/SKILL.md").read_bytes(),
            (self.upstream / "skills/plain/SKILL.md").read_bytes(),
        )
        self.assertEqual(
            (library / "plain/scripts/run.cmd").read_bytes(), b"echo one\r\n"
        )
        self.assertFalse((library / "plain/scripts/tests").exists())
        self.assertTrue((library / "LICENSE").is_file())
        active = self.root / ".agents/skills"
        self.assertTrue((active / "borrowed/LICENSE").is_file())
        self.assertIn(self.first, (active / "borrowed/SOURCE.md").read_text("utf-8"))
        helper = (active / "helper/SKILL.md").read_text("utf-8")
        self.assertEqual(
            helper, "---\nname: helper\ndescription: Help.\n---\n\nHelp.\n"
        )
        self.assertIn(
            '"model: large"', (active / "helper/SOURCE.md").read_text("utf-8")
        )
        source = self.source()
        self.assertEqual(
            (source["commit"], source["copied"]), (self.first, "2026-01-01")
        )
        self.assertEqual(source["omitted"], ["plain: 1 files, 0 KB, maintainer tests"])
        self.assertIn("example: not copied: extra", report)
        self.assertEqual(check_skills(self.root), [])
        self.assertEqual(self.update(recorded=True), ["example: not copied: extra"])

    def test_update_reports_changes_and_new_risks(self) -> None:
        self.update(recorded=True)
        self.put(
            "skills/plain/SKILL.md",
            _SKILL.format(name="plain", body="Run npx thing, then git push."),
        )
        second = self.commit()
        plain = self.root / ".agents/library/example/plain/SKILL.md"
        before = plain.read_bytes()
        report = self.update(dry_run=True)
        self.assertEqual(
            (plain.read_bytes(), self.source()["commit"]), (before, self.first)
        )
        self.assertEqual(
            report,
            [
                f"example: {self.first[:7]} -> {second[:7]}",
                "example/plain: changed",
                "  review and add a note: commits or pushes, installs packages",
                "example: not copied: extra",
            ],
        )
        self.assertEqual(self.update(), report)
        self.assertIn(b"git push", plain.read_bytes())
        origin = self.root / ".agents/skills/borrowed/SOURCE.md"
        self.assertIn(second, origin.read_text("utf-8"))
        source = self.source()
        self.assertEqual((source["commit"], source["copied"]), (second, "2026-02-03"))

    def test_pinned_skill_stays_at_its_commit(self) -> None:
        source = self.source()
        source["skills"]["plain"]["commit"] = self.first
        self.save(source)
        self.put("skills/plain/SKILL.md", _SKILL.format(name="plain", body="Two."))
        self.commit()
        # A local repository only serves an older commit when it is told to.
        _git(self.upstream, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.update()
        plain = self.root / ".agents/library/example/plain/SKILL.md"
        self.assertIn(b"One.", plain.read_bytes())

    def test_missing_upstream_skill_changes_nothing(self) -> None:
        self.update(recorded=True)
        _git(self.upstream, "rm", "--quiet", "-r", "skills/plain")
        self.commit()
        with self.assertRaisesRegex(SkillError, "plain: skills/plain has no skill"):
            self.update()
        self.assertTrue(
            (self.root / ".agents/library/example/plain/SKILL.md").is_file()
        )
        self.assertEqual(self.source()["commit"], self.first)

    def test_links_are_refused(self) -> None:
        target = self.upstream / "target"
        target.write_bytes(b"../../outside")
        identity = _git(self.upstream, "hash-object", "-w", "target")
        target.unlink()
        _git(
            self.upstream,
            "update-index",
            "--add",
            "--cacheinfo",
            f"120000,{identity},skills/plain/link",
        )
        _git(self.upstream, "commit", "--quiet", "--message", "Link")
        with self.assertRaisesRegex(SkillError, "links and submodules"):
            self.update()

    def test_owner_skills_and_unknown_names_are_refused(self) -> None:
        with self.assertRaisesRegex(SkillError, "not a source"):
            update_library(self.root, ["missing"])
        source = self.source() | {"repo": "owner"}
        self.save(source)
        with self.assertRaisesRegex(SkillError, "not a source"):
            update_library(self.root, ["example"])


if __name__ == "__main__":
    unittest.main()
