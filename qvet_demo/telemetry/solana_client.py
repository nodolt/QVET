"""Typed Solana RPC client for the QVET DePIN protocol."""

from __future__ import annotations

import base64
import hashlib
import json
import struct
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final, TypeAlias, cast

from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.system_program import ID as SYSTEM_PROGRAM_ID
from solders.transaction import Transaction

from qvet_demo.telemetry.solana_attestation import (
    audit_commitment_artifact,
    audit_corridor_artifact,
)

PROGRAM_ID: Final = Pubkey.from_string("7tpuVFvxNC5axdj2SQMF1jXoFbJxS2bAXpoMau3h2usF")
NETWORK_CONFIG_SEED: Final = b"network_config"
NODE_SEED: Final = b"node"
STATE_COMMITMENT_SEED: Final = b"state_commitment"
VAULT_SEED: Final = b"vault"
CONFIRMED_COMMITMENT: Final = "confirmed"
DEFAULT_STAKE_LAMPORTS: Final = 2_000_000
TOKEN_PROGRAM_ID: Final = Pubkey.from_string(
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
)

JsonValue: TypeAlias = (
    None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]
)
JsonObject: TypeAlias = dict[str, JsonValue]


def _base58_encode(payload: bytes) -> str:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    number = int.from_bytes(payload, "big")
    encoded = ""
    while number:
        number, remainder = divmod(number, 58)
        encoded = alphabet[remainder] + encoded
    leading_zeroes = len(payload) - len(payload.lstrip(b"\0"))
    return (alphabet[0] * leading_zeroes) + (encoded or alphabet[0])


def _anchor_discriminator(namespace: str, name: str) -> bytes:
    return hashlib.sha256(f"{namespace}:{name}".encode("utf-8")).digest()[:8]


def _fixed_utf8(value: str, size: int, field_name: str) -> bytes:
    encoded = value.encode("utf-8")
    if not encoded or len(encoded) > size:
        raise ValueError(f"{field_name} must contain 1 to {size} UTF-8 bytes")
    return encoded.ljust(size, b"\0")


def _digest32(value: object, field_name: str) -> bytes:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{field_name} must be a 32-byte lowercase hexadecimal digest")
    try:
        digest = bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be hexadecimal") from exc
    if len(digest) != 32:
        raise ValueError(f"{field_name} must be 32 bytes")
    return digest


def _read_artifact(path: Path) -> JsonObject:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError("commitment artifact must be a JSON object")
    return cast(JsonObject, raw)


def derive_network_config_pda() -> Pubkey:
    return Pubkey.find_program_address([NETWORK_CONFIG_SEED], PROGRAM_ID)[0]


def derive_node_pda(node_pubkey: Pubkey) -> Pubkey:
    return Pubkey.find_program_address([NODE_SEED, bytes(node_pubkey)], PROGRAM_ID)[0]


def derive_commitment_pda(node_account: Pubkey, epoch_index: int) -> Pubkey:
    return Pubkey.find_program_address(
        [STATE_COMMITMENT_SEED, bytes(node_account), struct.pack("<Q", epoch_index)],
        PROGRAM_ID,
    )[0]


def derive_vault_pda(node_account: Pubkey) -> Pubkey:
    return Pubkey.find_program_address(
        [VAULT_SEED, bytes(node_account)], PROGRAM_ID
    )[0]


@dataclass(frozen=True, slots=True)
class SlashDistribution:
    total: int
    challenger_bounty: int
    protocol_reserve: int


