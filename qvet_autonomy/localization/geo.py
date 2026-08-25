"""Pure Python WGS84 geodetic and local ENU coordinate transforms."""

from __future__ import annotations

import math

Vector3 = tuple[float, float, float]

WGS84_A_M = 6_378_137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)


def wgs84_to_enu(
    lat_deg: float,
    lon_deg: float,
    alt_m: float,
    ref_lat_deg: float,
    ref_lon_deg: float,
    ref_alt_m: float,
) -> Vector3:
    """Project one WGS84 position into the reference tangent-plane ENU frame."""

    _validate_geodetic(lat_deg, lon_deg, alt_m, "position")
    _validate_geodetic(ref_lat_deg, ref_lon_deg, ref_alt_m, "reference")
    x_m, y_m, z_m = _wgs84_to_ecef(lat_deg, lon_deg, alt_m)
    ref_x_m, ref_y_m, ref_z_m = _wgs84_to_ecef(
        ref_lat_deg, ref_lon_deg, ref_alt_m
    )
    delta_x_m = x_m - ref_x_m
    delta_y_m = y_m - ref_y_m
    delta_z_m = z_m - ref_z_m
    ref_lat_rad = math.radians(ref_lat_deg)
    ref_lon_rad = math.radians(ref_lon_deg)
    sin_lat = math.sin(ref_lat_rad)
    cos_lat = math.cos(ref_lat_rad)
    sin_lon = math.sin(ref_lon_rad)
    cos_lon = math.cos(ref_lon_rad)
    east_m = -sin_lon * delta_x_m + cos_lon * delta_y_m
    north_m = (
        -sin_lat * cos_lon * delta_x_m
        - sin_lat * sin_lon * delta_y_m
        + cos_lat * delta_z_m
    )
    up_m = (
        cos_lat * cos_lon * delta_x_m
        + cos_lat * sin_lon * delta_y_m
        + sin_lat * delta_z_m
    )
    return east_m, north_m, up_m


def _wgs84_to_ecef(lat_deg: float, lon_deg: float, alt_m: float) -> Vector3:
    lat_rad = math.radians(lat_deg)
    lon_rad = math.radians(lon_deg)
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    radius_m = WGS84_A_M / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    x_m = (radius_m + alt_m) * cos_lat * math.cos(lon_rad)
    y_m = (radius_m + alt_m) * cos_lat * math.sin(lon_rad)
    z_m = (radius_m * (1.0 - WGS84_E2) + alt_m) * sin_lat
    return x_m, y_m, z_m


def _validate_geodetic(
    lat_deg: float, lon_deg: float, alt_m: float, label: str
) -> None:
    if not all(math.isfinite(value) for value in (lat_deg, lon_deg, alt_m)):
        raise ValueError(f"{label} geodetic coordinates must be finite")
    if not -90.0 <= lat_deg <= 90.0 or not -180.0 <= lon_deg <= 180.0:
        raise ValueError(f"{label} latitude or longitude is outside WGS84 bounds")
