from __future__ import annotations

import base64
import json
import secrets
import sqlite3
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

from solders.compute_budget import set_compute_unit_limit, set_compute_unit_price
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import Message, MessageV0, to_bytes_versioned
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.transaction import Transaction, VersionedTransaction

from qvet_autonomy.api.corridors import CorridorStore
from qvet_autonomy.workflow.reconciliation import SolanaRpcTransport

TOKEN = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
MEMO = Pubkey.from_string("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr")
ATA = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")
OFFER_SECONDS = 120
CHECK_LEASE_SECONDS = 45
MAX_CHECK_ATTEMPTS = 8
MAX_SPONSORED_UNITS = 30_000
MAX_UNIT_PRICE_MICROLAMPORTS = 1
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
    def __init__(self, message: str, *, confirmed: bool = False) -> None:
        super().__init__(message)
        self.confirmed = confirmed


class CheckoutRejected(CheckoutInvalid):
    pass


def associated_token(owner: Pubkey, mint: Pubkey) -> Pubkey:
    return Pubkey.find_program_address([bytes(owner), bytes(TOKEN), bytes(mint)], ATA)[
        0
    ]


def encode_header(value: dict[str, object]) -> str:
    return base64.b64encode(json.dumps(value, separators=(",", ":")).encode()).decode()


