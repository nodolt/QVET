"""Authenticated enterprise HTTP API for QVET Autonomy."""

import logging
import os
import time
import zlib
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from decimal import Decimal as DecimalNumber
from math import ceil
from pathlib import Path
from threading import Lock
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from qvet_autonomy.api.corridor_checkout import (
    CheckoutInvalid,
    CheckoutPending,
    LocalCheckout,
    encode_header,
    encode_receipt,
)
from qvet_autonomy.api.corridors import CorridorIntegrityError, CorridorStore
from qvet_autonomy.api.device_proof import Decimal, Identifier, SignedCapture
from qvet_autonomy.api.store import (
    MAX_CHUNK_BYTES,
    CaptureSession,
    EnterpriseStore,
    Principal,
)
from qvet_autonomy.collection.planner import (
    COLLECTION_POLICY,
    MAX_OPPORTUNITIES,
    Opportunity,
    plan_collection,
)
from qvet_autonomy.contracts._validation import JSON_SAFE_INTEGER_MAX
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.workflow.store import (
    AutonomyWorkflowStore,
    mission_target_resolution,
)
from qvet_autonomy.world.store import CoverageMatch, WorldGraphStore


@dataclass(frozen=True, slots=True)
class ApiSettings:
    enterprise_database_path: Path
    workflow_database_path: Path
    worldgraph_database_path: Path
    capture_root: Path
    request_limit_per_minute: int = 120
    protection_limit: int = 0
    protected_checkout: bool = False

    @classmethod
    def from_environment(cls) -> "ApiSettings":
        root = Path(os.environ.get("QVET_AUTONOMY_STATE_DIR", ".tmp/autonomy-api"))
        return cls(
            enterprise_database_path=Path(
                os.environ.get("QVET_ENTERPRISE_DB", root / "enterprise.sqlite3")
            ),
            workflow_database_path=Path(
                os.environ.get("QVET_WORKFLOW_DB", root / "workflow.sqlite3")
            ),
            worldgraph_database_path=Path(
                os.environ.get("QVET_WORLDGRAPH_DB", root / "worldgraph.sqlite3")
            ),
            capture_root=Path(os.environ.get("QVET_CAPTURE_ROOT", root / "captures")),
            protected_checkout=os.environ.get("QVET_PROTECTED_CHECKOUT") == "1",
            protection_limit=int(os.environ.get("QVET_PROTECTION_LIMIT", "0")),
            request_limit_per_minute=int(
                os.environ.get("QVET_API_REQUESTS_PER_MINUTE", "120")
            ),
        )


class _StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CaptureSessionRequest(_StrictRequest):
    device_id: str = Field(min_length=1, max_length=128)
    session_id: str = Field(min_length=1, max_length=128)
    expected_chunk_count: int = Field(ge=1, le=100_000)
    sensor_config_hash: str = Field(min_length=1, max_length=128)
    firmware_version: str = Field(min_length=1, max_length=128)
    created_at_ns: Annotated[int, Field(ge=0)] | Decimal
    signed_manifest: SignedCapture | None = None


class CaptureCompletionRequest(_StrictRequest):
    completed_at_ns: Annotated[int, Field(ge=0)] | Decimal


class CampaignRequest(_StrictRequest):
    campaign_id: str = Field(min_length=1, max_length=128)
    budget_atomic: int = Field(gt=0, le=JSON_SAFE_INTEGER_MAX)
    max_bounty_atomic: int = Field(gt=0, le=JSON_SAFE_INTEGER_MAX)
    created_at_ns: int = Field(ge=0)
    expires_at_ns: int = Field(ge=0)


class MissionRequest(_StrictRequest):
    mission_id: Identifier
    target_h3_cells: list[Annotated[str, Field(pattern=r"^[a-f0-9]{15}$")]] = Field(
        min_length=1, max_length=256
    )
    created_at_ns: Decimal
    valid_from_ns: Decimal
    valid_until_ns: Decimal
    minimum_quality_bps: int = Field(ge=0, le=10_000)
    budget_atomic: int = Field(gt=0, le=JSON_SAFE_INTEGER_MAX)
    max_bounty_atomic: int = Field(gt=0, le=JSON_SAFE_INTEGER_MAX)


class CorridorPurchaseRequest(_StrictRequest):
    payer: str = Field(min_length=32, max_length=44)
    sponsored: bool = False


class CollectionCandidateRequest(_StrictRequest):
    opportunity_id: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$"
    )
    cell: str = Field(pattern=r"^[a-f0-9]{15}$")
    observed_at_ns: Decimal
    expected_quality_bps: int = Field(ge=0, le=10_000)
    wire_bytes: int = Field(gt=0, le=64 * 1024 * 1024)


