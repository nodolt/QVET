"""Independently maintained expectations from ENTERPRISE_API.md and fixture contracts."""

from __future__ import annotations

from typing import NamedTuple


class Operation(NamedTuple):
    method: str
    path: str
    scope: str
    owner: str
    status: int
    shape: str
    other: int | None = None


PREFIX = "/api/autonomy/v1"
POLICY = (
    Operation("GET", "/health/live", "", "public", 200, "ok"),
    Operation("GET", "/health/ready", "", "public", 200, "ready"),
    Operation(
        "POST",
        "/campaigns",
        "campaigns:write",
        "unique campaign owner",
        201,
        "campaign_id",
        409,
    ),
    Operation(
        "GET",
        "/campaigns/{campaign_id}",
        "campaigns:read",
        "campaign tenant",
        200,
        "campaign",
        404,
    ),
    Operation(
        "POST",
        "/campaigns/{campaign_id}/missions",
        "campaigns:write",
        "campaign tenant",
        201,
        "mission_id",
        404,
    ),
    Operation(
        "GET",
        "/missions/{mission_id}/coverage",
        "campaigns:read",
        "sponsor",
        200,
        "cells",
        404,
    ),
    Operation(
        "POST",
        "/missions/{mission_id}/collection-advice",
        "campaigns:read",
        "sponsor",
        200,
        "promotion",
        404,
    ),
    Operation(
        "POST",
        "/captures/sessions",
        "captures:write",
        "registered device",
        201,
        "session_id",
        403,
    ),
    Operation(
        "GET",
        "/captures/sessions/{session_id}",
        "captures:read",
        "tenant and device",
        200,
        "session_id",
        404,
    ),
    Operation(
        "PUT",
        "/captures/sessions/{session_id}/chunks/{chunk_id}",
        "captures:write",
        "device",
        201,
        "replayed",
        403,
    ),
    Operation(
        "POST",
        "/captures/sessions/{session_id}/complete",
        "captures:write",
        "device",
        200,
        "status",
        403,
    ),
    Operation(
        "GET",
        "/devices/{device_id}/health",
        "captures:read",
        "tenant and device",
        200,
        "sample_count",
        404,
    ),
    Operation(
        "GET",
        "/world/coverage",
        "world:read",
        "filter by entitlement",
        200,
        "pagination",
        200,
    ),
    Operation(
        "GET",
        "/world/tiles/{tile_id}",
        "world:read",
        "entitled tenant",
        200,
        "tile_id",
        404,
    ),
    Operation(
        "GET",
        "/world/datasets/{session_id}",
        "world:read",
        "contributor",
        200,
        "data",
        404,
    ),
    Operation(
        "GET",
        "/corridors/{release_id}/{version}",
        "world:read",
        "owner or entitled buyer",
        200,
        "tiles",
        404,
    ),
    Operation(
        "GET",
        "/corridors/{release_id}/{version}/artifact",
        "world:read",
        "owner or entitled buyer",
        200,
        "features",
        404,
    ),
    Operation(
        "POST",
        "/corridors/{release_id}/{version}/purchase",
        "world:read",
        "buyer other than release owner",
        402,
        "accepts",
        404,
    ),
    Operation(
        "GET",
        "/corridor-purchases/{purchase_id}/artifact",
        "world:read",
        "purchase owner",
        200,
        "features",
        404,
    ),
)
# Starlette serves these metadata routes outside the application schema.
FRAMEWORK = {
    (method, path)
    for path in ("/docs", "/docs/oauth2-redirect", "/openapi.json")
    for method in ("GET", "HEAD")
}


def key(method: str, path: str) -> tuple[str, str]:
    return method.upper(), path


def route(op: Operation) -> tuple[str, str]:
    return key(op.method, (PREFIX if op.scope else "") + op.path)


def cases(op: Operation) -> dict[str, int]:
    if not op.scope:
        return {"public": op.status}
    result = {"missing": 401, "scope": 403, "allowed": op.status}
    if op.other is not None:
        result["other"] = op.other
    return result
