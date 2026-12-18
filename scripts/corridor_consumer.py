"""Retrieve a pinned corridor release and count verified landmarks in a WGS84 box."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from qvet_autonomy.contracts import MAX_CORRIDOR_ARTIFACT_BYTES


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError("expected a JSON object")
    return value


def count_landmarks(
    manifest: object,
    artifact: bytes,
    release_id: str,
    version: int,
    bounds: Sequence[float],
) -> int:
    return inspect_landmarks(manifest, artifact, release_id, version, bounds).landmarks


@dataclass(frozen=True, slots=True)
class CorridorFreshness:
    landmarks: int
    fresh: int
    stale: int
    below_confidence: int
    oldest_seen_ns: int | None


@dataclass(frozen=True, slots=True)
class PinnedRelease:
    version: int
    manifest: object
    artifact: bytes


@dataclass(frozen=True, slots=True)
class CorridorComparison:
    before: CorridorFreshness
    after: CorridorFreshness
    fresh_delta: int
    stale_delta: int


def compare_releases(
    release_id: str,
    before: PinnedRelease,
    after: PinnedRelease,
    bounds: Sequence[float],
    *,
    as_of_ns: int,
    max_age_ns: int,
    minimum_confidence_bps: int = 0,
) -> CorridorComparison:
    if not 0 < before.version < after.version:
        raise ValueError("comparison requires increasing pinned versions")
    if any(
        _object(before.manifest).get(key) != _object(after.manifest).get(key)
        for key in ("source", "content")
    ):
        raise ValueError(
            "comparison requires matching release source and content classes"
        )
    early, recent = (
        inspect_landmarks(
            release.manifest,
            release.artifact,
            release_id,
            release.version,
            bounds,
            as_of_ns=as_of_ns,
            max_age_ns=max_age_ns,
            minimum_confidence_bps=minimum_confidence_bps,
        )
        for release in (before, after)
    )
    return CorridorComparison(
        early, recent, recent.fresh - early.fresh, recent.stale - early.stale
    )


def inspect_landmarks(
    manifest: object,
    artifact: bytes,
    release_id: str,
    version: int,
    bounds: Sequence[float],
    *,
    as_of_ns: int | None = None,
    max_age_ns: int | None = None,
    minimum_confidence_bps: int = 0,
    on_fresh_point: Callable[[float, float, dict[str, object]], None] | None = None,
    on_point: Callable[[float, float, dict[str, object]], None] | None = None,
) -> CorridorFreshness:
    """Visit qualifying points in GeoJSON longitude, latitude order after validation."""
    if (
        (as_of_ns is None) != (max_age_ns is None)
        or (
            as_of_ns is not None
            and (type(as_of_ns) is not int or not 0 <= as_of_ns < 2**63)
        )
        or (
            max_age_ns is not None
            and (type(max_age_ns) is not int or not 0 <= max_age_ns < 2**63)
        )
        or type(minimum_confidence_bps) is not int
        or not 0 <= minimum_confidence_bps <= 10_000
    ):
        raise ValueError("invalid corridor freshness bounds")
    west, south, east, north = bounds
    if not (
        -180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= north <= 90
    ):
        raise ValueError("invalid WGS84 bounds")
    details = _object(manifest)
    planar = (
        details.get("policy") == "private"
        and details.get("source") == "research"
        and details.get("content") == "repeat_planar_radar_returns"
    )
    if (
        details.get("schema") != "qvet.corridor_release/1"
        or details.get("release_id") != release_id
        or type(details.get("version")) is not int
        or details.get("version") != version
        or details.get("crs") != ("OGC:CRS84" if planar else "OGC:CRS84h")
        or (not planar and details.get("content") != "static_radar_landmarks")
        or details.get("artifact_format") != "application/geo+json"
        or type(details.get("artifact_bytes")) is not int
        or details.get("artifact_bytes") != len(artifact)
        or details.get("artifact_sha256") != hashlib.sha256(artifact).hexdigest()
    ):
        raise ValueError("artifact does not match the pinned corridor manifest")
    collection = _object(json.loads(artifact))
    features = collection.get("features")
    if (
        collection.get("type") != "FeatureCollection"
        or not isinstance(features, list)
        or type(details.get("feature_count")) is not int
        or len(features) != details.get("feature_count")
    ):
        raise ValueError("invalid corridor feature collection")
    count = fresh = stale = below = 0
    oldest = None
    for feature in features:
        data = _object(feature)
        geometry = _object(data.get("geometry"))
        position = geometry.get("coordinates")
        if (
            data.get("type") != "Feature"
            or geometry.get("type") != "Point"
            or not isinstance(position, list)
            or len(position) != (2 if planar else 3)
            or not all(type(component) in (int, float) for component in position)
        ):
            raise ValueError("invalid corridor landmark")
        longitude, latitude = position[:2]
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise ValueError("invalid corridor landmark coordinates")
        longitude_matches = (
            west <= longitude <= east
            if west <= east
            else longitude >= west or longitude <= east
        )
        if not south <= latitude <= north or not longitude_matches:
            continue
        count += 1
        if on_point is not None:
            on_point(longitude, latitude, data)
        if as_of_ns is None or max_age_ns is None:
            continue
        properties = _object(data.get("properties"))
        seen, confidence = properties.get("last_seen_ns"), properties.get("confidence")
        if (
            not isinstance(seen, str)
            or re.fullmatch(r"0|[1-9][0-9]{0,18}", seen) is None
            or not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or not 0 <= confidence <= 1
            or int(seen) > as_of_ns
        ):
            raise ValueError("invalid landmark time or confidence")
        if Decimal(str(confidence)) * 10_000 < minimum_confidence_bps:
            below += 1
            continue
        seen_ns = int(seen)
        oldest = seen_ns if oldest is None else min(seen_ns, oldest)
        if as_of_ns - seen_ns <= max_age_ns:
            fresh += 1
            if on_fresh_point is not None:
                on_fresh_point(longitude, latitude, properties)
        else:
            stale += 1
    return CorridorFreshness(count, fresh, stale, below, oldest)


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


def evidence_bytes(path: Path, limit: int = 1024 * 1024) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("local evidence exceeds its size limit")
    return data


def target_evidence_summary(
    raw: bytes,
    digest: str,
    release_id: str,
    before: PinnedRelease,
    after: PinnedRelease,
    bounds: Sequence[float],
    as_of_ns: int,
    max_age_ns: int,
) -> dict[str, object]:
    import h3  # type: ignore[import-untyped]

    from qvet_autonomy.world.target_change import (
        CLOCK_NS,
        SCALES,
        Replay,
        compare_target,
    )

    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("target evidence digest mismatch")
    packet = Replay.model_validate_json(raw)
    if (
        packet.release_id != release_id
        or packet.versions != (before.version, after.version)
        or packet.artifacts
        != tuple(hashlib.sha256(p.artifact).hexdigest() for p in (before, after))
        or packet.as_of_ns != as_of_ns
        or packet.max_age_ns != max_age_ns
        or any(
            _object(p.manifest).get("source") != packet.source for p in (before, after)
        )
        or not h3.is_valid_cell(packet.cell)
    ):
        raise ValueError(
            "target evidence does not match the pinned releases, source or age window"
        )
    lat, lon = h3.cell_to_latlng(packet.cell)
    west, south, east, north = bounds
    if not south <= lat <= north or not (
        west <= lon <= east if west <= east else lon >= west or lon <= east
    ):
        raise ValueError("target evidence cell is outside the selected bounds")
    result = compare_target(packet)
    return {
        "policy": "qvet.timed_target_change/1",
        "evidence_sha256": digest,
        "source": packet.source,
        "evidence_class": "advisory_timed_positive_geometry",
        "release_id": release_id,
        "versions": packet.versions,
        "artifacts": packet.artifacts,
        "target": packet.target_id,
        "cell": packet.cell,
        "comparison_frame": packet.frame,
        "baseline_cutoff_ns": str(packet.baseline_cutoff_ns),
        "as_of_ns": str(as_of_ns),
        "max_age_ns": str(max_age_ns),
        "assumed_clock_bound_ns": CLOCK_NS,
        "assumed_alignment_bound": {
            "translation_axis_m": SCALES[0],
            "yaw_rad": SCALES[2],
        },
        **{
            key: value for key, value in result.items() if key != "nominal_observations"
        },
    }


def reflector_summary(
    directory: Path,
    digest: str,
    release_id: str,
    release: PinnedRelease,
    bounds: Sequence[float],
) -> dict[str, object]:
    """Check one pinned array against two local captures, without a later map."""
    from qvet_autonomy.localization.geo import wgs84_to_enu
    from qvet_autonomy.perception.reflector_presence import (
        TOLERANCE,
        Proof,
        decide,
        project,
    )

    raw = evidence_bytes(directory / "survey.json")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("reflector survey digest mismatch")
    proof = Proof.model_validate_json(raw)
    inspect_landmarks(
        release.manifest, release.artifact, release_id, release.version, bounds
    )
    if (
        proof.release_id != release_id
        or proof.version != release.version
        or proof.artifact_sha256 != hashlib.sha256(release.artifact).hexdigest()
        or proof.before.source != _object(release.manifest)["source"]
    ):
        raise ValueError("survey does not match pinned release")
    earlier = project(directory / "before.mcap", proof.before, proof.reference)
    later = project(directory / "after.mcap", proof.after, proof.reference)
    features = json.loads(release.artifact)["features"]
    west, south, east, north = bounds
    centers = []
    for i in proof.features:
        if not 0 <= i < len(features):
            raise ValueError("unknown pin")
        lon, lat, alt = features[i]["geometry"]["coordinates"]
        if not south <= lat <= north or not (
            west <= lon <= east if west <= east else lon >= west or lon <= east
        ):
            raise ValueError("pin outside buyer extent")
        seen = int(features[i]["properties"]["last_seen_ns"])
        if not earlier.views[0].stamp <= seen <= earlier.views[-1].stamp:
            raise ValueError("pin outside earlier capture")
        centers.append(wgs84_to_enu(lat, lon, alt, *proof.reference))
    result = decide(earlier, later, tuple(centers))
    paired = result.paired_upper_m
    geometry = "confirmed" if result.confirmed else "unresolved"
    paired_match = paired is not None and paired <= TOLERANCE
    return {
        "source": proof.before.source,
        "survey_sha256": digest,
        "release_id": release_id,
        "version": release.version,
        "artifact_sha256": proof.artifact_sha256,
        "feature_indices": proof.features,
        "tolerance_m": TOLERANCE,
        "nearest": "confirmed" if result.baseline else "unresolved",
        "array": geometry,
        "geometry": {
            "result": geometry,
            "reason": result.reason,
            "source": "pinned centers and two NORMAL captures",
        },
        "paired_upper_m": paired,
        "paired": "confirmed" if paired_match else "unresolved",
        "paired_reason": (
            result.reason
            if paired is None
            else "confirmed"
            if paired_match
            else "uncertainty exceeds tolerance"
        ),
        "identity": {
            "result": "unresolved",
            "reason": "no independent continuity observation",
            "source": "geometry only",
        },
        "delivery": {
            "result": "unresolved",
            "reason": "no checkout receipt in survey",
            "source": "local artifact only",
        },
        "capture_authentication": "digest pinned; no device signature checked",
        "clock_bounds_ns": [earlier.max_clock_ns, later.max_clock_ns],
        "capture_sha256": [proof.before.capture_sha256, proof.after.capture_sha256],
        **asdict(result),
    }


def survey_history(
    raw: bytes,
    trusted_sha256: str,
    release_id: str,
    version: int,
    bounds: Sequence[float],
    fetch: Callable[[int, str], bytes],
    *,
    prior_checkpoint_sha256: str | None = None,
) -> dict[str, object]:
    import h3

    from qvet_autonomy.world.corridor_history import (
        ReleaseFacts,
        ReleasePin,
        SurveyHistory,
        replay_history,
    )

    if hashlib.sha256(raw).hexdigest() != trusted_sha256:
        raise ValueError("survey history digest mismatch")
    history = SurveyHistory.model_validate_json(raw)
    if history.release_id != release_id:
        raise ValueError("unexpected survey history release")

    def load(pin: ReleasePin) -> ReleaseFacts:
        manifest = fetch(pin.version, "")
        if hashlib.sha256(manifest).hexdigest() != pin.manifest_sha256:
            raise ValueError("survey history manifest digest mismatch")
        details = _object(json.loads(manifest))
        if (
            details.get("source") != history.source
            or details.get("content") != "static_radar_landmarks"
        ):
            raise ValueError("expected matching static landmark releases")
        artifact = fetch(pin.version, "/artifact")

        def timestamp(key: str) -> int:
            value = details.get(key)
            if (
                not isinstance(value, str)
                or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value)
                or int(value) >= 2**63
            ):
                raise ValueError("invalid release timestamp")
            return int(value)

        start, end, published = map(
            timestamp, ("observation_from_ns", "observation_to_ns", "published_at_ns")
        )
        if not start <= end <= published:
            raise ValueError("invalid survey release window")
        tiles = details.get("tiles")
        if not isinstance(tiles, list):
            raise TypeError("missing tile pins")
        sessions: dict[str, frozenset[str]] = {}
        versions: dict[str, int] = {}
        for raw_tile in tiles:
            tile = _object(raw_tile)
            tile_id, inputs = tile.get("tile_id"), tile.get("input_session_ids")
            tile_version = tile.get("version")
            if (
                not isinstance(tile_id, str)
                or tile_id in sessions
                or type(tile_version) is not int
                or tile_version <= 0
                or not isinstance(inputs, list)
                or not inputs
                or not all(isinstance(item, str) for item in inputs)
            ):
                raise ValueError("invalid tile lineage")
            sessions[tile_id] = frozenset(inputs)
            versions[tile_id] = tile_version
        targets: dict[str, str] = {}
        cells = {point: cell for cell, point in history.landmarks.items()}

        def anchor(lon: float, lat: float, point: dict[str, object]) -> None:
            name = point.get("id")
            if not isinstance(name, str) or name not in cells:
                return
            cell = cells[name]
            properties = _object(point.get("properties"))
            tile_id = properties.get("tile_id")
            if (
                cell in targets
                or not isinstance(tile_id, str)
                or tile_id not in sessions
                or properties.get("tile_version") != versions[tile_id]
                or not h3.is_valid_cell(cell)
                or h3.latlng_to_cell(lat, lon, h3.get_resolution(cell)) != cell
            ):
                raise ValueError(
                    "baseline landmark does not match requested cell or tile"
                )
            targets[cell] = tile_id

        inspect_landmarks(
            details,
            artifact,
            release_id,
            pin.version,
            bounds,
            as_of_ns=published,
            max_age_ns=history.max_age_ns,
            on_point=anchor if pin == history.baseline else None,
        )
        if pin == history.baseline and targets.keys() != history.landmarks.keys():
            raise ValueError("missing baseline landmark within requested bounds")
        return ReleaseFacts(
            hashlib.sha256(artifact).hexdigest(),
            published,
            start,
            end,
            sessions,
            targets,
        )

    deliveries = replay_history(history, version, load)
    if prior_checkpoint_sha256 is not None and not any(
        delivery["checkpoint_sha256"] == prior_checkpoint_sha256
        for delivery in deliveries[:-1]
    ):
        raise ValueError("history does not extend the buyer's prior checkpoint")
    return {
        "landmarks": history.landmarks,
        "baseline_manifest_sha256": history.baseline.manifest_sha256,
        "deliveries": deliveries,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("release_id")
    parser.add_argument("version", type=int)
    parser.add_argument("bbox", type=float, nargs=4, help="west south east north")
    parser.add_argument("--as-of-ns", type=int)
    parser.add_argument("--max-age-seconds", type=int)
    parser.add_argument("--min-confidence-bps", type=int, default=0)
    parser.add_argument(
        "--survey-history", type=Path, help="offline delayed survey and revisit history"
    )
    parser.add_argument(
        "--history-sha256", help="trusted SHA-256 of the survey history"
    )
    parser.add_argument(
        "--prior-checkpoint-sha256",
        help="require survey history to extend this earlier buyer checkpoint",
    )
    parser.add_argument("--compare-version", type=int, help="earlier pinned version")
    parser.add_argument(
        "--reflector-proof", type=Path, help="local two-mount survey directory"
    )
    parser.add_argument(
        "--reflector-proof-sha256", help="trusted SHA-256 of survey.json"
    )
    parser.add_argument(
        "--survey-packet", type=Path, help="local advisory survey evidence JSON"
    )
    parser.add_argument(
        "--prior-change", type=Path, help="previous pinned change report JSON"
    )
    parser.add_argument(
        "--prior-sha256", help="trusted SHA-256 of the exact previous report"
    )
    parser.add_argument(
        "--verification-terms",
        type=Path,
        help="emit advisory resurvey drafts using supplied terms",
    )
    parser.add_argument(
        "--shadow-selection",
        action="store_true",
        help="compare bounded expected yield with the original offline drafts",
    )
    parser.add_argument("--ray-proof", type=Path, help="local shadow ray proof JSON")
    parser.add_argument(
        "--ray-proof-sha256", help="trusted digest of the local shadow proof"
    )
    parser.add_argument(
        "--local-releases",
        type=Path,
        help="read pinned vN-manifest.json and vN.geojson files with origin 'offline'",
    )
    parser.add_argument(
        "--target-proof",
        type=Path,
        help="recompute one decision from a sealed timed replay",
    )
    parser.add_argument(
        "--target-proof-sha256", help="trusted SHA-256 of the sealed timed replay"
    )
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if args.prior_checkpoint_sha256 is not None and (
        not args.survey_history
        or not re.fullmatch(r"[0-9a-f]{64}", args.prior_checkpoint_sha256)
    ):
        parser.error("supply a prior checkpoint SHA-256 with survey history")
    if bool(args.survey_history) != bool(args.history_sha256) or (
        args.survey_history
        and (
            not args.local_releases
            or args.compare_version is not None
            or args.as_of_ns is not None
            or args.max_age_seconds is not None
            or args.min_confidence_bps
            or args.reflector_proof
            or args.survey_packet
        )
    ):
        parser.error(
            "survey history requires offline releases, a trusted digest and its own decision times"
        )
    if bool(args.reflector_proof) != bool(args.reflector_proof_sha256) or (
        args.reflector_proof
        and (
            not args.local_releases
            or args.compare_version is not None
            or args.as_of_ns is not None
            or args.max_age_seconds is not None
            or args.min_confidence_bps
        )
    ):
        parser.error(
            "reflector evidence needs one offline pin, extent and trusted survey digest"
        )
    if args.local_releases and args.origin != "offline":
        parser.error("local releases require origin 'offline'")
    if args.shadow_selection and not (args.local_releases and args.verification_terms):
        parser.error("shadow selection requires local releases and verification terms")
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.release_id)
        or not 1 <= args.version < 2**31
    ):
        parser.error("supply a pinned release")
    if not args.local_releases and (
        not origin.hostname
        or origin.username is not None
        or origin.password is not None
        or (
            origin.scheme != "https"
            and (origin.scheme, origin.hostname) != ("http", "127.0.0.1")
        )
        or origin.path not in ("", "/")
        or origin.query
        or origin.fragment
    ):
        parser.error("supply a valid HTTPS or loopback origin and a pinned release")
    token = os.environ.get("QVET_CORRIDOR_API_TOKEN")
    if not token and not args.local_releases:
        parser.error("set QVET_CORRIDOR_API_TOKEN")
    if args.compare_version is not None and (
        not 1 <= args.compare_version < args.version
        or args.as_of_ns is None
        or args.max_age_seconds is None
    ):
        parser.error(
            "comparison requires an earlier version and one common freshness window"
        )
    if (
        (args.survey_packet and args.compare_version is None)
        or (bool(args.prior_change) != bool(args.prior_sha256))
        or ((args.prior_change or args.verification_terms) and not args.survey_packet)
    ):
        parser.error(
            "a change report needs pinned versions, and corrections need a prior report with its trusted digest"
        )
    if bool(args.ray_proof) != bool(args.ray_proof_sha256) or (
        args.ray_proof and args.compare_version is None
    ):
        parser.error(
            "a ray proof requires its trusted digest and pinned release versions"
        )
    if bool(args.target_proof) != bool(args.target_proof_sha256) or (
        args.target_proof and args.compare_version is None
    ):
        parser.error(
            "a target proof requires its trusted digest and pinned release versions"
        )
    url = f"{args.origin.rstrip('/')}/api/autonomy/v1/corridors/{args.release_id}"
    opener = build_opener(_NoRedirects())

    def fetch(version: int, suffix: str) -> bytes:
        if args.local_releases:
            name = f"v{version}.geojson" if suffix else f"v{version}-manifest.json"
            return evidence_bytes(
                args.local_releases / name, MAX_CORRIDOR_ARTIFACT_BYTES
            )
        request = Request(
            f"{url}/{version}{suffix}", headers={"Authorization": f"Bearer {token}"}
        )
        with opener.open(request, timeout=10) as response:
            payload = bytes(response.read(MAX_CORRIDOR_ARTIFACT_BYTES + 1))
        if len(payload) > MAX_CORRIDOR_ARTIFACT_BYTES:
            raise ValueError("corridor response exceeds its size limit")
        return payload

    if args.survey_history:
        from pydantic import ValidationError

        try:
            history_result = survey_history(
                evidence_bytes(args.survey_history),
                args.history_sha256,
                args.release_id,
                args.version,
                args.bbox,
                fetch,
                prior_checkpoint_sha256=args.prior_checkpoint_sha256,
            )
        except ValidationError:
            parser.error("invalid survey history contract")
        except (TypeError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps(history_result, sort_keys=True))
        return
    current = PinnedRelease(
        args.version,
        json.loads(fetch(args.version, "")),
        fetch(args.version, "/artifact"),
    )
    if args.reflector_proof:
        print(
            json.dumps(
                reflector_summary(
                    args.reflector_proof,
                    args.reflector_proof_sha256,
                    args.release_id,
                    current,
                    args.bbox,
                ),
                sort_keys=True,
            )
        )
        return
    if args.compare_version is not None:
        earlier = args.compare_version
        baseline = PinnedRelease(
            earlier, json.loads(fetch(earlier, "")), fetch(earlier, "/artifact")
        )
        comparison = compare_releases(
            args.release_id,
            baseline,
            current,
            args.bbox,
            as_of_ns=args.as_of_ns,
            max_age_ns=args.max_age_seconds * 1_000_000_000,
            minimum_confidence_bps=args.min_confidence_bps,
        )
        shadow: dict[str, object] = {}
        if args.target_proof:
            shadow["shadow_target_evidence"] = target_evidence_summary(
                evidence_bytes(args.target_proof),
                args.target_proof_sha256,
                args.release_id,
                baseline,
                current,
                args.bbox,
                args.as_of_ns,
                args.max_age_seconds * 1_000_000_000,
            )
        if args.ray_proof:
            import h3

            from qvet_autonomy.world.ray_change import verify_bound_report

            proof = verify_bound_report(
                evidence_bytes(args.ray_proof),
                sha256=args.ray_proof_sha256,
                release_id=args.release_id,
                versions=(earlier, current.version),
                artifacts=(
                    hashlib.sha256(baseline.artifact).hexdigest(),
                    hashlib.sha256(current.artifact).hexdigest(),
                ),
                as_of_ns=args.as_of_ns,
            )
            if not h3.is_valid_cell(proof.cell):
                raise ValueError("shadow ray proof has an invalid cell")
            lat, lon = h3.cell_to_latlng(proof.cell)
            west, south, east, north = args.bbox
            if (
                not south <= lat <= north
                or not (
                    west <= lon <= east if west <= east else lon >= west or lon <= east
                )
                or any(
                    _object(item.manifest).get("source") != proof.source
                    for item in (baseline, current)
                )
            ):
                raise ValueError(
                    "shadow ray proof does not match the selected source or bounds"
                )
            shadow["shadow_ray_evidence"] = proof.model_dump(mode="json")
        if args.survey_packet:
            import h3

            from qvet_autonomy.world.corridor_change import (
                ChangeReport,
                SurveyPacket,
                VerificationTerms,
                compare_verification,
                evaluate_change,
                plan_verification,
            )

            packet = SurveyPacket.model_validate_json(
                evidence_bytes(args.survey_packet)
            )
            if (
                packet.release_id != args.release_id
                or packet.versions != (earlier, current.version)
                or packet.artifacts
                != (
                    hashlib.sha256(baseline.artifact).hexdigest(),
                    hashlib.sha256(current.artifact).hexdigest(),
                )
                or any(
                    _object(item.manifest).get("source") != packet.source
                    for item in (baseline, current)
                )
            ):
                raise ValueError("survey packet does not match the retrieved releases")
            west, south, east, north = args.bbox
            for cell in packet.cells:
                if not h3.is_valid_cell(cell):
                    raise ValueError("invalid selected survey cell")
                lat, lon = h3.cell_to_latlng(cell)
                if not south <= lat <= north or not (
                    west <= lon <= east if west <= east else lon >= west or lon <= east
                ):
                    raise ValueError(
                        "survey cell center lies outside the selected bounds"
                    )
            prior = None
            if args.prior_change:
                raw_prior = evidence_bytes(args.prior_change)
                if hashlib.sha256(raw_prior).hexdigest() != args.prior_sha256:
                    raise ValueError("prior change report digest mismatch")
                prior = ChangeReport.model_validate_json(raw_prior)
                if not earlier < prior.versions[1] < current.version:
                    raise ValueError(
                        "prior change report must reference an earlier release"
                    )
                prior_artifact = fetch(prior.versions[1], "/artifact")
                if hashlib.sha256(prior_artifact).hexdigest() != prior.artifacts[1]:
                    raise ValueError("prior change report artifact mismatch")
            report = evaluate_change(
                release_id=packet.release_id,
                versions=packet.versions,
                artifacts=packet.artifacts,
                cells=packet.cells,
                as_of_ns=args.as_of_ns,
                max_age_ns=args.max_age_seconds * 1_000_000_000,
                source=packet.source,
                surveys=packet.surveys,
                prior=prior,
            )
            if args.verification_terms:
                terms = VerificationTerms.model_validate_json(
                    evidence_bytes(args.verification_terms)
                )
                if args.shadow_selection:
                    from qvet_autonomy.contracts.mission import MappingMissionV1

                    def totals(plan: tuple[MappingMissionV1, ...]) -> dict[str, int]:
                        spend = sum(draft.budget_atomic for draft in plan)
                        return {
                            "planned_atomic": spend,
                            "unused_atomic": terms.available_atomic - spend,
                            "expected_resolutions_bps": sum(
                                terms.estimates[draft.target_h3_cells[0]][1]
                                for draft in plan
                            ),
                        }

                    selection = compare_verification(report, terms)
                    drafts = selection.incumbent
                    search = selection.search
                    shadow["shadow_selection"] = {
                        "eligible_cells": selection.eligible_count,
                        "available_atomic": terms.available_atomic,
                        "incumbent": totals(drafts),
                        "bounded": totals(selection.candidate),
                        "upper_bound_bps": search.upper_bound_bps,
                        "cap_hit": search.cap_hit,
                        "peak_states": search.peak_states,
                        "expansions": search.expansions,
                        "draft_missions": [
                            draft.to_dict() for draft in selection.candidate
                        ],
                    }
                else:
                    drafts = plan_verification(
                        report,
                        terms.campaign_id,
                        terms.estimates,
                        available_atomic=terms.available_atomic,
                        now_ns=report.as_of_ns,
                        deadline_ns=terms.deadline_ns,
                    )
                print(
                    json.dumps(
                        {
                            "report": report.model_dump(mode="json"),
                            "draft_missions": [draft.to_dict() for draft in drafts],
                            **shadow,
                        }
                    )
                )
            elif shadow:
                print(json.dumps({"report": report.model_dump(mode="json"), **shadow}))
            else:
                print(report.model_dump_json())
            return
        result = asdict(comparison)
        for name in ("before", "after"):
            oldest = result[name]["oldest_seen_ns"]
            result[name]["oldest_seen_ns"] = None if oldest is None else str(oldest)
        print(
            json.dumps(
                {
                    "release_id": args.release_id,
                    "before_version": earlier,
                    "after_version": args.version,
                    **result,
                    **shadow,
                }
            )
        )
        return
    summary = inspect_landmarks(
        current.manifest,
        current.artifact,
        args.release_id,
        args.version,
        args.bbox,
        as_of_ns=args.as_of_ns,
        max_age_ns=None
        if args.max_age_seconds is None
        else args.max_age_seconds * 1_000_000_000,
        minimum_confidence_bps=args.min_confidence_bps,
    )
    age = (
        {}
        if args.as_of_ns is None
        else {
            "fresh_landmark_points": summary.fresh,
            "stale_landmark_points": summary.stale,
            "below_confidence_points": summary.below_confidence,
            "oldest_seen_ns": None
            if summary.oldest_seen_ns is None
            else str(summary.oldest_seen_ns),
        }
    )
    print(
        json.dumps(
            {
                "release_id": args.release_id,
                "version": args.version,
                "landmarks_in_bbox": summary.landmarks,
                **age,
            }
        )
    )


if __name__ == "__main__":
    main()
