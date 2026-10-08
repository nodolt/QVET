"""GeoJSON export for local ENU WorldGraph tiles."""

from __future__ import annotations

import json
from pathlib import Path

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.world_tile import WorldFeatureV1, WorldTileV1
from qvet_autonomy.localization.geo import enu_to_wgs84


def load_world_tile(input_path: str | Path) -> WorldTileV1:
    raw: object = json.loads(Path(input_path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("WorldTileV1 JSON must contain an object")
    return WorldTileV1.from_dict(raw)


def world_tile_to_geojson(
    tile: WorldTileV1,
    *,
    reference_alt_m: float = 0.0,
) -> dict[str, JsonValue]:
    """Reproject a local ENU WorldTileV1 into a WGS84 FeatureCollection."""

    if tile.coordinate_frame != "local_enu":
        raise ValueError("GeoJSON export requires a local_enu WorldTileV1")
    reference_lat_deg, reference_lon_deg = _tile_reference(tile.tile_id)
    features = [
        _feature_to_geojson(
            feature,
            reference_lat_deg=reference_lat_deg,
            reference_lon_deg=reference_lon_deg,
            reference_alt_m=reference_alt_m,
        )
        for feature in tile.features
    ]
    return {
        "type": "FeatureCollection",
        "features": features,
        "qvet_metadata": {
            "schema": "qvet.world_tile_geojson/1",
            "source_schema": tile.schema,
            "tile_id": tile.tile_id,
            "tile_version": tile.version,
            "source_coordinate_frame": tile.coordinate_frame,
            "coordinate_frame": "WGS84",
            "reference": {
                "lat_deg": reference_lat_deg,
                "lon_deg": reference_lon_deg,
                "alt_m": reference_alt_m,
            },
            "input_session_ids": list(tile.input_session_ids),
            "input_chunk_ids": list(tile.input_chunk_ids),
        },
    }


def write_geojson(payload: dict[str, JsonValue], output_path: str | Path) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    return output


def _feature_to_geojson(
    feature: WorldFeatureV1,
    *,
    reference_lat_deg: float,
    reference_lon_deg: float,
    reference_alt_m: float,
) -> dict[str, JsonValue]:
    coordinates = [
        _geojson_position(
            point,
            reference_lat_deg=reference_lat_deg,
            reference_lon_deg=reference_lon_deg,
            reference_alt_m=reference_alt_m,
        )
        for point in feature.geometry_xyz_m
    ]
    geometry_type = _geometry_type(feature.feature_type, len(coordinates))
    geometry_coordinates: JsonValue
    if geometry_type == "Point":
        geometry_coordinates = coordinates[0]
    else:
        geometry_coordinates = coordinates
    return {
        "type": "Feature",
        "id": feature.feature_id,
        "geometry": {
            "type": geometry_type,
            "coordinates": geometry_coordinates,
        },
        "properties": {
            "feature_type": feature.feature_type,
            "status": feature.status,
            "confidence": feature.confidence,
            "observation_count": feature.observation_count,
            "first_seen_ns": feature.first_seen_ns,
            "last_seen_ns": feature.last_seen_ns,
            "source_session_ids": list(feature.source_session_ids),
            "source_chunk_ids": list(feature.source_chunk_ids),
            "source_coordinate_frame": feature.coordinate_frame,
        },
    }


def _geojson_position(
    point: tuple[float, float, float],
    *,
    reference_lat_deg: float,
    reference_lon_deg: float,
    reference_alt_m: float,
) -> list[JsonValue]:
    latitude_deg, longitude_deg, altitude_m = enu_to_wgs84(
        point[0],
        point[1],
        point[2],
        reference_lat_deg,
        reference_lon_deg,
        reference_alt_m,
    )
    return [longitude_deg, latitude_deg, altitude_m]


def _geometry_type(feature_type: str, point_count: int) -> str:
    if point_count <= 0:
        raise ValueError("GeoJSON features require at least one coordinate")
    if point_count == 1:
        return "Point"
    if feature_type in {
        "LANE_CENTERLINE",
        "ROAD_BOUNDARY",
        "CURB_BOUNDARY",
        "BARRIER",
    }:
        return "LineString"
    return "MultiPoint"


def _tile_reference(tile_id: str) -> tuple[float, float]:
    parts = tile_id.split(":")
    if len(parts) != 4 or parts[:2] != ["tile", "enu"]:
        raise ValueError("tile_id must encode a tile:enu latitude and longitude")
    try:
        latitude_deg = float(parts[2])
        longitude_deg = float(parts[3])
    except ValueError as exc:
        raise ValueError("tile_id ENU origin must contain numeric coordinates") from exc
    if not -90.0 <= latitude_deg <= 90.0:
        raise ValueError("tile_id latitude is outside WGS84 bounds")
    if not -180.0 <= longitude_deg <= 180.0:
        raise ValueError("tile_id longitude is outside WGS84 bounds")
    return latitude_deg, longitude_deg
