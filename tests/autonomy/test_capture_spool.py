from __future__ import annotations

import gzip
import tempfile
import time
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from fastapi.testclient import TestClient
from solders.keypair import Keypair

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.device_proof import SignedCapture, enrollment_message
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.field_capture import prepare_capture, queue_capture
from qvet_autonomy.collection.spool import CaptureSpool, http_transport
from qvet_autonomy.replay.fixture import generate_deterministic_fixture

from .test_device_capture import capture_body
from .test_enterprise_api import _auth, _chunk, _settings


class CaptureSpoolTests(unittest.TestCase):
    def test_http_transport_retries_only_explicit_encoding_rejections(self) -> None:
        received: list[tuple[str | None, bytes]] = []

        class Receiver(BaseHTTPRequestHandler):
            def do_PUT(self) -> None:
                received.append(
                    (
                        self.headers.get("Content-Encoding"),
                        self.rfile.read(int(self.headers["Content-Length"])),
                    )
                )
                if self.headers.get("Content-Encoding"):
                    self.send_response(415)
                    if len(received) == 1:
                        self.send_header("Accept-Encoding", "identity")
                    self.end_headers()
                else:
                    self.send_response(201)
                    self.end_headers()
                    self.wfile.write(b'{"session_id":"session-a"}')

        with HTTPServer(("127.0.0.1", 0), Receiver) as server:
            thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            self.addCleanup(thread.join)
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                path = (
                    "/api/autonomy/v1/captures/sessions/session-a/chunks/chunk-000000"
                )
                body = _chunk().to_json().encode()
                send = http_transport(origin, "fixture", coding="gzip")
                self.assertEqual(send("PUT", path, body), "session-a")
                self.assertEqual(send("PUT", path, body), "session-a")
                with self.assertRaisesRegex(OSError, "415"):
                    http_transport(origin, "fixture", coding="gzip")("PUT", path, body)
            finally:
                server.shutdown()
        self.assertEqual(
            [encoding for encoding, _ in received], ["gzip", None, None, "gzip"]
        )
        self.assertEqual(gzip.decompress(received[0][1]), body)
        self.assertEqual(received[1:3], [(None, body), (None, body)])

    def test_host_rejects_radar_after_last_trusted_pose_before_signing(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path = root / "capture.mcap"
            # The last radar sample is at 150 ms; the last GNSS fix is at 100 ms.
            generate_deterministic_fixture(path, duration_s=0.15)
            with self.assertRaisesRegex(ValueError, "no synchronized GNSS bracket"):
                prepare_capture(
                    path,
                    root / "package",
                    tenant="fleet",
                    device="pod",
                    epoch=1,
                    boot="boot-one",
                    calibration_sha256="1" * 64,
                    clock_uncertainty_ns=5_000_000,
                )
            self.assertFalse((root / "package").exists())

    def test_host_capture_external_signature_and_epoch_bound_queue(self) -> None:
        key = Keypair()
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path = root / "capture.mcap"
            fixture = generate_deterministic_fixture(path, duration_s=2)
            manifest = prepare_capture(
                path,
                root / "package",
                tenant="fleet",
                device="pod",
                epoch=2,
                boot="boot-one",
                calibration_sha256="1" * 64,
                clock_uncertainty_ns=5_000_000,
            )
            self.assertEqual(manifest.session_id, fixture.session_id)
            self.assertEqual(manifest.key_epoch, 2)
            signing_bytes = (root / "package" / "signing-message.bin").read_bytes()
            self.assertEqual(signing_bytes, manifest.signing_bytes())
            with CaptureSpool(root / "spool.db", byte_limit=2_000_000) as spool:
                with self.assertRaises(PermissionError):
                    queue_capture(
                        root / "package",
                        spool,
                        str(Keypair().pubkey()),
                        str(key.sign_message(signing_bytes)),
                    )
                self.assertEqual(spool.stats().queued_captures, 0)
                self.assertTrue(
                    queue_capture(
                        root / "package",
                        spool,
                        str(key.pubkey()),
                        str(key.sign_message(signing_bytes)),
                    )
                )
                self.assertEqual(spool.stats().queued_captures, 1)

    def test_lost_response_and_restart_replay_one_signed_capture(self) -> None:
        chunk = _chunk()
        key = Keypair()
        _, body = capture_body(dict(chunk.to_dict()), key, time.time_ns())
        signed = SignedCapture.model_validate(body["signed_manifest"])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = _settings(root)
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as store,
                TestClient(create_app(settings)) as client,
            ):
                store.create_tenant("fleet", "Fleet")
                store.register_device("fleet", "pod")
                public_key = str(key.pubkey())
                store.enroll_device_key(
                    "fleet",
                    "pod",
                    1,
                    public_key,
                    str(
                        key.sign_message(
                            enrollment_message("fleet", "pod", 1, public_key)
                        )
                    ),
                )
                token = store.issue_api_key(
                    tenant_id="fleet",
                    role="CONTRIBUTOR",
                    scopes=("captures:write",),
                    label="spool writer",
                    device_id="pod",
                ).token
                requests: list[str] = []

                def send(method: str, path: str, payload: bytes) -> str:
                    requests.append(method + " " + path)
                    headers = {**_auth(token), "Content-Type": "application/json"}
                    if len(requests) == 2:
                        headers["Content-Encoding"] = "gzip"
                        payload = gzip.compress(payload)
                    reply = client.request(
                        method, path, content=payload, headers=headers
                    )
                    reply.raise_for_status()
                    if method == "PUT":
                        self.assertEqual(reply.json()["replayed"], len(requests) == 3)
                    if len(requests) == 2:
                        raise OSError(
                            "transport disconnected after server committed the chunk"
                        )
                    return str(reply.json()["session_id"])

                @contextmanager
                def spool() -> Iterator[CaptureSpool]:
                    with CaptureSpool(root / "edge.db", byte_limit=200_000) as queue:
                        yield queue

                with CaptureSpool(root / "small.db", byte_limit=64) as small:
                    self.assertFalse(
                        small.enqueue(signed, (chunk,), public_key=public_key)
                    )
                    self.assertEqual(small.stats().refused_captures, 1)
                    self.assertEqual(small.stats().queued_bytes, 0)
                with spool() as queue:
                    self.assertTrue(
                        queue.enqueue(signed, (chunk,), public_key=public_key)
                    )
                    self.assertTrue(
                        queue.enqueue(signed, (chunk,), public_key=public_key)
                    )
                    self.assertEqual(queue.stats().queued_captures, 1)
                    with self.assertRaises(OSError):
                        queue.upload_one(send)
                with spool() as queue:
                    self.assertEqual(queue.upload_one(send), chunk.session_id)
                    self.assertEqual(queue.stats().completed_captures, 1)
                    self.assertEqual(queue.stats().queued_bytes, 0)
                    self.assertIsNone(queue.upload_one(send))
                self.assertEqual(
                    [item.split(" ")[0] for item in requests],
                    ["POST", "PUT", "PUT", "POST"],
                )
                session = store.capture_session("fleet", chunk.session_id)
                self.assertEqual(
                    (session.status, session.received_chunk_count), ("READY", 1)
                )
                with CaptureSpool(root / "revoked.db", byte_limit=200_000) as queue:
                    self.assertTrue(
                        queue.enqueue(signed, (chunk,), public_key=public_key)
                    )
                    store.revoke_device_key("fleet", "pod", 1)

                    def rejected_send(method: str, path: str, payload: bytes) -> str:
                        reply = client.request(
                            method,
                            path,
                            content=payload,
                            headers={
                                **_auth(token),
                                "Content-Type": "application/json",
                            },
                        )
                        self.assertEqual(reply.status_code, 401)
                        raise OSError("capture server rejected the upload (HTTP 401)")

                    with self.assertRaisesRegex(OSError, "HTTP 401"):
                        queue.upload_one(rejected_send)
                    self.assertEqual(
                        (
                            queue.stats().queued_captures,
                            queue.stats().completed_captures,
                        ),
                        (1, 0),
                    )