def encode_receipt(row: sqlite3.Row, challenge: dict[str, object]) -> str:
    terms = _authorization(challenge)
    extra = _document(terms["extra"])
    versioned = extra.get("profile") == "exact-svm-v0"
    return encode_header(
        {
            "success": True,
            "transaction": str(row["signature"]),
            "network": terms["network"],
            "payer": extra.get("buyer", extra["feePayer"]),
            **({"amount": terms["amount"]} if versioned else {}),
            "extensions": {
                "qvet": {
                    "mode": "local-validator",
                    "feePayer": extra["feePayer"],
                    "finalizedSlot": int(row["finalized_slot"]),
                    **({"memo": extra["memo"]} if versioned else {}),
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
class FeeSponsor:
    key: Keypair = field(repr=False)
    max_fee_lamports: int
    budget_lamports: int
    profile: Literal["legacy", "exact-svm-v0"] = "legacy"

    def __post_init__(self) -> None:
        if (
            type(self.max_fee_lamports) is not int
            or type(self.budget_lamports) is not int
            or not 1 <= self.max_fee_lamports <= 100_000
            or not self.max_fee_lamports <= self.budget_lamports <= 100_000_000
            or self.profile not in ("legacy", "exact-svm-v0")
        ):
            raise ValueError("invalid local sponsor fee policy")


@dataclass(frozen=True, slots=True)
class LocalCheckout:
    rpc: SolanaRpcTransport
    genesis: str
    mint: Pubkey
    merchant: Pubkey
    origin: str
    sponsor: FeeSponsor | None = None

    def __post_init__(self) -> None:
        require_loopback(self.origin)
        Hash.from_string(self.genesis)
        if self.genesis[:32] in PUBLIC_CHAIN_REFERENCES or len(self.genesis) < 32:
            raise ValueError("local checkout requires a non-public pinned genesis hash")
        if self.sponsor is not None and self.sponsor.key.pubkey() == self.merchant:
            raise ValueError("the local sponsor and merchant must be distinct")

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
        *,
        sponsored: bool = False,
    ) -> dict[str, object] | None:
        try:
            payer_key = Pubkey.from_string(payer)
        except ValueError as error:
            raise CheckoutInvalid("invalid buyer public key") from error
        if payer_key == self.merchant or not payer_key.is_on_curve():
            raise CheckoutInvalid(
                "buyer must be a signing key distinct from the merchant"
            )
        sponsor = self.sponsor if sponsored else None
        if sponsored and (sponsor is None or sponsor.key.pubkey() == payer_key):
            raise CheckoutInvalid("configured fee sponsor must differ from the buyer")
        lifetime: dict[str, object] = {}
        policy: dict[str, object] = {}
        if sponsor is not None:
            if self._request("getGenesisHash") != self.genesis:
                raise CheckoutInvalid("validator network does not match the offer")
            block = _document(
                _document(
                    self._request("getLatestBlockhash", {"commitment": "confirmed"})
                ).get("value")
            )
            blockhash = str(Hash.from_string(_text(block.get("blockhash"))))
            height = _height(block.get("lastValidBlockHeight"))
            if height == 0:
                raise CheckoutInvalid("invalid validator blockhash lifetime")
            if sponsor.profile == "exact-svm-v0":
                # A standard client obtains its own blockhash. The offer bounds
                # relay separately, even if that hash remains valid for longer.
                policy = {
                    "profile": sponsor.profile,
                    "buyer": payer,
                    "relayUntilHeight": height,
                }
            else:
                lifetime = {
                    "buyer": payer,
                    "blockhash": blockhash,
                    "lastValidBlockHeight": height,
                }
        fee_payer = payer if sponsor is None else str(sponsor.key.pubkey())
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
                extra = _document(_authorization(saved)["extra"])
                if (
                    _requirement(saved) != self._terms(saved, fee_payer)
                    or ("buyer" in extra) != sponsored
                    or extra.get("buyer", payer) != payer
                    or (
                        sponsor is not None
                        and extra.get("profile", "legacy") != sponsor.profile
                    )
                ):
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
                        "extra": {
                            "feePayer": fee_payer,
                            "memo": f"qvet:{purchase_id}",
                            **lifetime,
                        },
                    }
                ],
            }
            if policy:
                challenge["extensions"] = {
                    "qvet": {
                        "info": {
                            **policy,
                            "releaseId": release_id,
                            "version": version,
                            "artifactSha256": release["artifact_sha256"],
                        }
                    }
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
        extra = _document(terms.get("extra"))
        return {
            **terms,
            "asset": str(self.mint),
            "payTo": str(self.merchant),
            "network": f"solana:{self.genesis[:32]}",
            "extra": {**extra, "feePayer": payer},
        }

    def _book_sponsorship(
        self,
        store: CorridorStore,
        purchase_id: str,
        buyer: str,
        now: int,
        submitted: VersionedTransaction,
        requirement: dict[str, object],
    ) -> tuple[str, str]:
        extra = _document(requirement["extra"])
        sponsor = self.sponsor
        fee_payer = _text(extra["feePayer"])
        if (
            sponsor is None
            or str(sponsor.key.pubkey()) != fee_payer
            or sponsor.profile != extra.get("profile", "legacy")
        ):
            raise CheckoutInvalid("the offer's fee sponsor is not available")
        if self._request("getGenesisHash") != self.genesis:
            raise CheckoutInvalid("validator network does not match the offer")
        height = _relay_height(extra)
        if (
            _height(self._request("getBlockHeight", {"commitment": "confirmed"}))
            > height
        ):
            raise CheckoutInvalid("payment blockhash expired before sponsorship")
        if isinstance(submitted.message, MessageV0) and not self._valid_hash(
            submitted.message
        ):
            raise CheckoutInvalid("client blockhash is not valid on this validator")
        msg = to_bytes_versioned(submitted.message)
        fee = _document(
            self._request(
                "getFeeForMessage",
                base64.b64encode(msg).decode(),
                {"commitment": "confirmed"},
            )
        ).get("value")
        if type(fee) is not int or not 1 <= fee <= sponsor.max_fee_lamports:
            raise CheckoutInvalid(
                "payment exceeds the sponsor fee limit or blockhash expired"
            )
        simulation = _document(
            _document(
                self._request(
                    "simulateTransaction",
                    base64.b64encode(bytes(submitted)).decode(),
                    {
                        "encoding": "base64",
                        "sigVerify": False,
                        "commitment": "confirmed",
                    },
                )
            ).get("value")
        )
        if "err" not in simulation:
            raise CheckoutPending("payment simulation evidence is unavailable")
        if simulation["err"] is not None:
            raise CheckoutInvalid("sponsored payment failed simulation")
        with store.connection:
            store.connection.execute("BEGIN IMMEDIATE")
            total = store.connection.execute(
                """SELECT COALESCE(SUM(reserved_fee), 0) FROM corridor_sponsored_attempts
                   WHERE genesis = ? AND fee_payer = ?""",
                (self.genesis, fee_payer),
            ).fetchone()[0]
            if total + fee > sponsor.budget_lamports:
                raise CheckoutInvalid("local sponsor fee budget exhausted")
            signature = sponsor.key.sign_message(msg)
            encoded = base64.b64encode(
                bytes(
                    VersionedTransaction.populate(
                        submitted.message, [signature, submitted.signatures[1]]
                    )
                )
            ).decode()
            changed = store.connection.execute(
                """UPDATE corridor_purchases SET signature = ?
                   WHERE purchase_id = ? AND buyer = ? AND signature IS NULL AND expires_at > ?""",
                (str(signature), purchase_id, buyer, now),
            ).rowcount
            if not changed:
                raise CheckoutPending(
                    "purchase state changed; retry the same artifact request"
                )
            store.connection.execute(
                """INSERT INTO corridor_sponsored_attempts
                   (purchase_id, genesis, fee_payer, transaction_b64, last_valid_height, reserved_fee)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (purchase_id, self.genesis, fee_payer, encoded, height, fee),
            )
        return str(signature), encoded

    def _valid_hash(self, message: MessageV0) -> bool:
        result = _document(
            self._request(
                "isBlockhashValid",
                str(message.recent_blockhash),
                {"commitment": "confirmed"},
            )
        )
        if type(result.get("value")) is not bool:
            raise CheckoutPending("blockhash validity evidence is unavailable")
        return result["value"] is True

    def purchase(
        self,
        store: CorridorStore,
        buyer: str,
        purchase_id: str,
        header: str | None,
        now: int,
        *,
        lease: str | None = None,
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
        check = store.connection.execute(
            "SELECT state FROM corridor_purchase_checks WHERE purchase_id = ?",
            (purchase_id,),
        ).fetchone()
        if check is not None and check["state"] == "REJECTED":
            raise CheckoutRejected("validator rejected the payment transaction")
        offered = _requirement(challenge)
        payer = _text(_document(offered.get("extra")).get("feePayer"))
        if offered != self._terms(challenge, payer):
            raise CheckoutPending("checkout configuration differs from the saved offer")
        requirement = _authorization(challenge)
        signature = row["signature"]
        encoded: str | None = None
        client_message: MessageV0 | None = None
        extra = _document(requirement["extra"])
        sponsored = "buyer" in extra
        if header is not None:
            try:
                payload = _document(json.loads(_decode(header, cap=16384)))
            except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
                raise CheckoutInvalid("malformed x402 payment payload") from error
            if (
                type(payload.get("x402Version")) is not int
                or payload.get("x402Version") != 2
                or payload.get("resource") != challenge["resource"]
                or payload.get("accepted") != offered
            ):
                raise CheckoutInvalid("payment does not match the immutable offer")
            encoded = _text(_document(payload.get("payload")).get("transaction"))
            if sponsored:
                signed_by_buyer = _sponsored_transaction(
                    encoded, requirement, partial=True
                )
                if isinstance(signed_by_buyer.message, MessageV0):
                    client_message = signed_by_buyer.message
                if signature is None:
                    if now >= int(row["expires_at"]):
                        raise CheckoutInvalid("payment offer expired")
                    signature, encoded = self._book_sponsorship(
                        store, purchase_id, buyer, now, signed_by_buyer, requirement
                    )
                else:
                    attempt = store.connection.execute(
                        """SELECT transaction_b64 FROM corridor_sponsored_attempts
                           WHERE purchase_id = ? AND genesis = ? AND fee_payer = ?""",
                        (purchase_id, self.genesis, payer),
                    ).fetchone()
                    if attempt is None:
                        raise CheckoutPending(
                            "durable sponsored payment is unavailable"
                        )
                    encoded = _text(attempt[0])
                    persisted = _sponsored_transaction(
                        encoded, requirement, partial=False
                    )
                    if (
                        str(persisted.signatures[0]) != signature
                        or persisted.signatures[1] != signed_by_buyer.signatures[1]
                        or persisted.message != signed_by_buyer.message
                    ):
                        raise CheckoutInvalid(
                            "a different transaction is already associated with this purchase"
                        )
                signed = signature
            else:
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
            if (
                sponsored
                and encoded is not None
                and _height(
                    self._request("getBlockHeight", {"commitment": "confirmed"})
                )
                > _relay_height(extra)
            ):
                raise CheckoutPending(
                    "payment blockhash expired; awaiting verified outcome"
                )
            if encoded is not None and (sponsored or now < int(row["expires_at"])):
                # The client's hash can expire during simulation or before a retry.
                if client_message is not None and not self._valid_hash(client_message):
                    raise CheckoutPending(
                        "client blockhash expired; awaiting verified outcome"
                    )
                sent = self._request(
                    "sendTransaction",
                    encoded,
                    {
                        "encoding": "base64",
                        "preflightCommitment": "confirmed",
                        **({"maxRetries": 0} if sponsored else {}),
                    },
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
            raise CheckoutPending(
                "payment has not finalized",
                confirmed=status.get("confirmationStatus") == "confirmed"
                and "err" in status
                and status["err"] is None,
            )
        if status["err"] is not None:
            raise CheckoutRejected("validator rejected the payment transaction")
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
        metadata = _document(evidence.get("meta"))
        if (
            evidence.get("slot") != slot
            or "err" not in metadata
            or metadata["err"] is not None
            or not isinstance(transaction, list)
            or len(transaction) != 2
            or transaction[1] != "base64"
            or _checked_transaction(_text(transaction[0]), requirement) != signature
        ):
            raise CheckoutInvalid(
                "finalized transaction does not satisfy the saved offer"
            )
        _verify_token_deltas(_text(transaction[0]), requirement, metadata)
        if extra.get("profile") == "exact-svm-v0":
            saved = store.connection.execute(
                """SELECT transaction_b64, reserved_fee, last_valid_height
                   FROM corridor_sponsored_attempts
                   WHERE purchase_id = ? AND genesis = ? AND fee_payer = ?""",
                (purchase_id, self.genesis, payer),
            ).fetchone()
            if (
                saved is None
                or saved["transaction_b64"] != transaction[0]
                or saved["last_valid_height"] != _relay_height(extra)
                or type(metadata.get("fee")) is not int
                or saved["reserved_fee"] != metadata["fee"]
            ):
                raise CheckoutInvalid(
                    "finalized payment differs from the sponsor reservation"
                )
        try:
            with store.connection:
                updated = store.connection.execute(
                    """UPDATE corridor_purchases SET finalized_slot = ?
                       WHERE purchase_id = ? AND buyer = ? AND signature = ? AND finalized_slot IS NULL
                       AND (? IS NULL OR EXISTS (
                           SELECT 1 FROM corridor_purchase_checks AS c
                           WHERE c.purchase_id = corridor_purchases.purchase_id AND c.lease_token = ?
                       ))""",
                    (slot, purchase_id, buyer, signature, lease, lease),
                ).rowcount
                if updated:
                    store.connection.execute(
                        """INSERT INTO corridor_purchase_checks(purchase_id, state, verified_at)
                           VALUES (?, 'FINALIZED', ?)
                           ON CONFLICT(purchase_id) DO UPDATE SET state = 'FINALIZED',
                              verified_at = excluded.verified_at, lease_token = NULL, lease_until = NULL""",
                        (purchase_id, now),
                    )
        except sqlite3.IntegrityError as error:
            raise CheckoutInvalid(
                "transaction already fulfilled a different purchase"
            ) from error
        current = store.connection.execute(
            "SELECT * FROM corridor_purchases WHERE purchase_id = ? AND buyer = ?",
            (purchase_id, buyer),
        ).fetchone()
        if current is None or current["finalized_slot"] is None:
            raise CheckoutPending("payment verification lease changed")
        return current, challenge

    def reconcile_batch(
        self, store: CorridorStore, *, now: int, limit: int = 10
    ) -> dict[str, int]:
        if not 1 <= limit <= 50:
            raise ValueError("purchase reconciliation limit must be between 1 and 50")
        summary = {"finalized": 0, "pending": 0, "rejected": 0, "review": 0}
        for _ in range(limit):
            lease = secrets.token_hex(16)
            with store.connection:
                store.connection.execute("BEGIN IMMEDIATE")
                row = store.connection.execute(
                    """SELECT p.purchase_id, p.buyer, COALESCE(c.attempts, 0) AS attempts
                       FROM corridor_purchases AS p
                       LEFT JOIN corridor_purchase_checks AS c USING (purchase_id)
                       WHERE p.signature IS NOT NULL AND p.finalized_slot IS NULL
                         AND COALESCE(c.state, 'PENDING') IN ('PENDING', 'CONFIRMED')
                         AND COALESCE(c.next_check_at, 0) <= ?
                         AND COALESCE(c.lease_until, 0) <= ?
                       ORDER BY COALESCE(c.next_check_at, 0), p.purchase_id LIMIT 1""",
                    (now, now),
                ).fetchone()
                if row is None:
                    break
                purchase_id, buyer, attempts = (
                    str(row["purchase_id"]),
                    str(row["buyer"]),
                    int(row["attempts"]),
                )
                store.connection.execute(
                    """INSERT INTO corridor_purchase_checks(purchase_id, state, lease_token, lease_until)
                       VALUES (?, 'PENDING', ?, ?)
                       ON CONFLICT(purchase_id) DO UPDATE SET lease_token = excluded.lease_token,
                           lease_until = excluded.lease_until""",
                    (purchase_id, lease, now + CHECK_LEASE_SECONDS),
                )
            confirmed = False
            try:
                result = self.purchase(
                    store, buyer, purchase_id, None, now, lease=lease
                )
                if result is not None and result[0]["finalized_slot"] is not None:
                    summary["finalized"] += 1
                    continue
                state = "REVIEW"
            except CheckoutRejected:
                state = "REJECTED"
            except CheckoutInvalid:
                state = "REVIEW"
            except CheckoutPending as error:
                confirmed = error.confirmed
                state = "REVIEW" if attempts + 1 >= MAX_CHECK_ATTEMPTS else "PENDING"
            with store.connection:
                changed = store.connection.execute(
                    """UPDATE corridor_purchase_checks
                       SET state = CASE WHEN ? = 'PENDING' AND (state = 'CONFIRMED' OR ?) THEN 'CONFIRMED' ELSE ? END,
                           confirmed_at = COALESCE(confirmed_at, ?),
                           attempts = attempts + 1, next_check_at = ?,
                           lease_token = NULL, lease_until = NULL
                       WHERE purchase_id = ? AND lease_token = ?""",
                    (
                        state,
                        confirmed,
                        state,
                        now if confirmed else None,
                        now + min(120, 2**attempts),
                        purchase_id,
                        lease,
                    ),
                ).rowcount
            if changed:
                summary[state.lower()] += 1
        return summary


def _requirement(challenge: dict[str, object]) -> dict[str, object]:
    accepts = challenge.get("accepts")
    if not isinstance(accepts, list) or len(accepts) != 1:
        raise CheckoutInvalid("invalid saved payment requirement")
    return _document(accepts[0])


def _authorization(challenge: dict[str, object]) -> dict[str, object]:
    """Apply the seller's saved policy, never extensions from a payment payload."""
    terms = _requirement(challenge)
    if "extensions" not in challenge:
        return terms
    qvet = _document(_document(challenge["extensions"]).get("qvet"))
    info = _document(qvet.get("info"))
    extra = _document(terms.get("extra"))
    if info.get("profile") != "exact-svm-v0" or set(extra) != {"feePayer", "memo"}:
        raise CheckoutInvalid("invalid saved sponsor policy")
    return {
        **terms,
        "extra": {
            **extra,
            "profile": info["profile"],
            "buyer": _text(info.get("buyer")),
            "relayUntilHeight": _height(info.get("relayUntilHeight")),
        },
    }


def _relay_height(extra: dict[str, object]) -> int:
    return _height(extra.get("relayUntilHeight", extra.get("lastValidBlockHeight")))


def _height(value: object) -> int:
    if type(value) is not int or not 0 <= value < 2**63:
        raise CheckoutInvalid("invalid validator block height")
    return value


def _expected_v0(
    submitted: MessageV0, sponsor: Pubkey, transfer: Instruction, memo: Instruction
) -> MessageV0:
    # Recompile the entire message to enforce the signer and writable sets,
    # instruction order, program IDs, account indices and absence of lookups.
    if len(submitted.instructions) != 4:
        raise CheckoutInvalid("expected compute limit, price, transfer and memo")
    limit, price = (bytes(ix.data) for ix in submitted.instructions[:2])
    units = int.from_bytes(limit[1:], "little")
    micro_lamports = int.from_bytes(price[1:], "little")
    if (
        len(limit) != 5
        or len(price) != 9
        or not 1 <= units <= MAX_SPONSORED_UNITS
        or micro_lamports > MAX_UNIT_PRICE_MICROLAMPORTS
    ):
        raise CheckoutInvalid("payment exceeds the sponsor compute budget")
    return MessageV0.try_compile(
        sponsor,
        [
            set_compute_unit_limit(units),
            set_compute_unit_price(micro_lamports),
            transfer,
            memo,
        ],
        [],
        submitted.recent_blockhash,
    )


def _sponsored_transaction(
    encoded: str,
    requirement: dict[str, object],
    *,
    partial: bool,
) -> VersionedTransaction:
    raw = _decode(encoded, cap=1644)
    extra = _document(requirement["extra"])
    buyer, sponsor, mint, merchant = map(
        Pubkey.from_string,
        (
            _text(extra["buyer"]),
            _text(extra["feePayer"]),
            _text(requirement["asset"]),
            _text(requirement["payTo"]),
        ),
    )
    transfer = Instruction(
        TOKEN,
        b"\x0c" + int(_text(requirement["amount"])).to_bytes(8, "little") + b"\x06",
        [
            AccountMeta(associated_token(buyer, mint), False, True),
            AccountMeta(mint, False, False),
            AccountMeta(associated_token(merchant, mint), False, True),
            AccountMeta(buyer, True, False),
        ],
    )
    memo = Instruction(MEMO, _text(extra["memo"]).encode(), [])
    try:
        transaction = VersionedTransaction.from_bytes(raw)
        transaction.sanitize()
    except Exception as error:
        raise CheckoutInvalid("invalid sponsored Solana transaction") from error
    message: Message | MessageV0
    if extra.get("profile") == "exact-svm-v0":
        if not isinstance(transaction.message, MessageV0):
            raise CheckoutInvalid("expected a version-0 sponsored payment")
        message = _expected_v0(transaction.message, sponsor, transfer, memo)
    else:
        message = Message.new_with_blockhash(
            [transfer, memo], sponsor, Hash.from_string(_text(extra["blockhash"]))
        )
    if (
        bytes(transaction) != raw
        or transaction.message != message
        or len(transaction.signatures) != 2
    ):
        raise CheckoutInvalid("sponsored transaction does not match the saved payment")
    sponsor_sig, buyer_sig = transaction.signatures
    signing_bytes = to_bytes_versioned(message)
    if not buyer_sig.verify(buyer, signing_bytes) or not (
        sponsor_sig == Signature.default()
        if partial
        else sponsor_sig.verify(sponsor, signing_bytes)
    ):
        raise CheckoutInvalid("invalid sponsored payment signatures")
    return transaction


def _checked_transaction(encoded: str, requirement: dict[str, object]) -> str:
    raw = _decode(encoded, cap=1644)
    extra = _document(requirement.get("extra"))
    if "buyer" in extra:
        return str(
            _sponsored_transaction(encoded, requirement, partial=False).signatures[0]
        )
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


def _verify_token_deltas(
    encoded: str,
    requirement: dict[str, object],
    metadata: dict[str, object],
) -> None:
    message = VersionedTransaction.from_bytes(_decode(encoded, cap=1644)).message
    transfer = next(
        instruction
        for instruction in message.instructions
        if message.account_keys[instruction.program_id_index] == TOKEN
    )
    source, _, destination, _ = transfer.accounts
    mint = _text(requirement["asset"])
    extra = _document(requirement["extra"])
    payer = _text(extra.get("buyer", extra["feePayer"]))
    merchant = _text(requirement["payTo"])
    amount = int(_text(requirement["amount"]))
    pre, post = metadata.get("preTokenBalances"), metadata.get("postTokenBalances")
    for index, owner, expected in (
        (source, payer, -amount),
        (destination, merchant, amount),
    ):
        if (
            _payment_balance(post, index, owner, mint)
            - _payment_balance(pre, index, owner, mint)
            != expected
        ):
            raise CheckoutInvalid(
                "finalized token balance deltas do not match the saved payment"
            )


def _payment_balance(entries: object, index: int, owner: str, mint: str) -> int:
    if not isinstance(entries, list):
        raise CheckoutPending("validator has not supplied transaction token balances")
    records = [_document(entry) for entry in entries]
    matches = [
        entry
        for entry in records
        if type(entry.get("accountIndex")) is int and entry["accountIndex"] == index
    ]
    if len(matches) != 1:
        raise CheckoutInvalid(
            "finalized transaction has ambiguous token balance evidence"
        )
    record = matches[0]
    value = _document(record.get("uiTokenAmount"))
    amount = _text(value.get("amount"))
    if (
        record.get("mint") != mint
        or record.get("owner") not in (None, owner)
        or record.get("programId") not in (None, str(TOKEN))
        or type(value.get("decimals")) is not int
        or value["decimals"] != 6
        or len(amount) > 20
        or not amount.isascii()
        or not amount.isdecimal()
        or int(amount) > 2**64 - 1
    ):
        raise CheckoutInvalid("invalid finalized SPL token balance")
    return int(amount)