class CollectionPlanRequest(_StrictRequest):
    candidates: list[CollectionCandidateRequest] = Field(max_length=MAX_OPPORTUNITIES)
    byte_budget: int = Field(ge=0, le=1024**3)
    spend_budget_atomic: int = Field(ge=0, le=JSON_SAFE_INTEGER_MAX)


class ObservationChunkRequest(_StrictRequest):
    contract_schema: str = Field(alias="schema")
    schema_version: int
    session_id: str = Field(min_length=1, max_length=128)
    chunk_id: str = Field(min_length=1, max_length=128)
    sequence_start: Annotated[int, Field(ge=0)] | Decimal
    sequence_end: Annotated[int, Field(ge=0)] | Decimal
    capture_start_ns: Annotated[int, Field(ge=0)] | Decimal
    capture_end_ns: Annotated[int, Field(ge=0)] | Decimal
    sensor_config_hash: str = Field(min_length=1, max_length=128)
    firmware_version: str = Field(min_length=1, max_length=128)
    codec: str = Field(min_length=1, max_length=128)
    checksum_sha256: str = Field(min_length=64, max_length=64)
    payload_base64: str = Field(max_length=((MAX_CHUNK_BYTES + 2) // 3) * 4)
    uncompressed_size_bytes: int = Field(ge=0)
    compressed_size_bytes: int = Field(ge=0, le=MAX_CHUNK_BYTES)
    confidence: float = Field(ge=0.0, le=1.0)

    def to_contract(self) -> ObservationChunkV1:
        return ObservationChunkV1.from_dict(self.model_dump(by_alias=True))


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


_REQUEST_LIMIT = MAX_CHUNK_BYTES * 2


def _decode_chunk(body: bytes) -> bytes:
    """Bound expansion before allocating output. Accept exactly one gzip member."""
    try:
        stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
        decoded = stream.decompress(body, _REQUEST_LIMIT + 1)
    except zlib.error as error:
        raise ApiError(400, "INVALID_ENCODING", "Invalid gzip chunk") from error
    if len(decoded) > _REQUEST_LIMIT:
        raise ApiError(
            413, "REQUEST_TOO_LARGE", "The request body exceeds the service limit"
        )
    if not stream.eof or stream.unused_data:
        raise ApiError(400, "INVALID_ENCODING", "Expected one complete gzip member")
    return decoded


def _chunk_request(request: Request, body: bytes) -> ObservationChunkRequest:
    """Decode in the authenticated route's worker, outside the ASGI event loop."""
    coding = ",".join(request.headers.getlist("content-encoding")).strip().lower()
    if coding not in ("", "identity", "gzip"):
        raise ApiError(415, "UNSUPPORTED_ENCODING", "Unsupported chunk content coding")
    media_type = (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
    )
    if media_type != "application/json" and not (
        media_type.startswith("application/") and media_type.endswith("+json")
    ):
        raise ApiError(415, "UNSUPPORTED_MEDIA_TYPE", "Expected a JSON chunk")
    if coding == "gzip":
        body = _decode_chunk(body)
    try:
        return ObservationChunkRequest.model_validate_json(body)
    except ValidationError as error:
        raise ApiError(
            422, "VALIDATION_ERROR", "The request payload is invalid"
        ) from error


class _CredentialRateLimiter:
    def __init__(self, limit: int) -> None:
        if type(limit) is not int or limit <= 0:
            raise ValueError("request_limit_per_minute must be positive")
        self._limit = limit
        self._requests: dict[str, deque[float]] = {}
        self._lock = Lock()

    def accept(self, key_id: str) -> bool:
        now = time.monotonic()
        threshold = now - 60.0
        with self._lock:
            requests = self._requests.setdefault(key_id, deque())
            while requests and requests[0] <= threshold:
                requests.popleft()
            if len(requests) >= self._limit:
                return False
            requests.append(now)
            return True


class _RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        for name, value in scope["headers"]:
            if name.lower() != b"content-length":
                continue
            try:
                content_length = int(value)
            except ValueError:
                break
            if content_length > self._max_bytes:
                await self._reject(scope, receive, send)
                return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            part = message.get("body", b"")
            if len(body) + len(part) > self._max_bytes:
                await self._reject(scope, receive, send)
                return
            body.extend(part)
            if not message.get("more_body", False):
                break

        delivered = False

        async def replay_receive() -> Message:
            nonlocal delivered
            if delivered:
                return {"type": "http.disconnect"}
            delivered = True
            return {
                "type": "http.request",
                "body": bytes(body),
                "more_body": False,
            }

        await self._app(scope, replay_receive, send)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "REQUEST_TOO_LARGE",
                    "message": "The request body exceeds the service limit",
                }
            },
        )
        await response(scope, receive, send)


class CaptureReply(BaseModel):
    session_id: str
    device_id: str
    status: str
    expected_chunk_count: int
    received_chunk_count: int
    sensor_config_hash: str
    firmware_version: str
    created_at_ns: int
    completed_at_ns: int | None
    processed_at_ns: int | None
    published_tile_id: str | None
    published_tile_version: int | None