def split_slash_amount(vault_balance: int) -> SlashDistribution:
    if vault_balance <= 0:
        raise ValueError("vault balance must be positive")
    total = max(vault_balance * 2_000 // 10_000, 1)
    challenger_bounty = total * 2_000 // 10_000
    return SlashDistribution(total, challenger_bounty, total - challenger_bounty)


@dataclass(frozen=True, slots=True)
class TransactionReceipt:
    signature: str
    slot: int
    status: str
    node_pubkey: str
    node_pda: str
    commitment_pda: str | None = None


@dataclass(frozen=True, slots=True)
class OnchainVerification:
    verified: bool
    mismatches: tuple[str, ...]
    onchain_slot: int
    commitment_pda: str


@dataclass(frozen=True, slots=True)
class CorridorCommitmentAccount:
    node_account: str
    epoch_index: int
    timestamp: int
    slot: int
    state_root: str
    action_digest: str
    telemetry_digest: str
    corridor_root: str
    decision_rule_code: int
    is_verified: bool
    verified_by: str
    verified_at: int
    challenge_count: int
    challenged_root: str
    bump: int


def decode_corridor_commitment(data: bytes) -> CorridorCommitmentAccount:
    expected = _anchor_discriminator("account", "CorridorStateCommitment")
    minimum_size = 270
    if len(data) < minimum_size:
        raise ValueError(
            f"commitment account data must be at least {minimum_size} bytes"
        )
    if data[:8] != expected:
        raise ValueError(
            "commitment account discriminator does not match QVET protocol"
        )
    return CorridorCommitmentAccount(
        node_account=str(Pubkey.from_bytes(data[8:40])),
        epoch_index=struct.unpack_from("<Q", data, 40)[0],
        timestamp=struct.unpack_from("<q", data, 48)[0],
        slot=struct.unpack_from("<Q", data, 56)[0],
        state_root=data[64:96].hex(),
        action_digest=data[96:128].hex(),
        telemetry_digest=data[128:160].hex(),
        corridor_root=data[160:192].hex(),
        decision_rule_code=struct.unpack_from("<H", data, 192)[0],
        is_verified=bool(data[194]),
        verified_by=str(Pubkey.from_bytes(data[195:227])),
        verified_at=struct.unpack_from("<q", data, 227)[0],
        challenge_count=struct.unpack_from("<H", data, 235)[0],
        challenged_root=data[237:269].hex(),
        bump=data[269],
    )


class MockSolanaLedger:
    """Persistent deterministic local ledger used by mock CLI operations."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def read(self) -> JsonObject:
        if not self.path.exists():
            return {
                "nextSlot": 4_200_000,
                "nodes": {},
                "commitments": {},
                "corridorCommitments": {},
            }
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TypeError("mock Solana ledger must be a JSON object")
        return cast(JsonObject, data)

    def write(self, data: Mapping[str, JsonValue]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(f"{self.path.suffix}.tmp")
        temporary.write_text(
            json.dumps(data, indent=2, sort_keys=True), encoding="utf-8"
        )
        temporary.replace(self.path)


class SolanaProtocolClient:
    """Submit QVET Anchor instructions or execute a deterministic local replay."""

    def __init__(
        self,
        rpc_url: str,
        *,
        mock_ledger: MockSolanaLedger | None = None,
        dry_run: bool = False,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.rpc_url = rpc_url
        self.mock_ledger = mock_ledger
        self.dry_run = dry_run
        self.timeout_seconds = timeout_seconds
        self._request_id = 0

    @property
    def is_mock(self) -> bool:
        return self.mock_ledger is not None or self.rpc_url.startswith("mock://")

    def register_node(
        self,
        *,
        intersection_id: str,
        keypair_path: Path | None,
        stake_amount: int = DEFAULT_STAKE_LAMPORTS,
        jurisdiction_id: str = "QVET-GLOBAL",
        latitude_scaled: int = 0,
        longitude_scaled: int = 0,
        firmware_version: int = 1,
        stake_mint: str | None = None,
        authority_stake_account: str | None = None,
    ) -> TransactionReceipt:
        if stake_amount <= 0:
            raise ValueError("stake_amount must be greater than zero")
        if self.is_mock:
            node_pubkey = Pubkey.from_bytes(
                hashlib.sha256(f"qvet:{intersection_id}".encode("utf-8")).digest()
            )
            node_pda = derive_node_pda(node_pubkey)
            payload: JsonObject = {
                "instruction": "register_node",
                "intersectionId": intersection_id,
                "nodePubkey": str(node_pubkey),
                "nodePda": str(node_pda),
                "stakeAmount": stake_amount,
                "vaultPda": str(derive_vault_pda(node_pda)),
            }
            return self._mock_register(payload)

        keypair = self._load_keypair(keypair_path)
        if stake_mint is None or authority_stake_account is None:
            raise ValueError(
                "--stake-mint and --stake-token-account are required for live registration"
            )
        parsed_stake_mint = Pubkey.from_string(stake_mint)
        parsed_stake_account = Pubkey.from_string(authority_stake_account)
        node_pubkey = keypair.pubkey()
        node_pda = derive_node_pda(node_pubkey)
        vault_pda = derive_vault_pda(node_pda)
        hardware_id_hash = hashlib.sha256(
            f"{intersection_id}:{node_pubkey}".encode("utf-8")
        ).digest()
        data = b"".join(
            (
                _anchor_discriminator("global", "register_node"),
                hardware_id_hash,
                _fixed_utf8(jurisdiction_id, 16, "jurisdiction_id"),
                _fixed_utf8(intersection_id, 32, "intersection_id"),
                struct.pack("<q", latitude_scaled),
                struct.pack("<q", longitude_scaled),
                struct.pack("<I", firmware_version),
                struct.pack("<Q", stake_amount),
            )
        )
        instruction = Instruction(
            PROGRAM_ID,
            data,
            [
                AccountMeta(derive_network_config_pda(), False, True),
                AccountMeta(node_pda, False, True),
                AccountMeta(vault_pda, False, True),
                AccountMeta(parsed_stake_mint, False, False),
                AccountMeta(parsed_stake_account, False, True),
                AccountMeta(node_pubkey, True, False),
                AccountMeta(node_pubkey, True, True),
                AccountMeta(TOKEN_PROGRAM_ID, False, False),
                AccountMeta(SYSTEM_PROGRAM_ID, False, False),
            ],
        )
        signature, slot, status = self._submit_instruction(instruction, keypair)
        return TransactionReceipt(
            signature=signature,
            slot=slot,
            status=status,
            node_pubkey=str(node_pubkey),
            node_pda=str(node_pda),
        )

    def commit_epoch(
        self,
        *,
        artifact_path: Path,
        keypair_path: Path | None,
        node_pubkey: str | None = None,
    ) -> TransactionReceipt:
        local_audit = audit_commitment_artifact(artifact_path)
        if not local_audit.verified:
            raise ValueError(
                f"artifact digest verification failed: {','.join(local_audit.mismatches)}"
            )
        artifact = _read_artifact(artifact_path)
        epoch_index = artifact.get("epochIndex")
        if not isinstance(epoch_index, int) or epoch_index < 0:
            raise ValueError("artifact epochIndex must be a non-negative integer")

        if self.is_mock:
            if node_pubkey is None:
                node_pubkey = self._single_mock_node_pubkey()
            parsed_pubkey = Pubkey.from_string(node_pubkey)
            node_pda = derive_node_pda(parsed_pubkey)
            commitment_pda = derive_commitment_pda(node_pda, epoch_index)
            payload: JsonObject = {
                "instruction": "commit_corridor_state",
                "nodePubkey": node_pubkey,
                "nodePda": str(node_pda),
                "commitmentPda": str(commitment_pda),
                "epochIndex": epoch_index,
                "stateRoot": cast(str, artifact["stateRoot"]),
                "actionDigest": cast(str, artifact["actionDigest"]),
                "telemetryDigest": cast(str, artifact["telemetryDigest"]),
                "corridorRoot": cast(
                    str, artifact.get("corridorRoot", artifact["stateRoot"])
                ),
                "decisionRuleCode": cast(int, artifact.get("decisionRuleCode", 1)),
            }
            return self._mock_commit(payload)

        keypair = self._load_keypair(keypair_path)
        parsed_pubkey = keypair.pubkey()
        node_pda = derive_node_pda(parsed_pubkey)
        commitment_pda = derive_commitment_pda(node_pda, epoch_index)
        rule_code = artifact.get("decisionRuleCode", 1)
        if not isinstance(rule_code, int) or not 0 <= rule_code <= 65_535:
            raise ValueError("decisionRuleCode must fit in an unsigned 16-bit integer")
        data = b"".join(
            (
                _anchor_discriminator("global", "commit_corridor_state"),
                struct.pack("<Q", epoch_index),
                _digest32(artifact.get("stateRoot"), "stateRoot"),
                _digest32(artifact.get("actionDigest"), "actionDigest"),
                _digest32(artifact.get("telemetryDigest"), "telemetryDigest"),
                _digest32(
                    artifact.get("corridorRoot", artifact.get("stateRoot")),
                    "corridorRoot",
                ),
                struct.pack("<H", rule_code),
            )
        )
        instruction = Instruction(
            PROGRAM_ID,
            data,
            [
                AccountMeta(derive_network_config_pda(), False, True),
                AccountMeta(node_pda, False, True),
                AccountMeta(commitment_pda, False, True),
                AccountMeta(parsed_pubkey, True, False),
                AccountMeta(parsed_pubkey, True, True),
                AccountMeta(SYSTEM_PROGRAM_ID, False, False),
            ],
        )
        signature, slot, status = self._submit_instruction(instruction, keypair)
        return TransactionReceipt(
            signature=signature,
            slot=slot,
            status=status,
            node_pubkey=str(parsed_pubkey),
            node_pda=str(node_pda),
            commitment_pda=str(commitment_pda),
        )

    def commit_corridor(
        self, *, artifact_path: Path, expected_node_count: int
    ) -> TransactionReceipt:
        if not self.is_mock:
            raise ValueError(
                "corridor aggregation submission requires mock or dry-run mode"
            )
        audit = audit_corridor_artifact(artifact_path)
        if not audit.verified:
            raise ValueError("corridor artifact root verification failed")
        artifact = _read_artifact(artifact_path)
        leaf_count = artifact.get("leafCount")
        corridor_root = artifact.get("corridorRoot")
        corridor_id = artifact.get("corridorId")
        epoch_index = artifact.get("epochIndex")
        if leaf_count != expected_node_count:
            raise ValueError(
                f"corridor artifact contains {leaf_count} leaves, expected {expected_node_count}"
            )
        if not isinstance(corridor_root, str) or not isinstance(corridor_id, str):
            raise TypeError("corridor artifact identity and root must be strings")
        if not isinstance(epoch_index, int) or epoch_index < 0:
            raise ValueError("corridor artifact epochIndex must be non-negative")
        ledger = self._mock_ledger().read()
        next_slot = ledger.get("nextSlot", 4_200_000)
        if not isinstance(next_slot, int):
            raise TypeError("mock ledger slot is invalid")
        slot = next_slot + 1
        aggregator = Pubkey.from_bytes(hashlib.sha256(corridor_id.encode()).digest())
        corridor_pda = Pubkey.from_bytes(bytes.fromhex(corridor_root))
        payload: JsonObject = {
            "instruction": "commit_corridor_root",
            "corridorId": corridor_id,
            "corridorRoot": corridor_root,
            "epochIndex": epoch_index,
            "leafCount": expected_node_count,
        }
        signature = self._mock_signature(payload, slot)
        if not self.dry_run:
            records = ledger.get("corridorCommitments")
            if records is None:
                records = {}
                ledger["corridorCommitments"] = records
            if not isinstance(records, dict):
                raise ValueError("mock ledger corridor commitment index is invalid")
            records[str(corridor_pda)] = {
                **payload,
                "slot": slot,
                "signature": signature,
            }
            ledger["nextSlot"] = slot
            self._mock_ledger().write(ledger)
        return TransactionReceipt(
            signature,
            slot,
            "simulated" if self.dry_run else "confirmed",
            str(aggregator),
            str(aggregator),
            str(corridor_pda),
        )

    def verify_onchain(
        self,
        *,
        node_pubkey: str,
        epoch_index: int,
        artifact_path: Path,
    ) -> OnchainVerification:
        parsed_pubkey = Pubkey.from_string(node_pubkey)
        commitment_pda = derive_commitment_pda(
            derive_node_pda(parsed_pubkey), epoch_index
        )
        artifact = _read_artifact(artifact_path)
        artifact_epoch = artifact.get("epochIndex")
        if artifact_epoch != epoch_index:
            raise ValueError(
                f"artifact epochIndex {artifact_epoch} does not match requested epoch {epoch_index}"
            )
        if self.is_mock:
            ledger = self._mock_ledger().read()
            commitments = ledger.get("commitments")
            if not isinstance(commitments, dict):
                raise ValueError("mock ledger commitment index is invalid")
            raw = commitments.get(str(commitment_pda))
            if not isinstance(raw, dict):
                raise ValueError(f"commitment account not found: {commitment_pda}")
            onchain = raw
        else:
            onchain = self._fetch_commitment_account(commitment_pda)

        comparisons = (
            ("stateRoot", artifact.get("stateRoot"), onchain.get("stateRoot")),
            ("actionDigest", artifact.get("actionDigest"), onchain.get("actionDigest")),
            (
                "telemetryDigest",
                artifact.get("telemetryDigest"),
                onchain.get("telemetryDigest"),
            ),
        )
        mismatches = tuple(
            name for name, local, remote in comparisons if local != remote
        )
        slot = onchain.get("slot")
        if not isinstance(slot, int):
            raise ValueError("commitment slot is invalid")
        return OnchainVerification(
            verified=not mismatches,
            mismatches=mismatches,
            onchain_slot=slot,
            commitment_pda=str(commitment_pda),
        )

    def _mock_ledger(self) -> MockSolanaLedger:
        if self.mock_ledger is None:
            raise RuntimeError("mock ledger is not configured")
        return self.mock_ledger

    def _single_mock_node_pubkey(self) -> str:
        ledger = self._mock_ledger().read()
        nodes = ledger.get("nodes")
        if not isinstance(nodes, dict) or len(nodes) != 1:
            raise ValueError(
                "--node is required unless the mock ledger contains one node"
            )
        return next(iter(nodes))

    def _mock_signature(self, payload: Mapping[str, JsonValue], slot: int) -> str:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return _base58_encode(
            hashlib.sha512(encoded + struct.pack("<Q", slot)).digest()
        )

    def _mock_register(self, payload: JsonObject) -> TransactionReceipt:
        ledger = self._mock_ledger().read()
        next_slot = ledger.get("nextSlot", 4_200_000)
        if not isinstance(next_slot, int):
            raise ValueError("mock ledger slot is invalid")
        slot = next_slot + 1
        signature = self._mock_signature(payload, slot)
        if not self.dry_run:
            nodes = ledger.get("nodes")
            if not isinstance(nodes, dict):
                raise ValueError("mock ledger node index is invalid")
            nodes[cast(str, payload["nodePubkey"])] = {
                **payload,
                "status": 0,
                "uptimeCredits": 0,
                "slashCount": 0,
                "slot": slot,
                "signature": signature,
            }
            ledger["nextSlot"] = slot
            self._mock_ledger().write(ledger)
        return TransactionReceipt(
            signature=signature,
            slot=slot,
            status="simulated" if self.dry_run else "confirmed",
            node_pubkey=cast(str, payload["nodePubkey"]),
            node_pda=cast(str, payload["nodePda"]),
        )

    def _mock_commit(self, payload: JsonObject) -> TransactionReceipt:
        ledger = self._mock_ledger().read()
        nodes = ledger.get("nodes")
        node_pubkey = cast(str, payload["nodePubkey"])
        if not isinstance(nodes, dict) or node_pubkey not in nodes:
            raise ValueError(f"node is not registered in mock ledger: {node_pubkey}")
        next_slot = ledger.get("nextSlot", 4_200_000)
        if not isinstance(next_slot, int):
            raise ValueError("mock ledger slot is invalid")
        slot = next_slot + 1
        signature = self._mock_signature(payload, slot)
        if not self.dry_run:
            commitments = ledger.get("commitments")
            if not isinstance(commitments, dict):
                raise ValueError("mock ledger commitment index is invalid")
            commitments[cast(str, payload["commitmentPda"])] = {
                **payload,
                "slot": slot,
                "signature": signature,
                "isVerified": False,
            }
            ledger["nextSlot"] = slot
            self._mock_ledger().write(ledger)
        return TransactionReceipt(
            signature=signature,
            slot=slot,
            status="simulated" if self.dry_run else "confirmed",
            node_pubkey=node_pubkey,
            node_pda=cast(str, payload["nodePda"]),
            commitment_pda=cast(str, payload["commitmentPda"]),
        )

    def _load_keypair(self, path: Path | None) -> Keypair:
        if path is None:
            raise ValueError("--keypair is required for a live RPC transaction")
        values = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(values, list)
            or len(values) != 64
            or any(
                not isinstance(value, int) or not 0 <= value <= 255 for value in values
            )
        ):
            raise ValueError("keypair file must contain a JSON array of 64 bytes")
        return Keypair.from_bytes(bytes(values))

    def _rpc(self, method: str, params: list[JsonValue]) -> JsonValue:
        if not self.rpc_url.startswith(("http://", "https://")):
            raise ValueError("live RPC URL must use http:// or https://")
        self._request_id += 1
        body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": self._request_id,
                "method": method,
                "params": params,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            self.rpc_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_seconds
            ) as response:
                decoded = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as exc:
            raise ConnectionError(f"Solana RPC request failed: {exc}") from exc
        if not isinstance(decoded, dict):
            raise ValueError("Solana RPC response must be a JSON object")
        if decoded.get("error") is not None:
            raise RuntimeError(f"Solana RPC {method} failed: {decoded['error']}")
        return cast(JsonValue, decoded.get("result"))

    def _submit_instruction(
        self, instruction: Instruction, keypair: Keypair
    ) -> tuple[str, int, str]:
        blockhash_result = self._rpc(
            "getLatestBlockhash", [{"commitment": CONFIRMED_COMMITMENT}]
        )
        if not isinstance(blockhash_result, dict):
            raise ValueError("getLatestBlockhash result is invalid")
        value = blockhash_result.get("value")
        blockhash = value.get("blockhash") if isinstance(value, dict) else None
        if not isinstance(blockhash, str):
            raise ValueError("getLatestBlockhash did not return a blockhash")
        transaction = Transaction.new_signed_with_payer(
            [instruction], keypair.pubkey(), [keypair], Hash.from_string(blockhash)
        )
        encoded = base64.b64encode(bytes(transaction)).decode("ascii")
        simulation = self._rpc(
            "simulateTransaction",
            [
                encoded,
                {
                    "encoding": "base64",
                    "sigVerify": True,
                    "commitment": CONFIRMED_COMMITMENT,
                },
            ],
        )
        if not isinstance(simulation, dict) or not isinstance(
            simulation.get("value"), dict
        ):
            raise ValueError("simulateTransaction result is invalid")
        simulation_value = cast(dict[str, JsonValue], simulation["value"])
        if simulation_value.get("err") is not None:
            raise RuntimeError(
                f"Solana transaction simulation failed: {simulation_value.get('err')}"
            )
        if self.dry_run:
            signature = str(transaction.signatures[0])
            context = simulation.get("context")
            slot = context.get("slot", 0) if isinstance(context, dict) else 0
            if not isinstance(slot, int):
                raise ValueError("simulateTransaction context slot is invalid")
            return signature, slot, "simulated"

        send_result = self._rpc(
            "sendTransaction",
            [
                encoded,
                {
                    "encoding": "base64",
                    "skipPreflight": False,
                    "preflightCommitment": CONFIRMED_COMMITMENT,
                    "maxRetries": 3,
                },
            ],
        )
        if not isinstance(send_result, str):
            raise ValueError("sendTransaction did not return a signature")
        slot = self._wait_for_confirmation(send_result)
        return send_result, slot, "confirmed"

    def _wait_for_confirmation(self, signature: str) -> int:
        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            result = self._rpc(
                "getSignatureStatuses",
                [[signature], {"searchTransactionHistory": True}],
            )
            if isinstance(result, dict) and isinstance(result.get("value"), list):
                statuses = cast(list[JsonValue], result["value"])
                status = statuses[0] if statuses else None
                if isinstance(status, dict):
                    if status.get("err") is not None:
                        raise RuntimeError(
                            f"Solana transaction failed: {status.get('err')}"
                        )
                    confirmation = status.get("confirmationStatus")
                    slot = status.get("slot")
                    if confirmation in ("confirmed", "finalized") and isinstance(
                        slot, int
                    ):
                        return slot
            time.sleep(0.4)
        raise TimeoutError(
            f"transaction was not confirmed within {self.timeout_seconds}s"
        )

    def _fetch_commitment_account(self, commitment_pda: Pubkey) -> JsonObject:
        result = self._rpc(
            "getAccountInfo",
            [
                str(commitment_pda),
                {"encoding": "base64", "commitment": CONFIRMED_COMMITMENT},
            ],
        )
        if not isinstance(result, dict) or not isinstance(result.get("value"), dict):
            raise ValueError(f"commitment account not found: {commitment_pda}")
        value = cast(dict[str, JsonValue], result["value"])
        if value.get("owner") != str(PROGRAM_ID):
            raise ValueError("commitment account is not owned by the QVET program")
        encoded = value.get("data")
        if (
            not isinstance(encoded, list)
            or not encoded
            or not isinstance(encoded[0], str)
        ):
            raise ValueError("commitment account data is invalid")
        account = decode_corridor_commitment(
            base64.b64decode(encoded[0], validate=True)
        )
        return cast(JsonObject, asdict(account))
