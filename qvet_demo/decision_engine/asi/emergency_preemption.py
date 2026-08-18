"""Signed municipal priority tokens and decentralized route preemption state."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace

from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.signature import Signature


@dataclass(frozen=True, slots=True)
class EmergencyPriorityToken:
    vehicle_id: str
    route: tuple[str, ...]
    issued_at_us: int
    expires_at_us: int
    nonce: str
    issuer_public_key: str
    signature: str

    def signing_bytes(self) -> bytes:
        payload = {
            "expiresAtUs": self.expires_at_us,
            "issuedAtUs": self.issued_at_us,
            "issuerPublicKey": self.issuer_public_key,
            "nonce": self.nonce,
            "route": list(self.route),
            "vehicleId": self.vehicle_id,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )

    def with_route(self, route: tuple[str, ...]) -> EmergencyPriorityToken:
        return replace(self, route=route)


class PriorityTokenAuthority:
    def __init__(self, keypair: Keypair) -> None:
        self._keypair = keypair

    @classmethod
    def from_seed(cls, seed: bytes) -> PriorityTokenAuthority:
        return cls(Keypair.from_seed(hashlib.sha256(seed).digest()))

    @property
    def public_key(self) -> str:
        return str(self._keypair.pubkey())

    def issue(
        self,
        *,
        vehicle_id: str,
        route: tuple[str, ...],
        issued_at_us: int,
        expires_at_us: int,
    ) -> EmergencyPriorityToken:
        if not vehicle_id or not route or len(set(route)) != len(route):
            raise ValueError("vehicle identity and route must be valid")
        if expires_at_us <= issued_at_us:
            raise ValueError("priority token expiry must follow issuance")
        nonce = hashlib.sha256(
            f"{vehicle_id}:{issued_at_us}:{','.join(route)}".encode()
        ).hexdigest()[:24]
        unsigned = EmergencyPriorityToken(
            vehicle_id,
            route,
            issued_at_us,
            expires_at_us,
            nonce,
            self.public_key,
            "",
        )
        return replace(
            unsigned,
            signature=str(self._keypair.sign_message(unsigned.signing_bytes())),
        )


@dataclass(frozen=True, slots=True)
class PreemptionState:
    active: bool
    vehicle_id: str | None
    active_node: str | None
    remaining_route: tuple[str, ...]
    standard_coordination_restored: bool


class EmergencyPreemptionCoordinator:
    def __init__(self, *, trusted_authorities: tuple[str, ...]) -> None:
        if not trusted_authorities:
            raise ValueError("at least one trusted authority is required")
        self._trusted = frozenset(trusted_authorities)
        self._consumed_nonces: set[str] = set()
        self._token: EmergencyPriorityToken | None = None
        self._route_index = 0

    def activate(
        self, token: EmergencyPriorityToken, *, now_us: int
    ) -> PreemptionState:
        if token.issuer_public_key not in self._trusted:
            raise ValueError("priority token issuer is not trusted")
        try:
            valid = Signature.from_string(token.signature).verify(
                Pubkey.from_string(token.issuer_public_key), token.signing_bytes()
            )
        except ValueError as exc:
            raise ValueError("priority token signature is invalid") from exc
        if not valid:
            raise ValueError("priority token signature is invalid")
        if not token.issued_at_us <= now_us <= token.expires_at_us:
            raise ValueError("priority token is outside its validity interval")
        if token.nonce in self._consumed_nonces:
            raise ValueError("priority token replay detected")
        self._consumed_nonces.add(token.nonce)
        self._token = token
        self._route_index = 0
        return self.state()

    def advance(self, cleared_node_id: str) -> PreemptionState:
        if self._token is None:
            raise RuntimeError("no emergency route is active")
        expected = self._token.route[self._route_index]
        if cleared_node_id != expected:
            raise ValueError(f"expected clearance from {expected}")
        self._route_index += 1
        if self._route_index >= len(self._token.route):
            self._token = None
            self._route_index = 0
        return self.state()

    def state(self) -> PreemptionState:
        if self._token is None:
            return PreemptionState(False, None, None, (), True)
        remaining = self._token.route[self._route_index :]
        return PreemptionState(
            True,
            self._token.vehicle_id,
            remaining[0],
            remaining,
            False,
        )
