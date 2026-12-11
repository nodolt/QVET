"""Exercise the portable evidence verifier's archive boundaries."""

from __future__ import annotations

import stat
import tempfile
import unittest
import warnings
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scripts.autonomy_release import DATA_FILES, MANIFEST, MAX_UNPACKED_BYTES, verify


class EvidenceArchiveTests(unittest.TestCase):
    def test_rejects_an_allowed_member_disguised_as_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "proof.zip"
            with ZipFile(path, "w") as archive:
                for name in sorted(DATA_FILES | {MANIFEST}):
                    entry = ZipInfo(name)
                    if name == "capture.mcap":
                        entry.create_system = 3
                        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(entry, b"{}")
            with self.assertRaisesRegex(ValueError, "inventory or size"):
                verify(path)

    def test_rejects_traversal_duplicate_and_oversized_members(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "proof.zip"
            for extra, body in (
                ("../outside", b"{}"),
                (MANIFEST, b"{}"),
                ("capture.mcap", bytes(MAX_UNPACKED_BYTES)),
            ):
                with self.subTest(extra=extra, size=len(body)):
                    with (
                        warnings.catch_warnings(),
                        ZipFile(path, "w", compression=ZIP_DEFLATED) as archive,
                    ):
                        warnings.simplefilter("ignore", UserWarning)
                        for name in sorted(DATA_FILES | {MANIFEST}):
                            archive.writestr(
                                name,
                                body if name == extra and len(body) > 2 else b"{}",
                            )
                        if len(body) <= 2:
                            archive.writestr(extra, body)
                    with self.assertRaisesRegex(ValueError, "inventory or size"):
                        verify(path)
