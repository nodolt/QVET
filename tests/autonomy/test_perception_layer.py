from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from qvet_autonomy.world.research_layer import read_layer, write_layer


class PerceptionLayerTests(unittest.TestCase):
    def test_reload_exact_pinned_bytes_and_reject_substitution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report: dict[str, object] = {"tracks": [], "registration": []}
            digest = write_layer(root, report, source_sha256="a" * 64)
            self.assertEqual(
                read_layer(root, expected_sha256=digest)["status"], "shadow"
            )
            with self.assertRaisesRegex(ValueError, "digest"):
                read_layer(root, expected_sha256="b" * 64)
            with (root / "perception-layer.json").open("ab") as stream:
                stream.write(b" ")
            with self.assertRaisesRegex(ValueError, "digest"):
                read_layer(root, expected_sha256=digest)

    def test_never_overwrites_a_pinned_layer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_layer(
                root, {"tracks": [], "registration": []}, source_sha256="a" * 64
            )
            with self.assertRaises(FileExistsError):
                write_layer(
                    root, {"tracks": [], "registration": []}, source_sha256="b" * 64
                )
