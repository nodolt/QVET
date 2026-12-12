from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

try:
    from scripts.worldgraph_localization import ATTRIBUTION, MAP, WINDOWS, Recording
except ImportError:
    Recording = None


@unittest.skipIf(Recording is None, "requires the recorded research environment")
class VerifiedRecordingTests(unittest.TestCase):
    def test_digest_describes_the_returned_bytes_and_never_caches_a_read(self) -> None:
        assert Recording is not None
        original = b"known lidar bytes"
        digest = hashlib.sha256(original).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            key = "return.bin"
            inventory = {
                "schema": "qvet.boreas_rt_localization_inputs/1",
                "map": MAP,
                "attribution": ATTRIBUTION,
                "windows": {drive: {} for drive in WINDOWS},
                "objects": {key: {"sha256": digest, "bytes": len(original)}},
            }
            raw_manifest = json.dumps(inventory).encode()
            (path / "inputs.json").write_bytes(raw_manifest)
            artifact = path / key
            artifact.write_bytes(original)
            recording = Recording(path, hashlib.sha256(raw_manifest).hexdigest())
            retained, checked = recording.read_verified(key)
            for changed in (b"new!! lidar bytes", original[:-1]):
                replacement = path / "replacement"
                replacement.write_bytes(changed)
                replacement.replace(artifact)
                with self.assertRaisesRegex(ValueError, "integrity check"):
                    recording.read_verified(key)
            self.assertEqual((retained, checked), (original, digest))
