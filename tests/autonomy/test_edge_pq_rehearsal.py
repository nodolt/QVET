"""Opt-in host rehearsal for dual-signing the existing edge-update bytes."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from solders.keypair import Keypair

from qvet_autonomy.collection.signed_update import (
    SignedUpdate,
    UpdateManifest,
    UpdateStore,
)


class EdgePostQuantumRehearsal(unittest.TestCase):
    def test_both_proofs_bind_the_same_release_and_artifact(self) -> None:
        configured = os.environ.get("QVET_PQ_OPENSSL")
        if not configured:
            self.skipTest("set QVET_PQ_OPENSSL to a trusted OpenSSL 3.5+ executable")
        openssl = Path(configured).resolve(strict=True)
        artifact = b"QVET synthetic edge-update verification artifact\n"
        classical = Keypair()
        manifest = UpdateManifest(
            schema="qvet.edge_update/1",
            key_id="rehearsal-only",
            profile="radar",
            kind="model",
            release=2,
            artifact_bytes=len(artifact),
            artifact_sha256=sha256(artifact).hexdigest(),
        )
        trust = {manifest.key_id: str(classical.pubkey())}

        def sign(value: UpdateManifest, key: Keypair) -> SignedUpdate:
            return SignedUpdate(
                manifest=value,
                signature=str(key.sign_message(value.signing_bytes())),
            )

        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            message, private, public, proof = (
                root / name
                for name in ("manifest.bin", "transient.pem", "public.pem", "proof.bin")
            )

            def run(*args: str | Path) -> subprocess.CompletedProcess[bytes]:
                return subprocess.run(
                    [openssl, *args],
                    cwd=root,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=10,
                    check=False,
                )

            def require_success(*args: str | Path) -> None:
                result = run(*args)
                self.assertEqual(
                    result.returncode, 0, result.stderr.decode(errors="replace")
                )

            message.write_bytes(manifest.signing_bytes())
            require_success("genpkey", "-algorithm", "ML-DSA-65", "-out", private)
            require_success("pkey", "-in", private, "-pubout", "-out", public)
            require_success(
                "pkeyutl",
                "-sign",
                "-rawin",
                "-inkey",
                private,
                "-in",
                message,
                "-out",
                proof,
            )
            pq_signature = proof.read_bytes()
            self.assertEqual(len(pq_signature), 3309)

            def verify_both(
                release: SignedUpdate, payload: bytes, detached: bytes
            ) -> None:
                if release.manifest.kind != "model":
                    raise PermissionError(
                        "this rehearsal authority signs model updates only"
                    )
                release.verify(payload, "radar", trust)
                if len(detached) != 3309:
                    raise ValueError("missing or malformed ML-DSA-65 proof")
                message.write_bytes(release.manifest.signing_bytes())
                proof.write_bytes(detached)
                result = run(
                    "pkeyutl",
                    "-verify",
                    "-rawin",
                    "-pubin",
                    "-inkey",
                    public,
                    "-in",
                    message,
                    "-sigfile",
                    proof,
                )
                if result.returncode != 0:
                    raise ValueError("ML-DSA-65 proof did not verify")

            good = sign(manifest, classical)
            legacy = sign(manifest.model_copy(update={"release": 1}), classical)
            store = UpdateStore(root / "releases.db", "radar")
            self.assertEqual(store.activate(legacy, artifact, trust), 1)
            verify_both(good, artifact, pq_signature)
            self.assertEqual(store.activate(good, artifact, trust), 2)
            legacy.verify(artifact, "radar", trust)
            with self.assertRaises(PermissionError):
                verify_both(sign(manifest, Keypair()), artifact, pq_signature)
            with self.assertRaisesRegex(ValueError, "missing or malformed"):
                proposed = sign(manifest.model_copy(update={"release": 3}), classical)
                verify_both(proposed, artifact, b"")
            with self.assertRaisesRegex(PermissionError, "model updates only"):
                verify_both(
                    sign(manifest.model_copy(update={"kind": "firmware"}), classical),
                    artifact,
                    pq_signature,
                )
            with self.assertRaisesRegex(ValueError, "did not verify"):
                verify_both(
                    good, artifact, bytes([pq_signature[0] ^ 1]) + pq_signature[1:]
                )
            with self.assertRaisesRegex(ValueError, "did not verify"):
                changed = manifest.model_copy(update={"release": 3})
                verify_both(sign(changed, classical), artifact, pq_signature)
            with self.assertRaisesRegex(ValueError, "signed commitment"):
                verify_both(good, artifact.replace(b"QVET", b"EDIT"), pq_signature)
            with self.assertRaisesRegex(ValueError, "does not advance"):
                store.activate(legacy, artifact, trust)
            self.assertEqual(
                UpdateStore(root / "releases.db", "radar").load("model", trust),
                (good, artifact),
            )
            trust.clear()
            with self.assertRaises(PermissionError):
                verify_both(good, artifact, pq_signature)
