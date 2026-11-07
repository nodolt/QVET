"""Retrieve a pinned corridor release and count verified landmarks in a WGS84 box."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Sequence
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from qvet_autonomy.api.corridors import MAX_RELEASE_BYTES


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
    west, south, east, north = bounds
    if not (
        -180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= north <= 90
    ):
        raise ValueError("invalid WGS84 bounds")
    details = _object(manifest)
    if (
        details.get("schema") != "qvet.corridor_release/1"
        or details.get("release_id") != release_id
        or details.get("version") != version
        or details.get("crs") != "OGC:CRS84h"
        or details.get("content") != "static_radar_landmarks"
        or details.get("artifact_format") != "application/geo+json"
        or details.get("artifact_bytes") != len(artifact)
        or details.get("artifact_sha256") != hashlib.sha256(artifact).hexdigest()
    ):
        raise ValueError("artifact does not match the pinned corridor manifest")
    collection = _object(json.loads(artifact))
    features = collection.get("features")
    if (
        collection.get("type") != "FeatureCollection"
        or not isinstance(features, list)
        or len(features) != details.get("feature_count")
    ):
        raise ValueError("invalid corridor feature collection")
    count = 0
    for feature in features:
        data = _object(feature)
        geometry = _object(data.get("geometry"))
        position = geometry.get("coordinates")
        if (
            data.get("type") != "Feature"
            or geometry.get("type") != "Point"
            or not isinstance(position, list)
            or len(position) != 3
            or not all(type(component) in (int, float) for component in position)
        ):
            raise ValueError("invalid corridor landmark")
        longitude, latitude, _ = position
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise ValueError("invalid corridor landmark coordinates")
        longitude_matches = (
            west <= longitude <= east
            if west <= east
            else longitude >= west or longitude <= east
        )
        count += int(south <= latitude <= north and longitude_matches)
    return count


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("release_id")
    parser.add_argument("version", type=int)
    parser.add_argument("bbox", type=float, nargs=4, help="west south east north")
    args = parser.parse_args()
    origin = urlsplit(args.origin)
    if (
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
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.release_id)
        or not 1 <= args.version < 2**31
    ):
        parser.error("supply a valid HTTPS or loopback origin and a pinned release")
    token = os.environ.get("QVET_CORRIDOR_API_TOKEN")
    if not token:
        parser.error("set QVET_CORRIDOR_API_TOKEN")
    url = f"{args.origin.rstrip('/')}/api/autonomy/v1/corridors/{args.release_id}/{args.version}"
    opener = build_opener(_NoRedirects())

    def fetch(suffix: str) -> bytes:
        request = Request(url + suffix, headers={"Authorization": f"Bearer {token}"})
        with opener.open(request, timeout=10) as response:
            payload = bytes(response.read(MAX_RELEASE_BYTES + 1))
        if len(payload) > MAX_RELEASE_BYTES:
            raise ValueError("corridor response exceeds its size limit")
        return payload

    manifest = json.loads(fetch(""))
    count = count_landmarks(
        manifest, fetch("/artifact"), args.release_id, args.version, args.bbox
    )
    print(
        json.dumps(
            {
                "release_id": args.release_id,
                "version": args.version,
                "landmarks_in_bbox": count,
            }
        )
    )


if __name__ == "__main__":
    main()