class ChunkReply(CaptureReply):
    replayed: bool


class CaptureDetails(CaptureReply):
    protection: str
    durability: dict[str, object] | None = None
    capture_manifest_sha256: str | None
    processing_error: str | None = None


class _RequestDiagnostics:
    """Correlate responses without copying headers, path parameters or bodies."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def report(message: Message) -> None:
            if message["type"] == "http.response.start":
                request_id = uuid4().hex
                message.setdefault("headers", []).append(
                    (b"x-request-id", request_id.encode("ascii"))
                )
                route = scope.get("route")
                event = {
                    "request_id": request_id,
                    "operation": route.name
                    if isinstance(route, APIRoute)
                    else "framework",
                    "status": message["status"],
                }
                logging.getLogger(__name__).info(
                    "enterprise.response", extra={"diagnostic": event}
                )
            await send(message)

        await self.app(scope, receive, report)


def create_app(
    settings: ApiSettings, *, checkout: LocalCheckout | None = None
) -> FastAPI:
    limiter = _CredentialRateLimiter(settings.request_limit_per_minute)
    app = FastAPI(
        title="QVET Autonomy Enterprise API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
    )
    app.add_middleware(_RequestBodyLimitMiddleware, max_bytes=_REQUEST_LIMIT)
    app.add_middleware(_RequestDiagnostics)

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        del request
        return JSONResponse(
            status_code=error.status_code,
            headers={"Accept-Encoding": "gzip, identity"}
            if error.code == "UNSUPPORTED_ENCODING"
            else None,
            content={"error": {"code": error.code, "message": error.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        del request, error
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "The request payload is invalid",
                }
            },
        )

    bearer = HTTPBearer(auto_error=False, scheme_name="EnterpriseBearer")

    def principal(
        auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Principal:
        if auth is None or auth.scheme != "Bearer":
            raise ApiError(401, "UNAUTHORIZED", "A valid bearer credential is required")
        token = auth.credentials
        try:
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                identity = store.authenticate(token)
                if not store.serving_allowed():
                    raise ApiError(503, "AUTHORITY_EXPIRED", "Recovery review required")
        except PermissionError as error:
            raise ApiError(
                401, "UNAUTHORIZED", "A valid bearer credential is required"
            ) from error
        if not limiter.accept(identity.key_id):
            raise ApiError(
                429, "RATE_LIMITED", "The credential request limit was exceeded"
            )
        return identity

    scopes: dict[Callable[[Principal], Principal], str] = {}

    def require_scope(scope: str) -> Callable[[Principal], Principal]:
        def dependency(identity: Annotated[Principal, Depends(principal)]) -> Principal:
            if scope not in identity.scopes:
                raise ApiError(
                    403, "FORBIDDEN", "The credential lacks the required scope"
                )
            return identity

        scopes[dependency] = scope
        return dependency

    @app.get("/health/live", tags=["operations"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(
        "/health/ready",
        tags=["operations"],
        responses={503: {"description": "Required store unavailable"}},
    )
    def ready() -> dict[str, str]:
        try:
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ):
                pass
            with WorldGraphStore(settings.worldgraph_database_path):
                pass
            with AutonomyWorkflowStore(settings.workflow_database_path):
                pass
        except (OSError, RuntimeError) as error:
            raise ApiError(
                503, "NOT_READY", "A required persistence boundary is unavailable"
            ) from error
        return {"status": "ready"}

    # All subsequent routes go through principal and a scope check. Replace
    # FastAPI's default validation shape with the service's error envelope.
    app.router.responses.update(
        {
            401: {"description": "Missing or invalid bearer credential"},
            403: {"description": "Required scope or device access missing"},
            413: {"description": "Request body too large"},
            422: {
                "description": "Invalid request",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "required": ["error"],
                            "properties": {
                                "error": {
                                    "type": "object",
                                    "required": ["code", "message"],
                                    "properties": {
                                        "code": {"type": "string"},
                                        "message": {"type": "string"},
                                    },
                                }
                            },
                        }
                    }
                },
            },
            429: {"description": "Credential request limit exceeded"},
        }
    )
    world_reader = require_scope("world:read")

    @app.get(
        "/api/autonomy/v1/world/datasets/{session_id}",
        tags=["world"],
        responses={404: {"description": "Unavailable dataset"}},
    )
    def get_capture_dataset(
        session_id: str,
        identity: Annotated[Principal, Depends(world_reader)],
    ) -> JSONResponse:
        with EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access:
            dataset = access.get_capture_dataset(identity.tenant_id, session_id)
        if dataset is None:
            raise ApiError(404, "DATASET_NOT_FOUND", "Capture dataset was not found")
        return JSONResponse(dataset, headers={"Cache-Control": "private, no-store"})

    @app.get(
        "/api/autonomy/v1/world/tiles/{tile_id}",
        tags=["world"],
        responses={404: {"description": "Unavailable tile"}},
    )
    def get_tile(
        tile_id: str,
        identity: Annotated[Principal, Depends(world_reader)],
    ) -> JSONResponse:
        with EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access:
            if not access.has_tile_access(identity.tenant_id, tile_id):
                raise ApiError(404, "TILE_NOT_FOUND", "WorldGraph tile was not found")
        try:
            with WorldGraphStore(settings.worldgraph_database_path) as world:
                tile = world.latest(tile_id)
        except ValueError as error:
            raise ApiError(
                404, "TILE_NOT_FOUND", "WorldGraph tile was not found"
            ) from error
        return JSONResponse(
            tile.to_dict(), headers={"Cache-Control": "private, no-store"}
        )

    @app.post(
        "/api/autonomy/v1/corridors/{release_id}/{version}/purchase",
        tags=["corridors"],
        status_code=402,
        responses={
            402: {
                "description": "Payment required",
                "headers": {"PAYMENT-REQUIRED": {"schema": {"type": "string"}}},
            },
            404: {"description": "Unavailable release"},
            503: {"description": "Checkout unavailable"},
        },
    )
    def offer_corridor(
        release_id: str,
        version: int,
        payload: CorridorPurchaseRequest,
        identity: Annotated[Principal, Depends(world_reader)],
    ) -> Response:
        if checkout is None or not 1 <= version < 2**31:
            raise ApiError(
                404, "CORRIDOR_NOT_FOUND", "Purchasable corridor release not found"
            )
        try:
            with CorridorStore(settings.enterprise_database_path) as store:
                challenge = checkout.offer(
                    store,
                    identity.tenant_id,
                    release_id,
                    version,
                    payload.payer,
                    int(time.time()),
                    sponsored=payload.sponsored,
                )
        except CheckoutPending as error:
            raise ApiError(503, "PAYMENT_UNAVAILABLE", str(error)) from error
        except CheckoutInvalid as error:
            raise ApiError(422, "PAYMENT_INVALID", str(error)) from error
        if challenge is None:
            raise ApiError(
                404, "CORRIDOR_NOT_FOUND", "Purchasable corridor release not found"
            )
        return _corridor_payment_required(challenge)

    @app.get(
        "/api/autonomy/v1/corridor-purchases/{purchase_id}/artifact",
        tags=["corridors"],
        response_class=Response,
        responses={
            200: {
                "description": "Finalized delivery",
                "content": {"application/geo+json": {}},
                "headers": {
                    "PAYMENT-RESPONSE": {"schema": {"type": "string"}},
                    "ETag": {
                        "schema": {"type": "string"},
                        "description": "Quoted SHA-256 of the returned GeoJSON bytes",
                    },
                },
            },
            202: {
                "description": "Pending finality, retry the original URL",
                "headers": {"Retry-After": {"schema": {"type": "integer"}}},
                "content": {"application/json": {}},
            },
            402: {
                "description": "Payment required",
                "headers": {"PAYMENT-REQUIRED": {"schema": {"type": "string"}}},
                "content": {"application/json": {}},
            },
            404: {"description": "Unavailable purchase"},
            503: {"description": "Unavailable artifact"},
        },
    )
    def purchased_corridor(
        purchase_id: str,
        identity: Annotated[Principal, Depends(world_reader)],
        payment: Annotated[str | None, Header(alias="PAYMENT-SIGNATURE")] = None,
    ) -> Response:
        if checkout is None:
            raise ApiError(404, "PURCHASE_NOT_FOUND", "Corridor purchase not found")
        try:
            with CorridorStore(settings.enterprise_database_path) as store:
                if payment and settings.protected_checkout:
                    from qvet_autonomy.api.protection_queue import require_hold

                    if not store.connection.execute(
                        "SELECT 1 FROM corridor_purchases WHERE purchase_id=? AND buyer=?",
                        (purchase_id, identity.tenant_id),
                    ).fetchone():
                        raise ApiError(
                            404, "PURCHASE_NOT_FOUND", "Corridor purchase not found"
                        )
                    try:
                        require_hold(store.connection)
                    except TimeoutError as exc:
                        raise ApiError(
                            503, "PAYMENT_UNAVAILABLE", "Independent hold unavailable"
                        ) from exc
                result = checkout.purchase(
                    store, identity.tenant_id, purchase_id, payment, int(time.time())
                )
                if result is None:
                    raise ApiError(
                        404, "PURCHASE_NOT_FOUND", "Corridor purchase not found"
                    )
                purchase, challenge = result
                if purchase["finalized_slot"] is None:
                    return _corridor_payment_required(challenge)
                released = store.read(
                    identity.tenant_id,
                    str(purchase["release_id"]),
                    int(purchase["version"]),
                )
        except CheckoutPending as error:
            return JSONResponse(
                {"status": "pending", "detail": str(error)},
                status_code=202,
                headers={
                    "Cache-Control": "private, no-store",
                    "Retry-After": "1",
                },
            )
        except CheckoutInvalid as error:
            raise ApiError(422, "PAYMENT_INVALID", str(error)) from error
        except CorridorIntegrityError as error:
            raise ApiError(
                503, "ARTIFACT_UNAVAILABLE", "Purchased artifact is unavailable"
            ) from error
        if released is None:
            raise ApiError(
                503, "ARTIFACT_UNAVAILABLE", "Purchased artifact is unavailable"
            )
        _, artifact, digest = released
        return Response(
            artifact,
            media_type="application/geo+json",
            headers={
                "Cache-Control": "private, no-store",
                "ETag": f'"{digest}"',
                "PAYMENT-RESPONSE": encode_receipt(purchase, challenge),
            },
        )

    release_errors: dict[int | str, dict[str, object]] = {
        404: {"description": "Unavailable release"},
        503: {"description": "Unavailable artifact"},
    }

    @app.get(
        "/api/autonomy/v1/corridors/{release_id}/{version}",
        tags=["corridors"],
        responses=release_errors,
    )
    @app.get(
        "/api/autonomy/v1/corridors/{release_id}/{version}/artifact",
        tags=["corridors"],
        response_class=Response,
        responses={
            200: {
                "description": "Pinned release",
                "content": {"application/geo+json": {}},
            },
            **release_errors,
        },
    )
    def get_corridor(
        release_id: str,
        version: int,
        request: Request,
        identity: Annotated[Principal, Depends(world_reader)],
    ) -> Response:
        if not 1 <= version < 2**31:
            raise ApiError(404, "CORRIDOR_NOT_FOUND", "Corridor release not found")
        try:
            with CorridorStore(settings.enterprise_database_path) as store:
                release = store.read(identity.tenant_id, release_id, version)
        except CorridorIntegrityError as error:
            raise ApiError(
                503, "ARTIFACT_UNAVAILABLE", "Corridor artifact is unavailable"
            ) from error
        if release is None:
            raise ApiError(404, "CORRIDOR_NOT_FOUND", "Corridor release not found")
        manifest, artifact, digest = release
        if request.url.path.rstrip("/").endswith("/artifact"):
            return Response(
                artifact,
                media_type="application/geo+json",
                headers={
                    "Cache-Control": "private, no-store",
                    "ETag": f'"{digest}"',
                },
            )
        return Response(
            manifest,
            media_type="application/json",
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get("/api/autonomy/v1/world/coverage", tags=["world"])
    def get_coverage(
        identity: Annotated[Principal, Depends(world_reader)],
        min_latitude: Annotated[float, Query(alias="minLatitude", ge=-90, le=90)],
        max_latitude: Annotated[float, Query(alias="maxLatitude", ge=-90, le=90)],
        min_longitude: Annotated[float, Query(alias="minLongitude", ge=-180, le=180)],
        max_longitude: Annotated[float, Query(alias="maxLongitude", ge=-180, le=180)],
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 20,
        match: CoverageMatch = "origin",
    ) -> JSONResponse:
        with EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access:
            entitled = access.entitled_tile_ids(identity.tenant_id)
        try:
            with WorldGraphStore(settings.worldgraph_database_path) as world:
                selected, total = world.query_coverage_page(
                    min_latitude=min_latitude,
                    max_latitude=max_latitude,
                    min_longitude=min_longitude,
                    max_longitude=max_longitude,
                    match=match,
                    entitled_tile_ids=entitled,
                    offset=(page - 1) * page_size,
                    limit=page_size,
                )
        except ValueError as error:
            raise ApiError(422, "VALIDATION_ERROR", str(error)) from error
        total_pages = (total + page_size - 1) // page_size
        return JSONResponse(
            {
                "data": [tile.to_dict() for tile in selected],
                "pagination": {
                    "page": page,
                    "pageSize": page_size,
                    "totalItems": total,
                    "totalPages": total_pages,
                },
            },
            headers={"Cache-Control": "private, no-store"},
        )

    capture_reader = require_scope("captures:read")
    capture_writer = require_scope("captures:write")
    campaign_reader = require_scope("campaigns:read")
    campaign_writer = require_scope("campaigns:write")

    @app.post(
        "/api/autonomy/v1/campaigns/{campaign_id}/missions",
        tags=["campaigns"],
        responses={
            404: {"description": "Unavailable campaign"},
            409: {"description": "Mission conflicts with campaign state"},
        },
        status_code=status.HTTP_201_CREATED,
    )
    def create_mission(
        campaign_id: str,
        payload: MissionRequest,
        identity: Annotated[Principal, Depends(campaign_writer)],
    ) -> JSONResponse:
        cells = payload.target_h3_cells
        if len(set(cells)) != len(cells):
            raise ApiError(
                422, "INVALID_MISSION_CELLS", "Select unique H3 cells at one resolution"
            )
        created, start, end = map(
            int, (payload.created_at_ns, payload.valid_from_ns, payload.valid_until_ns)
        )
        if (
            not created <= start < end < 2**63
            or payload.max_bounty_atomic > payload.budget_atomic
        ):
            raise ApiError(
                422, "INVALID_MISSION_TERMS", "Invalid mission window or bounty"
            )
        mission = MappingMissionV1(
            mission_id=payload.mission_id,
            campaign_id=campaign_id,
            target_h3_cells=tuple(sorted(cells)),
            created_at_ns=created,
            valid_from_ns=start,
            valid_until_ns=end,
            minimum_quality=payload.minimum_quality_bps / 10_000,
            currency="USDC",
            budget_atomic=payload.budget_atomic,
            max_bounty_atomic=payload.max_bounty_atomic,
            status="OPEN",
        )
        try:
            mission_target_resolution(mission)
        except ValueError as error:
            raise ApiError(422, "INVALID_MISSION_CELLS", str(error)) from error
        try:
            with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
                workflow.register_mission(mission, owner=identity.tenant_id)
        except PermissionError as error:
            raise ApiError(
                404, "CAMPAIGN_NOT_FOUND", "Campaign was not found"
            ) from error
        except ValueError as error:
            raise ApiError(
                409,
                "MISSION_CONFLICT",
                "Mission terms conflict with an existing request or campaign limits",
            ) from error
        return JSONResponse(
            {
                **mission.to_dict(),
                "created_at_ns": str(created),
                "valid_from_ns": str(start),
                "valid_until_ns": str(end),
            },
            status_code=status.HTTP_201_CREATED,
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get(
        "/api/autonomy/v1/missions/{mission_id}/coverage",
        tags=["campaigns"],
        responses={404: {"description": "Unavailable mission"}},
    )
    def mission_coverage(
        mission_id: str,
        identity: Annotated[Principal, Depends(campaign_reader)],
        max_age_seconds: Annotated[int, Query(ge=1, le=31 * 86_400)],
    ) -> JSONResponse:
        now = time.time_ns()
        with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
            try:
                mission, baseline, budget = workflow.collection_baseline(
                    mission_id, identity.tenant_id, now_ns=now
                )
            except (PermissionError, ValueError) as error:
                raise ApiError(
                    404, "MISSION_UNAVAILABLE", "No active mapping mission was found"
                ) from error
        cutoff = now - max_age_seconds * 1_000_000_000
        cells: list[dict[str, object]] = []
        for cell in mission.target_h3_cells:
            observation = baseline.get(cell)
            if observation is None:
                cells.append(
                    {
                        "h3_cell": cell,
                        "state": "MISSING",
                        "observed_at_ns": None,
                        "quality_bps": None,
                    }
                )
                continue
            observed, quality = observation
            cells.append(
                {
                    "h3_cell": cell,
                    "state": "STALE" if observed < cutoff else "FRESH",
                    "observed_at_ns": str(observed),
                    "quality_bps": quality,
                }
            )
        return JSONResponse(
            {
                "mission_id": mission_id,
                "as_of_ns": str(now),
                "max_age_seconds": max_age_seconds,
                "available_atomic": budget,
                "basis": "finalized_contributions",
                "cells": cells,
            },
            headers={"Cache-Control": "private, no-store"},
        )

    @app.post(
        "/api/autonomy/v1/missions/{mission_id}/collection-advice",
        tags=["campaigns"],
        responses={404: {"description": "Unavailable mission"}},
    )
    def collection_advice(
        mission_id: str,
        payload: CollectionPlanRequest,
        identity: Annotated[Principal, Depends(campaign_reader)],
    ) -> JSONResponse:
        now = time.time_ns()
        with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
            try:
                mission, baseline, budget = workflow.collection_baseline(
                    mission_id, identity.tenant_id, now_ns=now
                )
            except (PermissionError, ValueError) as error:
                raise ApiError(
                    404, "MISSION_UNAVAILABLE", "No active mapping mission was found"
                ) from error
        try:
            advice = plan_collection(
                tuple(
                    Opportunity(
                        row.opportunity_id,
                        row.cell,
                        int(row.observed_at_ns),
                        row.expected_quality_bps,
                        row.wire_bytes,
                    )
                    for row in payload.candidates
                ),
                target_cells=mission.target_h3_cells,
                baseline=baseline,
                minimum_quality_bps=ceil(
                    DecimalNumber(str(mission.minimum_quality)) * 10_000
                ),
                bounty_atomic=mission.max_bounty_atomic,
                now_ns=now,
                byte_budget=payload.byte_budget,
                spend_budget_atomic=min(budget, payload.spend_budget_atomic),
            )
        except ValueError as error:
            raise ApiError(
                422, "INVALID_COLLECTION_PLAN", "Collection plan inputs conflict"
            ) from error
        return JSONResponse(
            {
                "policy": COLLECTION_POLICY,
                "mode": "advisory",
                "promotion": "shadow",
                **asdict(advice),
            },
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get(
        "/api/autonomy/v1/devices/{device_id}/health",
        tags=["captures"],
        responses={404: {"description": "Unavailable device health report"}},
    )
    def latest_device_health(
        device_id: str,
        identity: Annotated[Principal, Depends(capture_reader)],
    ) -> JSONResponse:
        if identity.device_id is not None and identity.device_id != device_id:
            raise ApiError(
                404, "DEVICE_HEALTH_NOT_FOUND", "No device health report was found"
            )
        with EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access:
            report = access.latest_device_health(
                identity.tenant_id, device_id, now_ns=time.time_ns()
            )
        if report is None:
            raise ApiError(
                404, "DEVICE_HEALTH_NOT_FOUND", "No device health report was found"
            )
        return JSONResponse(report, headers={"Cache-Control": "private, no-store"})

    @app.post(
        "/api/autonomy/v1/campaigns",
        tags=["campaigns"],
        responses={409: {"description": "Campaign conflict"}},
        status_code=status.HTTP_201_CREATED,
    )
    def create_campaign(
        payload: CampaignRequest,
        identity: Annotated[Principal, Depends(campaign_writer)],
    ) -> JSONResponse:
        try:
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                AutonomyWorkflowStore(settings.workflow_database_path) as workflow,
            ):
                campaign = workflow.register_campaign(
                    campaign_id=payload.campaign_id,
                    budget_atomic=payload.budget_atomic,
                    max_bounty_atomic=payload.max_bounty_atomic,
                    created_at_ns=payload.created_at_ns,
                    expires_at_ns=payload.expires_at_ns,
                    owner_tenant_id=identity.tenant_id,
                    legacy_owner_tenant_id=access.campaign_owner(payload.campaign_id),
                )
        except (TypeError, ValueError) as error:
            raise ApiError(409, "CAMPAIGN_CONFLICT", str(error)) from error
        return JSONResponse(campaign.to_dict(), status_code=status.HTTP_201_CREATED)

    @app.get(
        "/api/autonomy/v1/campaigns/{campaign_id}",
        tags=["campaigns"],
        responses={404: {"description": "Unavailable campaign"}},
    )
    def get_campaign(
        campaign_id: str,
        identity: Annotated[Principal, Depends(campaign_reader)],
    ) -> JSONResponse:
        try:
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                AutonomyWorkflowStore(settings.workflow_database_path) as workflow,
            ):
                owner = workflow.campaign_owner(campaign_id) or access.campaign_owner(
                    campaign_id
                )
                if owner != identity.tenant_id:
                    raise ApiError(404, "CAMPAIGN_NOT_FOUND", "Campaign was not found")
                snapshot = workflow.snapshot(campaign_id)
        except ValueError as error:
            raise ApiError(
                404, "CAMPAIGN_NOT_FOUND", "Campaign was not found"
            ) from error
        return JSONResponse(
            snapshot.to_dict(), headers={"Cache-Control": "private, no-store"}
        )

    @app.post(
        "/api/autonomy/v1/captures/sessions",
        tags=["captures"],
        responses={409: {"description": "Capture conflict"}},
        status_code=status.HTTP_201_CREATED,
        response_model=CaptureReply,
        response_model_exclude_unset=True,
    )
    def create_capture_session(
        payload: CaptureSessionRequest,
        identity: Annotated[Principal, Depends(capture_writer)],
    ) -> dict[str, object]:
        try:
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                session = store.start_capture_session(
                    tenant_id=identity.tenant_id,
                    device_id=payload.device_id,
                    session_id=payload.session_id,
                    expected_chunk_count=payload.expected_chunk_count,
                    sensor_config_hash=payload.sensor_config_hash,
                    firmware_version=payload.firmware_version,
                    created_at_ns=int(payload.created_at_ns),
                    identity=identity,
                    signed_manifest=payload.signed_manifest,
                    pending_limit=settings.protection_limit,
                )
        except BufferError as error:
            raise ApiError(
                429, "PROTECTION_FULL", "Retain capture and retry later"
            ) from error
        except PermissionError as error:
            raise ApiError(
                403,
                "DEVICE_FORBIDDEN",
                "The device credential or signature was rejected",
            ) from error
        except ValueError as error:
            raise ApiError(409, "CAPTURE_CONFLICT", str(error)) from error
        return _capture_payload(session)

    @app.get(
        "/api/autonomy/v1/captures/sessions/{session_id}",
        tags=["captures"],
        responses={404: {"description": "Unavailable capture session"}},
        response_model=CaptureDetails,
        response_model_exclude_unset=True,
    )
    def get_capture_session(
        session_id: str,
        identity: Annotated[Principal, Depends(capture_reader)],
        response: Response,
        durability: Annotated[str | None, Query(pattern="^[a-f0-9]{64}$")] = None,
    ) -> dict[str, object]:
        try:
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                session = store.capture_session(identity.tenant_id, session_id)
                if (
                    identity.device_id is not None
                    and identity.device_id != session.device_id
                ):
                    raise ValueError("capture belongs to another device")
                result = _capture_payload(session)
                if durability:
                    response.headers["Cache-Control"] = "private, no-store"
                    result["durability"] = store.protection_receipt(
                        session_id, durability
                    )
                result["protection"] = store.protection_status(
                    identity.tenant_id, session_id
                )
                proof = store.capture_attestation(identity.tenant_id, session_id)
                result["capture_manifest_sha256"] = proof[0].sha256 if proof else None
                processing_error = store.capture_processing_error(
                    identity.tenant_id, session_id
                )
                if processing_error is not None:
                    result["processing_error"] = processing_error
                return result
        except ValueError as error:
            raise ApiError(
                404, "CAPTURE_NOT_FOUND", "Capture session was not found"
            ) from error

    async def chunk_body(request: Request) -> bytes:
        return await request.body()

    @app.put(
        "/api/autonomy/v1/captures/sessions/{session_id}/chunks/{chunk_id}",
        tags=["captures"],
        status_code=status.HTTP_201_CREATED,
        responses={
            400: {"description": "Malformed compressed body"},
            415: {"description": "Unsupported chunk encoding"},
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": ObservationChunkRequest.model_json_schema()
                    }
                },
            }
        },
        response_model=ChunkReply,
        response_model_exclude_unset=True,
    )
    def upload_capture_chunk(
        session_id: str,
        chunk_id: str,
        request: Request,
        identity: Annotated[Principal, Depends(capture_writer)],
        body: Annotated[bytes, Depends(chunk_body)],
    ) -> dict[str, object]:
        payload = _chunk_request(request, body)
        if payload.session_id != session_id or payload.chunk_id != chunk_id:
            raise ApiError(
                422, "VALIDATION_ERROR", "Path and chunk identifiers must match"
            )
        try:
            chunk = payload.to_contract()
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                result = store.store_chunk(identity.tenant_id, chunk, identity=identity)
        except PermissionError as error:
            raise ApiError(
                403, "DEVICE_FORBIDDEN", "The device credential was rejected"
            ) from error
        except (TypeError, ValueError) as error:
            raise ApiError(422, "INVALID_CHUNK", str(error)) from error
        response = _capture_payload(result.session)
        response["replayed"] = result.replayed
        return response

    @app.post(
        "/api/autonomy/v1/captures/sessions/{session_id}/complete",
        tags=["captures"],
        responses={409: {"description": "Incomplete capture"}},
        response_model=CaptureReply,
        response_model_exclude_unset=True,
    )
    def complete_capture_session(
        session_id: str,
        payload: CaptureCompletionRequest,
        identity: Annotated[Principal, Depends(capture_writer)],
    ) -> dict[str, object]:
        try:
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                session = store.complete_capture_session(
                    identity.tenant_id,
                    session_id,
                    int(payload.completed_at_ns),
                    identity=identity,
                    pending_limit=settings.protection_limit,
                )
        except BufferError as error:
            raise ApiError(
                429, "PROTECTION_FULL", "Retain capture and retry later"
            ) from error
        except PermissionError as error:
            raise ApiError(
                403, "DEVICE_FORBIDDEN", "The device credential was rejected"
            ) from error
        except ValueError as error:
            raise ApiError(409, "CAPTURE_INCOMPLETE", str(error)) from error
        return _capture_payload(session)

    for route in app.routes:
        if isinstance(route, APIRoute):
            for dependency in route.dependant.dependencies:
                if dependency.call in scopes:
                    route.openapi_extra = {
                        **(route.openapi_extra or {}),
                        "x-qvet-scope": scopes[dependency.call],
                    }
    return app


def _corridor_payment_required(challenge: dict[str, object]) -> JSONResponse:
    return JSONResponse(
        challenge,
        status_code=402,
        headers={
            "Cache-Control": "private, no-store",
            "PAYMENT-REQUIRED": encode_header(challenge),
        },
    )


def _capture_payload(session: CaptureSession) -> dict[str, object]:
    return {
        "session_id": session.session_id,
        "device_id": session.device_id,
        "status": session.status,
        "expected_chunk_count": session.expected_chunk_count,
        "received_chunk_count": session.received_chunk_count,
        "sensor_config_hash": session.sensor_config_hash,
        "firmware_version": session.firmware_version,
        "created_at_ns": session.created_at_ns,
        "completed_at_ns": session.completed_at_ns,
        "processed_at_ns": session.processed_at_ns,
        "published_tile_id": session.published_tile_id,
        "published_tile_version": session.published_tile_version,
    }
