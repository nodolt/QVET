from __future__ import annotations

import json
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from scripts.agent_skills import LIST_LIMIT, check_skills, list_size, read_skill
from scripts.autonomy_context import check_docs, find_guides


def _skill(name: str, description: str = "Do one thing.", group: str = "qa") -> str:
    return (
        f"---\nname: {name}\ndescription: {description}\n"
        f"metadata:\n  group: {group}\n---\n\n# {name}\n"
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@contextmanager
def _workspace() -> Iterator[Path]:
    """A valid tree: two QVET skills, one library skill and one active external."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ("find-skill", "one"):
            _write(root / f".agents/skills/{name}/SKILL.md", _skill(name))
        library = root / ".agents/library"
        _write(library / "upstream/LICENSE", "MIT License")
        _write(library / "upstream/extra/SKILL.md", _skill("extra"))
        active = root / ".agents/skills/borrowed"
        _write(active / "SKILL.md", _skill("borrowed"))
        _write(active / "LICENSE", "MIT License")
        _write(active / "SOURCE.md", "# Source")
        source = {
            "repo": "https://example.com/skills",
            "commit": "0" * 40,
            "licence": "MIT",
            "licence_files": ["LICENSE"],
            "copied": "2026-12-26",
            "skills": {
                "extra": {"group": "qa", "use": "Check more.", "note": "Ask first."},
                "borrowed": {"group": "debug", "use": "Fix.", "active": "borrowed"},
            },
        }
        _write(library / "sources.json", json.dumps({"upstream": source}))
        if errors := check_skills(root, write=True):
            raise AssertionError(errors)
        yield root


class AgentSkillsTests(unittest.TestCase):
    def assert_reports(self, root: Path, expected: str) -> None:
        self.assertIn(expected, "\n".join(check_skills(root)))

    def test_valid_tree_passes_and_generates_index_and_pointers(self) -> None:
        with _workspace() as root:
            self.assertEqual(check_skills(root), [])
            index = (root / ".agents/library/INDEX.md").read_text(encoding="utf-8")
            self.assertIn(
                "- [extra](upstream/extra/SKILL.md) (upstream): Check more."
                " QVET note: Ask first.",
                index,
            )
            self.assertIn(
                "- [borrowed](../skills/borrowed/SKILL.md) (upstream, active)", index
            )
            pointer = root / ".claude/skills/one/SKILL.md"
            self.assertEqual(
                (read_skill(pointer).name, read_skill(pointer).description),
                ("one", "Do one thing."),
            )
            self.assertFalse((root / ".claude/skills/extra").exists())

    def test_loose_file_fails(self) -> None:
        with _workspace() as root:
            _write(root / ".agents/skills/My notes.md", "text")
            self.assert_reports(root, "My notes.md: loose file")
        with _workspace() as root:
            _write(root / ".agents/library/upstream/unlisted/SKILL.md", _skill("x"))
            self.assert_reports(root, "upstream/unlisted: not in sources.json")

    def test_bad_frontmatter_fails(self) -> None:
        cases = {
            "# No frontmatter\n": "open and close",
            "---\nname: one\n---\n": "no description",
            "---\nname: one\ndescription:\n---\n": "empty field",
            "---\nname: one\ndescription: Use: this\n---\n": "needs quotes",
            '---\nname: one\ndescription: "Open\n---\n': "unclosed quote",
            "---\nname: one\nname: one\ndescription: A.\n---\n": "repeats name",
            _skill("One Skill"): "lowercase and hyphens",
            _skill("other"): "is not its folder",
            _skill("one", group="unknown"): "known group",
        }
        for text, expected in cases.items():
            with self.subTest(expected), _workspace() as root:
                _write(root / ".agents/skills/one/SKILL.md", text)
                self.assert_reports(root, expected)

    def test_duplicate_active_name_fails(self) -> None:
        with _workspace() as root:
            _write(root / ".agents/skills/two/SKILL.md", _skill("one"))
            self.assert_reports(root, "duplicate active name, also in one")

    def test_broken_link_fails(self) -> None:
        with _workspace() as root:
            path = root / ".agents/skills/one/SKILL.md"
            _write(path, _skill("one") + "\n[Rules](references/rules.md)\n")
            self.assert_reports(root, "one/SKILL.md: broken link references/rules.md")
            _write(path.parent / "references/rules.md", "[Gone](missing.md)\n")
            self.assertNotIn("broken link", "\n".join(check_skills(root)))
            guides = tuple(p for p in find_guides(root) if p.is_file())
            self.assertIn("missing.md", "\n".join(check_docs(root, guides)))

    def test_outdated_index_and_pointers_fail_until_regenerated(self) -> None:
        with _workspace() as root:
            path = root / ".agents/skills/one/SKILL.md"
            _write(path, _skill("one", "Do another thing."))
            self.assert_reports(root, "INDEX.md: generated file is outdated")
            self.assert_reports(root, ".claude/skills/one/SKILL.md: generated file")
            self.assertEqual(check_skills(root, write=True), [])
            self.assertEqual(check_skills(root), [])

    def test_pointer_without_a_skill_fails_and_only_generated_ones_are_removed(
        self,
    ) -> None:
        with _workspace() as root:
            _write(root / ".claude/skills/personal/SKILL.md", _skill("personal"))
            (root / ".agents/skills/one/SKILL.md").unlink()
            (root / ".agents/skills/one").rmdir()
            self.assert_reports(root, ".claude/skills/one/SKILL.md: pointer has no")
            errors = check_skills(root, write=True)
            self.assertEqual(len(errors), 1)
            self.assertIn("personal/SKILL.md", errors[0])
            self.assertFalse((root / ".claude/skills/one").exists())
            self.assertTrue((root / ".claude/skills/personal/SKILL.md").is_file())

    def test_missing_licence_fails(self) -> None:
        with _workspace() as root:
            (root / ".agents/library/upstream/LICENSE").unlink()
            self.assert_reports(root, "upstream/LICENSE: licence file is missing")
        with _workspace() as root:
            (root / ".agents/skills/borrowed/LICENSE").unlink()
            self.assert_reports(root, "borrowed: needs its licence and SOURCE.md")
        with _workspace() as root:
            path = root / ".agents/library/sources.json"
            document = json.loads(path.read_text(encoding="utf-8"))
            document["upstream"] |= {"licence": "", "licence_files": []}
            _write(path, json.dumps(document))
            self.assert_reports(root, "upstream has no valid licence")
            self.assert_reports(root, "upstream names no licence file")

    def test_listed_skill_that_is_missing_fails(self) -> None:
        with _workspace() as root:
            (root / ".agents/library/upstream/extra/SKILL.md").unlink()
            self.assert_reports(root, "extra/SKILL.md: listed skill is missing")

    def test_pack_opens_at_its_entry_file(self) -> None:
        with _workspace() as root:
            path = root / ".agents/library/sources.json"
            document = json.loads(path.read_text(encoding="utf-8"))
            row = document["upstream"]["skills"]["extra"]
            row["entry"] = "skills/start/SKILL.md"
            _write(path, json.dumps(document))
            self.assert_reports(root, "extra/skills/start/SKILL.md: listed skill is")
            extra = root / ".agents/library/upstream/extra"
            _write(extra / "skills/start/SKILL.md", _skill("start"))
            self.assertEqual(check_skills(root, write=True), [])
            index = (root / ".agents/library/INDEX.md").read_text(encoding="utf-8")
            self.assertIn("[extra](upstream/extra/skills/start/SKILL.md)", index)

    def test_owner_skills_need_a_notice_but_no_repository(self) -> None:
        with _workspace() as root:
            path = root / ".agents/library/sources.json"
            document = json.loads(path.read_text(encoding="utf-8"))
            document["mine"] = {
                "repo": "owner",
                "licence": "None stated.",
                "licence_files": ["NOTICE.md"],
                "copied": "2026-12-26",
                "skills": {"own": {"group": "qa", "use": "Check mine."}},
            }
            _write(path, json.dumps(document))
            _write(root / ".agents/library/mine/own/SKILL.md", _skill("own"))
            self.assert_reports(root, "mine/NOTICE.md: licence file is missing")
            _write(root / ".agents/library/mine/NOTICE.md", "Owner's notes.")
            self.assertEqual(check_skills(root, write=True), [])

    def test_original_notes_are_allowed_and_stay_out_of_the_index(self) -> None:
        with _workspace() as root:
            _write(root / ".agents/library/originals/My note.md", "Text")
            self.assertEqual(check_skills(root), [])

    def test_library_over_the_limit_fails(self) -> None:
        with _workspace() as root, patch("scripts.agent_skills.LIBRARY_LIMIT", 100):
            self.assert_reports(root, "bytes; the limit is 100")

    def test_active_list_over_the_limit_fails(self) -> None:
        with _workspace() as root:
            path = root / ".agents/skills/one/SKILL.md"
            _write(path, _skill("one", "x"))
            skills = {
                folder.name: read_skill(folder / "SKILL.md")
                for folder in (root / ".agents/skills").iterdir()
            }
            room = LIST_LIMIT - list_size(skills) + 1
            _write(path, _skill("one", "x" * room))
            self.assertEqual(check_skills(root, write=True), [])
            _write(path, _skill("one", "x" * (room + 1)))
            self.assert_reports(root, f"{LIST_LIMIT + 1} characters; the limit is")

    def test_third_party_text_stays_out_of_document_checks(self) -> None:
        with _workspace() as root:
            for name in ("library/upstream/extra", "skills/borrowed"):
                _write(root / f".agents/{name}/notes.md", "[Gone](missing.md)")
            guides = {
                path.relative_to(root).as_posix()
                for path in find_guides(root)
                if path.is_file()
            }
            self.assertEqual(
                guides,
                {
                    ".agents/skills/find-skill/SKILL.md",
                    ".agents/skills/one/SKILL.md",
                },
            )


if __name__ == "__main__":
    unittest.main()
