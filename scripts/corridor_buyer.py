"""Select a prequoted local corridor and verify delivery independently of checkout."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

from scripts.corridor_consumer import CorridorFreshness, inspect_landmarks

Bounds = tuple[float, float, float, float]


@dataclass(slots=True)
class NewestPoint:
    """Track the newest qualifying time without collecting any coordinates."""

    seen_ns: int | None = None

    def __call__(self, _lon: float, _lat: float, properties: dict[str, object]) -> None:
        self.seen_ns = max(self.seen_ns or 0, int(str(properties["last_seen_ns"])))


@dataclass(frozen=True, slots=True)
class Listing:
    """Publisher summary for a named region. No source sessions or coordinates of returns."""

    release_id: str
    version: int
    bounds: Bounds
    newest_in_bounds_ns: int | None
    price_atomic: int
    artifact_sha256: str


@dataclass(frozen=True, slots=True)
class CorridorRequest:
    release_id: str
    bounds: Bounds
    as_of_ns: int
    max_age_ns: int
    price_atomic: int

    def __post_init__(self) -> None:
        west, south, east, north = self.bounds
        if (
            not isinstance(self.release_id, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", self.release_id)
            or not all(type(v) in (float, int) for v in self.bounds)
            or not (
                -180 <= west <= 180
                and -180 <= east <= 180
                and -90 <= south <= north <= 90
            )
            or type(self.as_of_ns) is not int
            or not 0 <= self.as_of_ns < 2**63
            or type(self.max_age_ns) is not int
            or not 0 <= self.max_age_ns < 2**63
            or type(self.price_atomic) is not int
            or not 1 <= self.price_atomic <= 10**12
        ):
            raise ValueError("invalid corridor request")

    def select(self, listings: Iterable[Listing]) -> Listing | None:
        """Prefer the newest in-region observation, then the higher version."""
        versions: dict[int, Listing] = {}
        selected = None
        best = (-1, 0)
        for item in listings:
            if item.release_id != self.release_id or item.bounds != self.bounds:
                continue
            seen = item.newest_in_bounds_ns
            if (
                type(item.version) is not int
                or not 1 <= item.version < 2**31
                or type(item.price_atomic) is not int
                or not 1 <= item.price_atomic <= 10**12
                or not isinstance(item.artifact_sha256, str)
                or not re.fullmatch("[0-9a-f]{64}", item.artifact_sha256)
                or (
                    seen is not None
                    and (type(seen) is not int or not 0 <= seen <= self.as_of_ns)
                )
            ):
                raise ValueError("invalid corridor listing")
            if versions.setdefault(item.version, item) != item:
                raise ValueError("conflicting commitments for a release version")
            if seen is None or item.price_atomic != self.price_atomic:
                continue
            if self.as_of_ns - seen <= self.max_age_ns and (seen, item.version) > best:
                best, selected = (seen, item.version), item
        return selected

    def approve(
        self,
        listing: Listing,
        challenge: object,
        *,
        origin: str,
        payer: str,
        legacy_control: bool = False,
    ) -> str:
        """Pin the resource before handing the approved challenge to the payment client."""
        parsed = urlsplit(origin)
        if (
            parsed.scheme != "http"
            or parsed.hostname != "127.0.0.1"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or self.select([listing]) is None
            or not isinstance(challenge, dict)
            or type(challenge.get("x402Version")) is not int
            or challenge.get("x402Version") != 2
        ):
            raise ValueError("invalid purchase origin, listing or challenge")
        resource, terms = challenge.get("resource"), challenge.get("accepts")
        if (
            not isinstance(resource, dict)
            or resource.get("mimeType") != "application/geo+json"
            or not isinstance(terms, list)
            or len(terms) != 1
            or not isinstance(terms[0], dict)
            or terms[0].get("amount") != str(self.price_atomic)
        ):
            raise ValueError("unexpected product or price")
        extra = terms[0].get("extra")
        if not isinstance(extra, dict):
            raise TypeError("missing payment terms")
        memo = extra.get("memo")
        if not isinstance(memo, str) or not re.fullmatch("qvet:[a-f0-9]{32}", memo):
            raise ValueError("invalid purchase memo")
        url = f"{origin}/api/autonomy/v1/corridor-purchases/{memo[5:]}/artifact"
        if resource.get("url") != url:
            raise ValueError("unexpected purchase URL")
        match challenge.get("extensions"):
            case {"qvet": {"info": dict(info)}, **other} if not legacy_control:
                if (
                    other
                    or info.get("profile") != "exact-svm-v0"
                    or type(info.get("relayUntilHeight")) is not int
                    or not 0 < info["relayUntilHeight"] < 2**63
                    or info.get("buyer") != payer
                    or info.get("releaseId") != listing.release_id
                    or type(info.get("version")) is not int
                    or info.get("version") != listing.version
                    or info.get("artifactSha256") != listing.artifact_sha256
                    or set(extra) != {"feePayer", "memo"}
                ):
                    raise ValueError("unexpected release commitment or buyer")
            case None if legacy_control and "extensions" not in challenge:
                # The original local profile only carried a human-readable commitment.
                expected = f"Corridor {listing.release_id} version {listing.version}, SHA-256 {listing.artifact_sha256}"
                if (
                    resource.get("description") != expected
                    or extra.get("buyer") != payer
                ):
                    raise ValueError("unexpected legacy release commitment or buyer")
            case _:
                raise ValueError("unexpected payment extension")
        return url

    def consume(
        self, listing: Listing, manifest: object, artifact: bytes, *, received_ns: int
    ) -> CorridorFreshness:
        if (
            type(received_ns) is not int
            or received_ns < self.as_of_ns
            or self.select([listing]) is None
            or not isinstance(manifest, dict)
            or manifest.get("source") != "fixture"
            or manifest.get("policy") != "local_test"
            or type(manifest.get("price_atomic")) is not int
            or manifest.get("price_atomic") != self.price_atomic
            or manifest.get("artifact_sha256") != listing.artifact_sha256
        ):
            raise ValueError("delivery differs from the approved product")
        newest = NewestPoint()
        result = inspect_landmarks(
            manifest,
            artifact,
            listing.release_id,
            listing.version,
            self.bounds,
            as_of_ns=received_ns,
            max_age_ns=self.max_age_ns,
            on_fresh_point=newest,
        )
        if not result.fresh:
            raise ValueError("no fresh landmarks in the requested region")
        if newest.seen_ns != listing.newest_in_bounds_ns:
            raise ValueError("newest landmark differs from the publisher summary")
        return result
