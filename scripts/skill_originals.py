"""Check that no rule from the owner's original notes is missing from its skill."""

from __future__ import annotations

import argparse
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import cast

from scripts.agent_skills import ACTIVE, ORIGINALS

_ROW = re.compile(r"^\| \[[^\]]+\]\(<([^>]+)>\) +\| \[([a-z0-9-]+)\]\(", re.MULTILINE)
_MARKER = re.compile(r"^\s*(?:#{1,6}|[-*]|\d+\.)\s+", re.MULTILINE)


def plain(text: str) -> str:
    """Drop list and heading marks and join lines, so only the words are compared."""
    return " ".join(_MARKER.sub("", text).split())


def check_originals(root: Path) -> list[str]:
    """Report each original line that its skill neither repeats nor replaces."""
    folder = root / ORIGINALS
    if not folder.is_dir():
        return []
    readme = (folder / "README.md").read_text(encoding="utf-8")
    skills = dict(_ROW.findall(readme))
    replaced = cast(
        dict[str, dict[str, list[str]]],
        json.loads((folder / "coverage.json").read_text(encoding="utf-8")),
    )
    notes = {path.name for path in folder.glob("*.md")} - {"README.md"}
    errors = [
        f"{ORIGINALS}/{name}: the README table and the notes do not match"
        for name in sorted(notes ^ skills.keys())
    ]
    for name in sorted(notes & skills.keys()):
        paths = sorted((root / ACTIVE / skills[name]).rglob("*.md"))
        current = "\n".join(plain(path.read_text(encoding="utf-8")) for path in paths)
        entries = replaced.get(name, {})
        note = (folder / name).read_text(encoding="utf-8")
        for number, line in enumerate(note.splitlines(), start=1):
            words = plain(line)
            if not words or _contains(current, words):
                continue
            now = entries.get(words)
            if not now:
                errors.append(f"{ORIGINALS}/{name}:{number}: lost: {words}")
            errors += [
                f"{ORIGINALS}/{name}:{number}: {skills[name]} no longer says: {text}"
                for text in now or []
                if not _contains(current, plain(text))
            ]
    return errors


@lru_cache(maxsize=64)
def _packed(text: str) -> str:
    return "".join(text.split())


def _contains(text: str, words: str) -> bool:
    """Match whole words. A long line may also differ in spacing, as reflowed code does."""
    if words in text and re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text):
        return True
    packed = "".join(words.split())
    return len(packed) > 12 and packed in _packed(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if errors := check_originals(root):
        parser.exit(1, "\n".join(errors) + "\n")
    count = len(list((root / ORIGINALS).glob("*.md"))) - 1
    print(f"{count} of {count} original notes are fully covered.")


if __name__ == "__main__":
    main()
