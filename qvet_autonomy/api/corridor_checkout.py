from __future__ import annotations

import base64
import json
import secrets
import sqlite3
from dataclasses import dataclass
from urllib.parse import urlsplit

from solders.hash import Hash
from solders.pubkey import Pubkey
from solders.transaction import Transaction

from qvet_autonomy.api.corridors import CorridorStore
from qvet_autonomy.workflow.reconciliation import SolanaRpcTransport

TOKEN = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
MEMO = Pubkey.from_string("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr")
ATA = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")
OFFER_SECONDS = 120
PUBLIC_CHAIN_REFERENCES = frozenset(
    {
        "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",
        "EtWTRABZaYq6iMfeYKouRu166VU2xqa1",
        "4uhcVJyU9pJkvQyS88uRDiswHXSCkY3z",
    }
)


class CheckoutInvalid(ValueError):
    pass


class CheckoutPending(RuntimeError):
    pass


def associated_token(owner: Pubkey, mint: Pubkey) -> Pubkey:
    return Pubkey.find_program_address([bytes(owner), bytes(TOKEN), bytes(mint)], ATA)[
        0
    ]


def encode_header(value: dict[str, object]) -> str:
    return base64.b64encode(json.dumps(value, separators=(",", ":")).encode()).decode()


def encode_receipt(row: sqlite3.Row, challenge: dict[str, object]) -> str:
    terms = _requirement(challenge)
    return encode_header(
        {
            "success": True,
            "transaction": str(row["signature"]),
            "network": terms["network"],
            "payer": _document(terms["extra"])["feePayer"],
            "extensions": {
                "qvet": {
                    "mode": "local-validator",
                    "finalizedSlot": int(row["finalized_slot"]),
                }
            },
        }
    )


