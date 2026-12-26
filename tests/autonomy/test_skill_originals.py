from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.skill_originals import check_originals

_NOTE = (
    "# My note\n\n1. Use a 4px gap.\n- Never hide errors.\n\n`max( 0px, 4px )` works.\n"
)
_README = """# Original notes

| Original note | Current skill |
| --- | --- |
| [My note](<My note.md>) | [spacing](../../skills/spacing/SKILL.md) |
"""


class SkillOriginalsTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.folder = self.root / ".agents/library/originals"
        self.skill = self.root / ".agents/skills/spacing/references/rules.md"
        self.folder.mkdir(parents=True)
        self.skill.parent.mkdir(parents=True)
        (self.folder / "README.md").write_text(_README, encoding="utf-8")
        (self.folder / "My note.md").write_text(_NOTE, encoding="utf-8")
        self.cover({"My note": ["Spacing"]})
        self.write("# Spacing\n\n- Use a 4px gap.\n- Never hide errors.\n")

    def cover(self, entries: dict[str, list[str]]) -> None:
        path = self.folder / "coverage.json"
        path.write_text(json.dumps({"My note.md": entries}), encoding="utf-8")

    def write(self, text: str) -> None:
        text += "\n`max(0px, 4px)` works.\n"
        self.skill.write_text(text, encoding="utf-8")

    def test_repeated_and_recorded_lines_pass(self) -> None:
        self.assertEqual(check_originals(self.root), [])

    def test_lost_line_fails(self) -> None:
        self.write("# Spacing\n\n- Use a 14px gap.\n- Never hide errors.\n")
        self.assertEqual(
            check_originals(self.root),
            [".agents/library/originals/My note.md:3: lost: Use a 4px gap."],
        )

    def test_replacement_must_stay_in_the_skill(self) -> None:
        self.cover({"My note": ["Spacing"], "Never hide errors.": ["Show each error."]})
        self.write("# Spacing\n\n- Use a 4px gap.\n- Show each error.\n")
        self.assertEqual(check_originals(self.root), [])
        self.write("# Spacing\n\n- Use a 4px gap.\n")
        self.assertIn(
            "spacing no longer says: Show each error.", check_originals(self.root)[0]
        )

    def test_unmapped_note_fails(self) -> None:
        (self.folder / "Other.md").write_text("Text\n", encoding="utf-8")
        self.assertIn("Other.md: the README table", check_originals(self.root)[0])


if __name__ == "__main__":
    unittest.main()
