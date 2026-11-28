"""Execute the device registry lifecycle on an isolated loopback validator."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import socket
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.transaction import Transaction

from qvet_autonomy.api.device_proof import CaptureManifest, SignedCapture
from qvet_autonomy.api.device_registry import (
    PROGRAM_ID,
    RegistryDevice,
    device_pda,
    read_device,
)

_SYSTEM = Pubkey.default()
_LOADER = Pubkey.from_string("BPFLoaderUpgradeab1e11111111111111111111111")


class LocalRpc:
    def __init__(self, port: int) -> None:
        self.endpoint = f"http://127.0.0.1:{port}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(self, method: str, *params: object) -> object:
        body = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        )
        with self.opener.open(
            urllib.request.Request(
                self.endpoint, body.encode(), {"content-type": "application/json"}
            ),
            timeout=10,
        ) as response:
            envelope = json.load(response)
        if "error" in envelope:
            raise ValueError(envelope["error"])
        return envelope["result"]

    def finalized(self, signature: str) -> dict[str, object]:
        for _ in range(100):
            value = self.call(
                "getTransaction",
                signature,
                {"commitment": "finalized", "maxSupportedTransactionVersion": 0},
            )
            if isinstance(value, dict):
                meta = value["meta"]
                if not isinstance(meta, dict) or meta["err"] is not None:
                    raise ValueError(f"finalized device instruction failed: {meta}")
                return value
            time.sleep(0.2)
        raise TimeoutError("device lifecycle transaction did not finalize")

    def ready(self) -> bool:
        if self.call("getHealth") != "ok":
            return False
        raw = self.call(
            "getAccountInfo",
            str(PROGRAM_ID),
            {"commitment": "finalized", "encoding": "base64"},
        )
        return (
            isinstance(raw, dict)
            and raw["context"]["slot"] >= 2
            and isinstance(raw["value"], dict)
            and raw["value"].get("executable") is True
            and raw["value"].get("owner") == str(_LOADER)
        )

    def account(self, address: Pubkey) -> RegistryDevice:
        raw = self.call(
            "getAccountInfo",
            str(address),
            {"commitment": "finalized", "encoding": "base64"},
        )
        if not isinstance(raw, dict) or raw["value"] is None:
            raise ValueError("device account is absent")
        value = raw["value"]
        return read_device(
            address,
            Pubkey.from_string(value["owner"]),
            base64.b64decode(value["data"][0], validate=True),
            finalized_slot=raw["context"]["slot"],
        )


def _meta(key: Pubkey | Keypair, *, write: bool = False) -> AccountMeta:
    return AccountMeta(
        key.pubkey() if isinstance(key, Keypair) else key,
        isinstance(key, Keypair),
        write,
    )


def _send(
    rpc: LocalRpc,
    payer: Keypair,
    name: str,
    accounts: list[AccountMeta],
    args: bytes,
    signers: list[Keypair],
    *,
    reject: str | None = None,
) -> dict[str, object]:
    latest = rpc.call("getLatestBlockhash", {"commitment": "confirmed"})
    assert isinstance(latest, dict)
    block = Hash.from_string(latest["value"]["blockhash"])
    ix = Instruction(
        PROGRAM_ID,
        hashlib.sha256(f"global:{name}".encode()).digest()[:8] + args,
        accounts,
    )
    tx = Transaction.new_signed_with_payer(
        [ix], payer.pubkey(), [payer, *signers], block
    )
    try:
        signature = rpc.call(
            "sendTransaction",
            base64.b64encode(bytes(tx)).decode(),
            {"encoding": "base64", "preflightCommitment": "confirmed"},
        )
    except ValueError as exc:
        if reject is None or reject not in str(exc):
            raise
        return {"rejected": reject}
    if reject is not None:
        raise AssertionError(f"{name} unexpectedly accepted; expected {reject}")
    assert isinstance(signature, str)
    receipt = rpc.finalized(signature)
    meta = receipt["meta"]
    assert isinstance(meta, dict)
    return {
        "signature": signature,
        "slot": receipt["slot"],
        "compute_units": meta.get("computeUnitsConsumed"),
        "wire_bytes": len(bytes(tx)),
    }


def _capture(opaque: bytes, config: bytes, key: Keypair, epoch: int) -> SignedCapture:
    manifest = CaptureManifest.model_validate(
        {
            "schema": "qvet.capture_manifest/1",
            "tenant_id": "isolated-validator",
            "device_id": f"sr-{opaque.hex()}",
            "session_id": "synthetic-registry-capture",
            "key_epoch": epoch,
            "boot_id": "registry-test",
            "sensor_config_hash": f"sha256:{config.hex()}",
            "firmware_version": "synthetic/1",
            "calibration_sha256": "c" * 64,
            "sequence_start": "1",
            "sequence_end": "1",
            "observation_from_ns": "1000",
            "observation_to_ns": "1000",
            "clock_uncertainty_ns": "0",
            "chunks": [{"chunk_id": "synthetic-01", "sha256": "b" * 64}],
        }
    )
    return SignedCapture(
        manifest=manifest, signature=str(key.sign_message(manifest.signing_bytes()))
    )


def _denied(record: RegistryDevice, capture: SignedCapture) -> None:
    try:
        record.verify_capture(capture, "isolated-validator")
    except PermissionError:
        return
    raise AssertionError("unauthorized capture verified")


def _run(rpc: LocalRpc, payer: Keypair, upgrade: Keypair) -> dict[str, object]:
    issuer, intruder, old, new = Keypair(), Keypair(), Keypair(), Keypair()
    config = hashlib.sha256(b"isolated-test-configuration").digest()
    opaque = secrets.token_bytes(32)
    registry, _ = Pubkey.find_program_address([b"registry"], PROGRAM_ID)
    program_data, _ = Pubkey.find_program_address([bytes(PROGRAM_ID)], _LOADER)
    device, _ = device_pda(opaque)
    initialize = [
        _meta(registry, write=True),
        _meta(payer, write=True),
        _meta(issuer),
        _meta(_SYSTEM),
        _meta(PROGRAM_ID),
        _meta(program_data),
    ]
    _send(
        rpc,
        payer,
        "initialize_registry",
        [*initialize, _meta(intruder)],
        b"",
        [issuer, intruder],
        reject="UnauthorizedBootstrap",
    )
    init_receipt = _send(
        rpc,
        payer,
        "initialize_registry",
        [*initialize, _meta(upgrade)],
        b"",
        [issuer, upgrade],
    )

    def register(issuer_key: Keypair, target: Pubkey) -> list[AccountMeta]:
        return [
            _meta(registry),
            _meta(issuer_key),
            _meta(payer, write=True),
            _meta(target, write=True),
            _meta(old),
            _meta(_SYSTEM),
        ]

    _send(
        rpc,
        payer,
        "register_device",
        register(intruder, device),
        opaque + config,
        [intruder, old],
        reject="ConstraintHasOne",
    )
    _send(
        rpc,
        payer,
        "register_device",
        register(issuer, Pubkey.new_unique()),
        opaque + config,
        [issuer, old],
        reject="ConstraintSeeds",
    )
    registration = _send(
        rpc,
        payer,
        "register_device",
        register(issuer, device),
        opaque + config,
        [issuer, old],
    )
    duplicate = _send(
        rpc,
        payer,
        "register_device",
        register(issuer, device),
        opaque + config,
        [issuer, old],
        reject="already in use",
    )
    record = rpc.account(device)
    before = _capture(opaque, config, old, 1)
    capture_hash = record.verify_capture(before, "isolated-validator")
    _denied(record, _capture(opaque, config, intruder, 1))
    _denied(record, _capture(opaque, b"z" * 32, old, 1))

    def rotate(current: Keypair) -> list[AccountMeta]:
        return [
            _meta(registry),
            _meta(issuer),
            _meta(device, write=True),
            _meta(current),
            _meta(new),
        ]

    _send(
        rpc,
        payer,
        "rotate_device",
        rotate(intruder),
        struct.pack("<I", 1) + config,
        [issuer, intruder, new],
        reject="ConstraintHasOne",
    )
    _send(
        rpc,
        payer,
        "rotate_device",
        rotate(old),
        struct.pack("<I", 2) + config,
        [issuer, old, new],
        reject="WrongEpoch",
    )
    rotation = _send(
        rpc,
        payer,
        "rotate_device",
        rotate(old),
        struct.pack("<I", 1) + config,
        [issuer, old, new],
    )
    replay = _send(
        rpc,
        payer,
        "rotate_device",
        rotate(old),
        struct.pack("<I", 1) + config,
        [issuer, old, new],
        reject="ConstraintHasOne",
    )
    epoch2 = rpc.account(device)
    _denied(epoch2, before)
    after = _capture(opaque, config, new, 2)
    assert epoch2.verify_capture(after, "isolated-validator") == after.sha256
    replacement = Keypair()
    governance = [
        _meta(registry, write=True),
        _meta(replacement),
        _meta(PROGRAM_ID),
        _meta(program_data),
    ]
    _send(
        rpc,
        payer,
        "rotate_issuer",
        [*governance, _meta(issuer)],
        b"",
        [replacement, issuer],
        reject="UnauthorizedBootstrap",
    )
    issuer_rotation = _send(
        rpc,
        payer,
        "rotate_issuer",
        [*governance, _meta(upgrade)],
        b"",
        [replacement, upgrade],
    )
    _send(
        rpc,
        payer,
        "revoke_device",
        [_meta(registry), _meta(issuer), _meta(device, write=True)],
        struct.pack("<I", 2),
        [issuer],
        reject="ConstraintHasOne",
    )
    revocation = _send(
        rpc,
        payer,
        "revoke_device",
        [_meta(registry), _meta(replacement), _meta(device, write=True)],
        struct.pack("<I", 2),
        [replacement],
    )
    revoked = rpc.account(device)
    _denied(revoked, after)
    assert revoked.revoked and revoked.key_epoch == 2
    assert record.verify_capture(before, "isolated-validator") == capture_hash
    prior = registration["signature"]
    assert (
        isinstance(prior, str) and rpc.finalized(prior)["slot"] == registration["slot"]
    )
    return {
        "mode": "isolated-local-validator",
        "device": str(device),
        "device_account_bytes": 118,
        "rent_exempt_lamports": rpc.call("getMinimumBalanceForRentExemption", 118),
        "initialization": init_receipt,
        "registration": registration,
        "duplicate": duplicate,
        "rotation": rotation,
        "replayed_rotation": replay,
        "issuer_rotation": issuer_rotation,
        "revocation": revocation,
        "synthetic_capture_sha256": capture_hash,
        "current_epoch": revoked.key_epoch,
        "historical_registration_verified": True,
        "payment_submitted": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("--port", type=int, default=18990)
    args = parser.parse_args()
    program = args.program.resolve(strict=True)
    if program.name != "qvet_device_registry.so" or not 1024 <= args.port <= 65000:
        parser.error("use a built registry SBF program and a nonprivileged local port")
    for port in (args.port, args.port + 1, args.port + 20, args.port + 30):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", port))
    payer, upgrade = Keypair(), Keypair()
    with (
        tempfile.TemporaryDirectory(prefix="qvet-device-registry-") as tmp,
        (Path(tmp) / "validator.log").open("w+b") as log,
    ):
        validator = subprocess.Popen(
            [
                "solana-test-validator",
                "--ledger",
                str(Path(tmp) / "ledger"),
                "--bind-address",
                "127.0.0.1",
                "--rpc-port",
                str(args.port),
                "--faucet-port",
                str(args.port + 20),
                "--gossip-port",
                str(args.port + 30),
                "--mint",
                str(payer.pubkey()),
                "--upgradeable-program",
                str(PROGRAM_ID),
                str(program),
                str(upgrade.pubkey()),
            ],
            stdout=log,
            stderr=log,
        )
        rpc = LocalRpc(args.port)
        try:
            for _ in range(120):
                if validator.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read(16000).decode(errors="replace"))
                try:
                    if rpc.ready():
                        break
                except (urllib.error.URLError, ValueError):
                    pass
                time.sleep(0.25)
            else:
                log.seek(0)
                raise TimeoutError(
                    "isolated program did not reach finalized readiness: "
                    + log.read(16000).decode(errors="replace")
                )
            print(json.dumps(_run(rpc, payer, upgrade), sort_keys=True))
        finally:
            validator.terminate()
            try:
                validator.wait(timeout=10)
            except subprocess.TimeoutExpired:
                validator.kill()
                validator.wait(timeout=10)


if __name__ == "__main__":
    main()
