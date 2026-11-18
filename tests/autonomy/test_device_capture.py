from __future__ import annotations

import hashlib
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from solders.keypair import Keypair

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.device_proof import enrollment_message
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import canonical_json
from qvet_autonomy.replay.channel_registry import (
    load_schema_document,
    normalize_json_value,
)

from .test_enterprise_api import _auth, _chunk, _settings

ROOT = "/api/autonomy/v1/captures/sessions"


class DeviceCaptureTests(unittest.TestCase):
    def test_unenrolled_signature_does_not_fall_back_to_tenant_ingestion(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as store,
                TestClient(create_app(settings)) as client,
            ):
                store.create_tenant("fleet", "Fleet")
                store.register_device("fleet", "pod")
                token = store.issue_api_key(
                    tenant_id="fleet",
                    role="CONTRIBUTOR",
                    scopes=("captures:write",),
                    label="legacy",
                ).token
                chunk = _chunk()
                now = time.time_ns()
                key = Keypair()
                _, payload = capture_body(chunk.to_dict(), key, now)
                Draft202012Validator(
                    load_schema_document("qvet.capture_manifest.v1.json")
                ).validate(payload["signed_manifest"])
                response = client.post(ROOT, headers=_auth(token), json=payload)
                self.assertEqual(response.status_code, 403, response.text)
                self.assertEqual(response.json()["error"]["code"], "DEVICE_FORBIDDEN")

    def test_key_epoch_and_ranges_fence_replays(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as store,
                TestClient(create_app(settings)) as client,
            ):
                for tenant, device in (
                    ("fleet", "pod"),
                    ("fleet", "spare"),
                    ("other", "foreign"),
                ):
                    store.create_tenant(tenant, tenant)
                    store.register_device(tenant, device)

                def enroll(
                    tenant: str, device: str, epoch: int, key: Keypair
                ) -> dict[str, str]:
                    pubkey = str(key.pubkey())
                    signature = key.sign_message(
                        enrollment_message(tenant, device, epoch, pubkey)
                    )
                    store.enroll_device_key(
                        tenant, device, epoch, pubkey, str(signature)
                    )
                    return _auth(
                        store.issue_api_key(
                            tenant_id=tenant,
                            role="CONTRIBUTOR",
                            scopes=("captures:write",),
                            label=device,
                            device_id=device,
                        ).token
                    )

                first, other = Keypair(), Keypair()
                device_auth = enroll("fleet", "pod", 1, first)
                spare_auth = enroll("fleet", "spare", 1, other)
                other_auth = enroll("other", "foreign", 1, Keypair())
                chunk = _chunk()
                now = time.time_ns()
                manifest, body = capture_body(chunk.to_dict(), first, now)
                for unauthorized in (spare_auth, other_auth):
                    self.assertEqual(
                        client.post(ROOT, headers=unauthorized, json=body).status_code,
                        403,
                    )
                tampered = dict(body)
                signed = body["signed_manifest"]
                if not isinstance(signed, dict):
                    self.fail("expected signed envelope")
                tampered["signed_manifest"] = {
                    **signed,
                    "manifest": {**manifest, "calibration_sha256": "b" * 64},
                }
                self.assertEqual(
                    client.post(ROOT, headers=device_auth, json=tampered).status_code,
                    403,
                )
                self.assertEqual(
                    client.post(ROOT, headers=device_auth, json=body).status_code, 201
                )
                self.assertEqual(
                    client.post(ROOT, headers=device_auth, json=body).status_code, 201
                )
                url = f"{ROOT}/{chunk.session_id}/chunks/{chunk.chunk_id}"
                self.assertEqual(
                    client.put(
                        url, headers=spare_auth, json=chunk.to_dict()
                    ).status_code,
                    403,
                )
                altered = replace(chunk, confidence=0.42)
                self.assertEqual(
                    client.put(
                        url, headers=device_auth, json=altered.to_dict()
                    ).status_code,
                    422,
                )
                self.assertEqual(
                    client.put(
                        url, headers=device_auth, json=chunk.to_dict()
                    ).status_code,
                    201,
                )
                complete = f"{ROOT}/{chunk.session_id}/complete"
                self.assertEqual(
                    client.post(
                        complete, headers=device_auth, json={"completed_at_ns": 0}
                    ).status_code,
                    409,
                )

                def finish(_: int) -> int:
                    return client.post(
                        complete,
                        headers=device_auth,
                        json={"completed_at_ns": chunk.capture_end_ns},
                    ).status_code

                with ThreadPoolExecutor(max_workers=2) as pool:
                    self.assertEqual(list(pool.map(finish, range(2))), [200, 200])
                self.assertTrue(
                    client.put(url, headers=device_auth, json=chunk.to_dict()).json()[
                        "replayed"
                    ]
                )
                second = Keypair()
                rotated = enroll("fleet", "pod", 2, second)
                self.assertEqual(
                    client.post(ROOT, headers=device_auth, json=body).status_code, 401
                )
                new = replace(chunk, session_id="new-session", chunk_id="new-chunk")
                _, old_capture = capture_body(new.to_dict(), second, now, epoch=2)
                self.assertEqual(
                    client.post(ROOT, headers=rotated, json=old_capture).status_code,
                    409,
                )
                saved = store.capture_attestation("fleet", chunk.session_id)
                self.assertIsNotNone(saved)
                assert saved is not None
                saved[0].verify(str(first.pubkey()))
                store.revoke_device_key("fleet", "pod", 2)
                self.assertEqual(
                    client.post(ROOT, headers=rotated, json=old_capture).status_code,
                    401,
                )


def capture_body(
    chunk: dict[str, object],
    key: Keypair,
    now: int,
    *,
    epoch: int = 1,
) -> tuple[dict[str, object], dict[str, object]]:
    portable = dict(chunk)
    for field in (
        "capture_start_ns",
        "capture_end_ns",
        "sequence_start",
        "sequence_end",
    ):
        portable[field] = str(portable[field])
    manifest: dict[str, object] = {
        "schema": "qvet.capture_manifest/1",
        "tenant_id": "fleet",
        "device_id": "pod",
        "session_id": chunk["session_id"],
        "key_epoch": epoch,
        "boot_id": "boot-1",
        "sensor_config_hash": chunk["sensor_config_hash"],
        "firmware_version": chunk["firmware_version"],
        "calibration_sha256": "a" * 64,
        "sequence_start": str(chunk["sequence_start"]),
        "sequence_end": str(chunk["sequence_end"]),
        "observation_from_ns": str(chunk["capture_start_ns"]),
        "observation_to_ns": str(chunk["capture_end_ns"]),
        "clock_uncertainty_ns": "0",
        "chunks": [
            {
                "chunk_id": chunk["chunk_id"],
                "sha256": hashlib.sha256(
                    canonical_json(normalize_json_value(portable)).encode()
                ).hexdigest(),
            }
        ],
    }
    message = (
        b"qvet.capture_manifest/1\x00"
        + canonical_json(normalize_json_value(manifest)).encode()
    )
    return manifest, {
        "session_id": chunk["session_id"],
        "device_id": "pod",
        "expected_chunk_count": 1,
        "sensor_config_hash": chunk["sensor_config_hash"],
        "firmware_version": chunk["firmware_version"],
        "created_at_ns": now,
        "signed_manifest": {
            "manifest": manifest,
            "signature": str(key.sign_message(message)),
        },
    }
