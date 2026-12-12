"""Managed-provider TLS interoperability on loopback, without service configuration."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


class EdgeHybridTlsTest(unittest.TestCase):
    def test_strict_hybrid_tls_rejects_classical_peer_and_wrong_certificate_name(
        self,
    ) -> None:
        configured = os.environ.get("QVET_PQ_OPENSSL")
        if not configured:
            self.skipTest("set QVET_PQ_OPENSSL to a trusted OpenSSL 3.5+ executable")
        executable = Path(configured).resolve(strict=True)
        group = "X25519MLKEM768"
        with tempfile.TemporaryDirectory(prefix="qvet-hybrid-transport-") as directory:
            root = Path(directory)
            subprocess.run(
                [
                    executable,
                    "req",
                    "-x509",
                    "-newkey",
                    "ed25519",
                    "-nodes",
                    "-days",
                    "1",
                    "-subj",
                    "/CN=localhost",
                    "-addext",
                    "subjectAltName=DNS:localhost",
                    "-keyout",
                    "key.pem",
                    "-out",
                    "cert.pem",
                ],
                cwd=root,
                capture_output=True,
                check=True,
                timeout=10,
            )
            with socket.socket() as port:
                port.bind(("127.0.0.1", 0))
                endpoint = f"127.0.0.1:{port.getsockname()[1]}"
            with subprocess.Popen(
                [
                    executable,
                    "s_server",
                    "-accept",
                    endpoint,
                    "-tls1_3",
                    "-groups",
                    group,
                    "-cert",
                    "cert.pem",
                    "-key",
                    "key.pem",
                    "-www",
                    "-quiet",
                ],
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ) as server:
                try:

                    def connect(
                        groups: str, hostname: str
                    ) -> subprocess.CompletedProcess[str]:
                        return subprocess.run(
                            [
                                executable,
                                "s_client",
                                "-connect",
                                endpoint,
                                "-tls1_3",
                                "-groups",
                                groups,
                                "-verify_return_error",
                                "-verify_hostname",
                                hostname,
                                "-CAfile",
                                "cert.pem",
                            ],
                            input="",
                            encoding="utf-8",
                            errors="replace",
                            cwd=root,
                            capture_output=True,
                            timeout=10,
                            check=False,
                        )

                    started = 0.0
                    for _ in range(20):
                        started = time.perf_counter()
                        accepted = connect(group, "localhost")
                        if accepted.returncode == 0 or server.poll() is not None:
                            break
                        time.sleep(0.05)
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    self.assertEqual(accepted.returncode, 0, accepted.stderr)
                    self.assertRegex(
                        accepted.stdout + accepted.stderr,
                        r"(?:Negotiated TLS1\.3 group|Server Temp Key|Peer Temp Key):\s*X25519MLKEM768\b",
                    )
                    self.assertIn("Verify return code: 0 (ok)", accepted.stdout)
                    sizes = re.search(
                        r"SSL handshake has read (\d+) bytes and written (\d+) bytes",
                        accepted.stdout,
                    )
                    self.assertIsNotNone(sizes, accepted.stdout)
                    assert sizes is not None
                    self.assertGreater(int(sizes[1]), 0)
                    self.assertGreater(int(sizes[2]), 0)
                    classical = connect("X25519", "localhost")
                    self.assertNotEqual(classical.returncode, 0)
                    self.assertIn("handshake failure", classical.stderr.lower())
                    wrong_name = connect(group, "wrong.invalid")
                    self.assertNotEqual(wrong_name.returncode, 0)
                    self.assertIn("hostname mismatch", wrong_name.stderr.lower())
                    print(
                        f"\nTLS 1.3 {group}: read {sizes[1]} B, wrote {sizes[2]} B; {elapsed_ms:.1f} ms including process startup"
                    )
                finally:
                    server.terminate()
                    server.wait(timeout=10)