def _document(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise CheckoutInvalid("invalid payment response")
    return value


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise CheckoutInvalid("invalid payment field")
    return value


def _decode(value: str, *, cap: int) -> bytes:
    if len(value) > cap:
        raise CheckoutInvalid("payment field exceeds its size limit")
    try:
        return base64.b64decode(value, validate=True)
    except ValueError as error:
        raise CheckoutInvalid("invalid payment encoding") from error


def require_loopback(url: str) -> None:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("local checkout requires a literal loopback HTTP origin")


@dataclass(frozen=True, slots=True)
class LocalCheckout:
    rpc: SolanaRpcTransport
    genesis: str
    mint: Pubkey
    merchant: Pubkey
    origin: str

    def __post_init__(self) -> None:
        require_loopback(self.origin)
        Hash.from_string(self.genesis)
        if self.genesis[:32] in PUBLIC_CHAIN_REFERENCES or len(self.genesis) < 32:
            raise ValueError("local checkout requires a non-public pinned genesis hash")

    def _request(self, method: str, *params: object) -> object:
        try:
            return self.rpc.request(method, params)
        except (OSError, RuntimeError) as error:
            raise CheckoutPending(
                "validator evidence is temporarily unavailable"
            ) from error

    def offer(
        self,
        store: CorridorStore,
        buyer: str,
        release_id: str,
        version: int,
        payer: str,
        now: int,
    ) -> dict[str, object] | None:
        try:
            payer_key = Pubkey.from_string(payer)
        except ValueError as error:
            raise CheckoutInvalid("invalid buyer public key") from error
        if payer_key == self.merchant or not payer_key.is_on_curve():
            raise CheckoutInvalid(
                "buyer must be a signing key distinct from the merchant"
            )
        with store.connection:
            store.connection.execute("BEGIN IMMEDIATE")
            release = store.connection.execute(
                """SELECT artifact_sha256, price_atomic FROM corridor_releases
                   WHERE release_id = ? AND version = ? AND policy = 'local_test'
                   AND withdrawn = 0 AND owner <> ?""",
                (release_id, version, buyer),
            ).fetchone()
            if release is None:
                return None
            existing = store.connection.execute(
                """SELECT requirements_json, expires_at, signature FROM corridor_purchases
                   WHERE buyer = ? AND release_id = ? AND version = ?""",
                (buyer, release_id, version),
            ).fetchone()
            if existing is not None and (
                existing["signature"] is not None or now < existing["expires_at"]
            ):
                saved = _document(json.loads(str(existing[0])))
                if _requirement(saved) != self._terms(saved, payer):
                    raise CheckoutInvalid("purchase terms are already pinned")
                return saved
            purchase_id = secrets.token_hex(16)
            challenge: dict[str, object] = {
                "x402Version": 2,
                "error": "Payment required",
                "resource": {
                    "url": f"{self.origin.rstrip('/')}/api/autonomy/v1/corridor-purchases/{purchase_id}/artifact",
                    "description": f"Corridor {release_id} version {version}, SHA-256 {release['artifact_sha256']}",
                    "mimeType": "application/geo+json",
                },
                "accepts": [
                    {
                        "scheme": "exact",
                        "network": f"solana:{self.genesis[:32]}",
                        "amount": str(release["price_atomic"]),
                        "asset": str(self.mint),
                        "payTo": str(self.merchant),
                        "maxTimeoutSeconds": OFFER_SECONDS,
                        "extra": {"feePayer": payer, "memo": f"qvet:{purchase_id}"},
                    }
                ],
            }
            store.connection.execute(
                """INSERT INTO corridor_purchases
                   (purchase_id, buyer, release_id, version, requirements_json, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (buyer, release_id, version) DO UPDATE SET
                      purchase_id = excluded.purchase_id, requirements_json = excluded.requirements_json,
                      expires_at = excluded.expires_at""",
                (
                    purchase_id,
                    buyer,
                    release_id,
                    version,
                    json.dumps(challenge, sort_keys=True),
                    now + OFFER_SECONDS,
                ),
            )
            return challenge

    def _terms(self, challenge: dict[str, object], payer: str) -> dict[str, object]:
        terms = _requirement(challenge)
        memo = _document(terms.get("extra")).get("memo")
        return {
            **terms,
            "asset": str(self.mint),
            "payTo": str(self.merchant),
            "network": f"solana:{self.genesis[:32]}",
            "extra": {"feePayer": payer, "memo": memo},
        }

    def purchase(
        self,
        store: CorridorStore,
        buyer: str,
        purchase_id: str,
        header: str | None,
        now: int,
    ) -> tuple[sqlite3.Row, dict[str, object]] | None:
        row = store.connection.execute(
            """SELECT * FROM corridor_purchases WHERE purchase_id = ? AND buyer = ?""",
            (purchase_id, buyer),
        ).fetchone()
        if row is None:
            return None
        challenge = _document(json.loads(str(row["requirements_json"])))
        if row["finalized_slot"] is not None:
            return row, challenge
        requirement = _requirement(challenge)
        payer = _text(_document(requirement.get("extra")).get("feePayer"))
        if requirement != self._terms(challenge, payer):
            raise CheckoutPending("checkout configuration differs from the saved offer")
        signature = row["signature"]
        encoded: str | None = None
        if header is not None:
            try:
                payload = _document(json.loads(_decode(header, cap=16384)))
            except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
                raise CheckoutInvalid("malformed x402 payment payload") from error
            if (
                payload.get("x402Version") != 2
                or payload.get("resource") != challenge["resource"]
                or payload.get("accepted") != requirement
            ):
                raise CheckoutInvalid("payment does not match the immutable offer")
            encoded = _text(_document(payload.get("payload")).get("transaction"))
            signed = _checked_transaction(encoded, requirement)
            if signature is not None and signature != signed:
                raise CheckoutInvalid(
                    "a different transaction is already associated with this purchase"
                )
            if signature is None:
                if now >= int(row["expires_at"]):
                    raise CheckoutInvalid("payment offer expired")
                if self._request("getGenesisHash") != self.genesis:
                    raise CheckoutInvalid("validator network does not match the offer")
                with store.connection:
                    changed = store.connection.execute(
                        """UPDATE corridor_purchases SET signature = ?
                           WHERE purchase_id = ? AND buyer = ? AND signature IS NULL AND expires_at > ?""",
                        (signed, purchase_id, buyer, now),
                    ).rowcount
                if not changed:
                    raise CheckoutPending(
                        "purchase state changed; retry the same artifact request"
                    )
                signature = signed
        if signature is None:
            if now >= int(row["expires_at"]):
                raise CheckoutInvalid("payment offer expired")
            return row, challenge
        if self._request("getGenesisHash") != self.genesis:
            raise CheckoutInvalid("validator network does not match the offer")
        statuses = _document(
            self._request(
                "getSignatureStatuses", [signature], {"searchTransactionHistory": True}
            )
        ).get("value")
        if not isinstance(statuses, list) or len(statuses) != 1:
            raise CheckoutPending("invalid validator signature evidence")
        if statuses[0] is None:
            if encoded is not None and now < int(row["expires_at"]):
                sent = self._request(
                    "sendTransaction",
                    encoded,
                    {"encoding": "base64", "preflightCommitment": "confirmed"},
                )
                if sent != signature:
                    raise CheckoutPending(
                        "submission did not return the intended signature"
                    )
            raise CheckoutPending("payment has not finalized")
        status = _document(statuses[0])
        slot = status.get("slot")
        if (
            status.get("confirmationStatus") != "finalized"
            or "err" not in status
            or type(slot) is not int
            or slot < 0
        ):
            raise CheckoutPending("payment has not finalized")
        if status["err"] is not None:
            raise CheckoutInvalid("validator rejected the payment transaction")
        result = self._request(
            "getTransaction",
            signature,
            {
                "encoding": "base64",
                "commitment": "finalized",
                "maxSupportedTransactionVersion": 0,
            },
        )
        if result is None:
            raise CheckoutPending("finalized transaction is not yet available")
        evidence = _document(result)
        transaction = evidence.get("transaction")
        if (
            evidence.get("slot") != slot
            or "err" not in _document(evidence.get("meta"))
            or _document(evidence.get("meta"))["err"] is not None
            or not isinstance(transaction, list)
            or len(transaction) != 2
            or transaction[1] != "base64"
            or _checked_transaction(_text(transaction[0]), requirement) != signature
        ):
            raise CheckoutInvalid(
                "finalized transaction does not satisfy the saved offer"
            )
        try:
            with store.connection:
                store.connection.execute(
                    """UPDATE corridor_purchases SET finalized_slot = ?
                       WHERE purchase_id = ? AND buyer = ? AND signature = ? AND finalized_slot IS NULL""",
                    (slot, purchase_id, buyer, signature),
                )
        except sqlite3.IntegrityError as error:
            raise CheckoutInvalid(
                "transaction already fulfilled a different purchase"
            ) from error
        return store.connection.execute(
            "SELECT * FROM corridor_purchases WHERE purchase_id = ? AND buyer = ?",
            (purchase_id, buyer),
        ).fetchone(), challenge


def _requirement(challenge: dict[str, object]) -> dict[str, object]:
    accepts = challenge.get("accepts")
    if not isinstance(accepts, list) or len(accepts) != 1:
        raise CheckoutInvalid("invalid saved payment requirement")
    return _document(accepts[0])


def _checked_transaction(encoded: str, requirement: dict[str, object]) -> str:
    raw = _decode(encoded, cap=1644)
    extra = _document(requirement.get("extra"))
    payer, mint, merchant = (
        Pubkey.from_string(_text(value))
        for value in (
            extra.get("feePayer"),
            requirement.get("asset"),
            requirement.get("payTo"),
        )
    )
    try:
        transaction = Transaction.from_bytes(raw)
        transaction.sanitize()
        transaction.verify()
    except Exception as error:
        raise CheckoutInvalid("invalid signed legacy Solana transaction") from error
    message = transaction.message
    keys = message.account_keys
    if (
        bytes(transaction) != raw
        or keys[0] != payer
        or message.header.num_required_signatures != 1
        or len(message.instructions) != 2
    ):
        raise CheckoutInvalid(
            "transaction must contain one buyer signature, transfer and memo"
        )
    expected_accounts = (
        associated_token(payer, mint),
        mint,
        associated_token(merchant, mint),
        payer,
    )
    if expected_accounts[0] == expected_accounts[2]:
        raise CheckoutInvalid("payment source and destination must differ")
    expected_data = (
        b"\x0c" + int(_text(requirement.get("amount"))).to_bytes(8, "little") + b"\x06"
    )
    verified: set[Pubkey] = set()
    for instruction in message.instructions:
        program = keys[instruction.program_id_index]
        is_transfer = (
            program == TOKEN
            and bytes(instruction.data) == expected_data
            and tuple(keys[i] for i in instruction.accounts) == expected_accounts
        )
        is_memo = (
            program == MEMO
            and not instruction.accounts
            and bytes(instruction.data) == _text(extra.get("memo")).encode()
        )
        if not (is_transfer or is_memo):
            raise CheckoutInvalid(
                "transaction instructions do not match the saved payment"
            )
        verified.add(program)
    if verified != {TOKEN, MEMO}:
        raise CheckoutInvalid("transaction is missing the expected transfer or memo")
    return str(transaction.signatures[0])
