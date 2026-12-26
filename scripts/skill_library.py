"""Copy or update the third-party skills listed in .agents/library/sources.json."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from scripts.agent_skills import (
    LIBRARY,
    OWNER,
    External,
    SkillError,
    check_skills,
    externals,
    read_sources,
)

# Files that no skill needs in order to work, with the reason recorded for each source.
_OMIT = (
    (r"(^|/)canvas-fonts/", "bundled fonts"),
    (r"(^|/)scripts/(.*/)?tests/", "maintainer tests"),
    (r"(^|/)evals/evals\.json$", "maintainer tests"),
    (
        r"^data/(phosphor-icons-upstream|google-font-licenses)\.json$",
        "maintainer source data, read only by validate_data.py",
    ),
)
# Behaviour that needs a QVET note before anyone uses the skill.
_FLAGS = {
    "may send data": r"telemetry|posthog|sendBeacon|gh (issue|pr|gist) create"
    r"|curl[^\n]*(-d |--data|-X ?(POST|PUT))|requests\.post",
    "reads the web": r"WebFetch|curl |wget |urlopen|requests\.get",
    "mentions secrets": r"[A-Z]+_(API_KEY|TOKEN|SECRET)|\.env\b",
    "installs packages": r"\bnpx |\bnpm (i|install)\b|\bpnpm (add|dlx)"
    r"|\bpip install|\buvx |\bbrew install|\bbunx ",
    "commits or pushes": r"git (commit|push|merge|rebase|reset)|gh pr (create|merge)",
    "deploys": r"vercel (deploy|--prod)|wrangler |fly deploy|program deploy",
    "uses hooks": r"PreToolUse|PostToolUse|SessionStart|hooks\.json",
}
_TEXT = {
    "",
    ".md",
    ".py",
    ".sh",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".json",
    ".yaml",
}
_UNSAFE = re.compile(r'(^|/)(\.\.?|\.git)(/|$)|^/|[\\:*?"<>|\x00-\x1f]')

Files = dict[str, bytes]
# Loads one commit into an empty bare repository and returns its hash. No commit means
# the newest one.
Fetch = Callable[[str, str, Path], str]


@dataclass(slots=True)
class Copy:
    """One source, read completely before anything on disk changes."""

    commit: str
    skills: dict[str, Files] = field(default_factory=dict)
    licences: Files = field(default_factory=dict)
    omitted: list[str] = field(default_factory=list)
    not_copied: list[str] = field(default_factory=list)


def _git(repository: Path, *args: str, data: bytes | None = None) -> bytes:
    """Run Git without user settings, stored credentials, prompts or hooks."""
    environment = os.environ | {
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }
    result = subprocess.run(
        ["git", "-C", str(repository), "-c", f"core.hooksPath={os.devnull}", *args],
        input=data,
        capture_output=True,
        env=environment,
        check=False,
    )
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip()
        raise SkillError(f"git {args[0]} failed: {message}")
    return result.stdout


def fetch_commit(repo: str, commit: str, target: Path) -> str:
    """Download one commit as Git objects. Nothing is checked out or run."""
    _git(target, "init", "--quiet", "--bare")
    _git(target, "fetch", "--quiet", "--depth=1", repo, commit or "HEAD")
    return _git(target, "rev-parse", "FETCH_HEAD").decode().strip()


def _read(repository: Path, commit: str, path: str) -> Files:
    """Read a file or folder at a commit as unchanged bytes, keyed by relative path."""
    listing = _git(repository, "ls-tree", "-r", "-z", commit, "--", path).decode()
    objects: dict[str, str] = {}
    for line in filter(None, listing.split("\0")):
        details, name = line.split("\t", 1)
        mode, _, identity = details.split()
        if mode not in ("100644", "100755"):
            raise SkillError(f"{name}: links and submodules are not copied")
        if _UNSAFE.search(name):
            raise SkillError(f"{name}: unsafe file name")
        relative = Path(name).name if name == path else name[len(path) + 1 :]
        objects[relative] = identity
    if not objects:
        return {}
    request = "\n".join(objects.values()).encode() + b"\n"
    output = _git(repository, "cat-file", "--batch", data=request)
    files: Files = {}
    position = 0
    for name in objects:
        end = output.index(b"\n", position)
        size = int(output[position:end].split()[2])
        content = output[end + 1 : end + 1 + size]
        # Git stores LF, but cmd.exe misreads a batch file without CRLF.
        if name.endswith((".cmd", ".bat")):
            content = content.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        files[name] = content
        position = end + size + 2
    return files


def _convert(text: str) -> tuple[bytes, str]:
    """Turn an agent file into a skill by dropping its model and tool settings."""
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
    if match is None:
        raise SkillError("agent file has no frontmatter")
    lines = match[1].split("\n")
    kept = [line for line in lines if line.startswith(("name:", "description:"))]
    dropped = ", ".join(f'"{line}"' for line in lines if line not in kept)
    note = (
        f"The agent settings {dropped} were removed."
        " The name, description and text are unchanged."
    )
    body = "---\n" + "\n".join(kept) + "\n---\n" + match[2]
    return body.encode(), note


def _leave_out(name: str, files: Files) -> tuple[Files, list[str]]:
    kept: Files = {}
    left: dict[str, list[int]] = {}
    for path, content in files.items():
        reason = next((why for rule, why in _OMIT if re.search(rule, path)), None)
        if reason is None:
            kept[path] = content
        else:
            left.setdefault(reason, []).append(len(content))
    return kept, [
        f"{name}: {len(sizes)} files, {sum(sizes) // 1024} KB, {reason}"
        for reason, sizes in left.items()
    ]


def _load(entry: dict[str, Any], recorded: bool, fetch: Fetch, work: Path) -> Copy:
    """Read every listed skill of one source from Git objects."""
    repositories: dict[str, tuple[Path, str]] = {}

    def repository(commit: str) -> tuple[Path, str]:
        if commit not in repositories:
            target = work / str(len(repositories))
            target.mkdir(parents=True)
            repositories[commit] = (target, fetch(entry["repo"], commit, target))
        return repositories[commit]

    wanted = entry["commit"] if recorded else ""
    main, commit = repository(wanted)
    copy = Copy(commit)
    rows: dict[str, dict[str, str]] = entry["skills"]
    for name, row in sorted(rows.items()):
        source, at = repository(row.get("commit", wanted))
        files = _read(source, at, row["upstream"])
        if row["upstream"].endswith(".md") and files:
            [content] = files.values()
            body, row["converted"] = _convert(content.decode("utf-8"))
            files = {"SKILL.md": body}
        if row.get("entry", "SKILL.md") not in files:
            raise SkillError(f"{name}: {row['upstream']} has no skill at {at}")
        copy.skills[name], omitted = _leave_out(name, files)
        copy.omitted += omitted
    for name in entry["licence_files"]:
        copy.licences |= _read(main, commit, name) if "/" not in name else {}
    tree = _git(main, "ls-tree", "-r", "-z", "--name-only", commit).decode()
    listed = {row["upstream"] for row in rows.values()}
    parents = {path.rpartition("/")[0] for path in listed}
    for path in tree.split("\0"):
        folder = path.removesuffix("/SKILL.md")
        inside = any(folder == item or folder.startswith(f"{item}/") for item in listed)
        if folder != path and not inside and folder.rpartition("/")[0] in parents:
            copy.not_copied.append(folder.rpartition("/")[2])
    return copy


def _origin_note(entry: dict[str, Any], row: dict[str, str]) -> bytes:
    commit = row.get("commit", entry["commit"])
    lines = [
        f"- Origin: {entry['repo']}/tree/{commit}/{row['upstream']}",
        f"- Licence: {entry['licence']}, see the licence file in this folder.",
        f"- Copied: {entry['copied']}.",
        f"- {row.get('converted', 'The files are unchanged.')}",
    ]
    if "credit" in row:
        lines.append(f"- Credit: {row['credit']}")
    return ("# Source\n\n" + "\n".join(lines) + "\n").encode()


def _files(folder: Path) -> Files:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def _flags(files: Files) -> set[str]:
    text = "\n".join(
        content.decode("utf-8", "replace")
        for name, content in files.items()
        if Path(name).suffix in _TEXT
    )
    return {flag for flag, pattern in _FLAGS.items() if re.search(pattern, text)}


def _replace(folder: Path, files: Files) -> None:
    if folder.exists():
        shutil.rmtree(folder)
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def update_library(
    root: Path,
    names: Sequence[str] = (),
    *,
    recorded: bool = False,
    dry_run: bool = False,
    today: date | None = None,
    fetch: Fetch = fetch_commit,
) -> list[str]:
    """Copy the listed skills, then return one line for each change worth reading."""
    document: dict[str, dict[str, Any]] = read_sources(root)
    known = [name for name, entry in document.items() if entry.get("repo") != OWNER]
    if unknown := sorted(set(names) - set(known)):
        raise SkillError(f"not a source that can be updated: {', '.join(unknown)}")
    chosen = list(names) or known
    day = (today or datetime.now(UTC).date()).isoformat()
    report: list[str] = []
    pending: list[tuple[Path, Files]] = []
    licences: list[tuple[Path, bytes]] = []
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory,
        ThreadPoolExecutor(max_workers=4) as pool,
    ):
        copies = {
            source: pool.submit(
                _load, document[source], recorded, fetch, Path(directory) / source
            )
            for source in chosen
        }
        for source in chosen:
            entry = document[source]
            copy = copies[source].result()
            if copy.commit != entry["commit"]:
                report.append(f"{source}: {entry['commit'][:7]} -> {copy.commit[:7]}")
                entry |= {"commit": copy.commit, "copied": day}
            entry["omitted"] = copy.omitted
            library = root / LIBRARY / source
            for name, content in copy.licences.items():
                licences.append((library / name, content))
            for item in externals({source: entry}):
                files = copy.skills[item.name]
                if item.active:
                    files = _active_files(library, entry, item, copy, files)
                folder = root / item.folder()
                before = _files(folder) if folder.is_dir() else {}
                if files == before:
                    continue
                pending.append((folder, files))
                # The commit in SOURCE.md moves with every update of its source.
                if files | {"SOURCE.md": b""} == before | {"SOURCE.md": b""}:
                    continue
                report.append(
                    f"{source}/{item.name}: {'changed' if before else 'added'}"
                )
                if new := sorted(_flags(files) - _flags(before)):
                    report.append(f"  review and add a note: {', '.join(new)}")
            if copy.not_copied:
                report.append(f"{source}: not copied: {', '.join(copy.not_copied)}")
    # Every source was read and checked, so a failed download leaves the files alone.
    if not dry_run:
        for folder, files in pending:
            _replace(folder, files)
        for path, content in licences:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        path = root / LIBRARY / "sources.json"
        path.write_text(text, encoding="utf-8", newline="\n")
        if errors := check_skills(root, write=True):
            raise SkillError("\n".join(errors))
    return report


def _active_files(
    library: Path, entry: dict[str, Any], item: External, copy: Copy, files: Files
) -> Files:
    """Give an active skill its licence and origin, because it leaves the library."""
    result = dict(files)
    for name in entry["licence_files"]:
        if "/" not in name and name not in result:
            result[name] = copy.licences.get(name) or (library / name).read_bytes()
    result["SOURCE.md"] = _origin_note(entry, entry["skills"][item.name])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="*", help="Source names; all when omitted")
    parser.add_argument(
        "--recorded",
        action="store_true",
        help="Copy the commits already in sources.json instead of the newest ones",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Report changes without writing"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    try:
        report = update_library(
            root, args.source, recorded=args.recorded, dry_run=args.dry_run
        )
    except SkillError as error:
        parser.exit(1, f"{error}\n")
    print("\n".join(report) or "No changes.")


if __name__ == "__main__":
    main()
