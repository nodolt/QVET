export type EnuCoordinate = readonly [number, number, number];

const WGS84_SEMI_MAJOR_AXIS_M = 6_378_137;
const WGS84_FLATTENING = 1 / 298.257223563;
const WGS84_ECCENTRICITY_SQUARED = WGS84_FLATTENING * (2 - WGS84_FLATTENING);

export function wgs84ToEnu(
  latitudeDeg: number,
  longitudeDeg: number,
  altitudeM: number,
  referenceLatitudeDeg: number,
  referenceLongitudeDeg: number,
  referenceAltitudeM: number,
): EnuCoordinate {
  validateGeodetic(latitudeDeg, longitudeDeg, altitudeM, "position");
  validateGeodetic(
    referenceLatitudeDeg,
    referenceLongitudeDeg,
    referenceAltitudeM,
    "reference",
  );
  const [xM, yM, zM] = wgs84ToEcef(latitudeDeg, longitudeDeg, altitudeM);
  const [referenceXM, referenceYM, referenceZM] = wgs84ToEcef(
    referenceLatitudeDeg,
    referenceLongitudeDeg,
    referenceAltitudeM,
  );
  const deltaXM = xM - referenceXM;
  const deltaYM = yM - referenceYM;
  const deltaZM = zM - referenceZM;
  const referenceLatitudeRad = degreesToRadians(referenceLatitudeDeg);
  const referenceLongitudeRad = degreesToRadians(referenceLongitudeDeg);
  const sinLatitude = Math.sin(referenceLatitudeRad);
  const cosLatitude = Math.cos(referenceLatitudeRad);
  const sinLongitude = Math.sin(referenceLongitudeRad);
  const cosLongitude = Math.cos(referenceLongitudeRad);
  return [
    -sinLongitude * deltaXM + cosLongitude * deltaYM,
    -sinLatitude * cosLongitude * deltaXM -
      sinLatitude * sinLongitude * deltaYM +
      cosLatitude * deltaZM,
    cosLatitude * cosLongitude * deltaXM +
      cosLatitude * sinLongitude * deltaYM +
      sinLatitude * deltaZM,
  ];
}

function wgs84ToEcef(
  latitudeDeg: number,
  longitudeDeg: number,
  altitudeM: number,
): EnuCoordinate {
  const latitudeRad = degreesToRadians(latitudeDeg);
  const longitudeRad = degreesToRadians(longitudeDeg);
  const sinLatitude = Math.sin(latitudeRad);
  const cosLatitude = Math.cos(latitudeRad);
  const radiusM =
    WGS84_SEMI_MAJOR_AXIS_M /
    Math.sqrt(1 - WGS84_ECCENTRICITY_SQUARED * sinLatitude * sinLatitude);
  return [
    (radiusM + altitudeM) * cosLatitude * Math.cos(longitudeRad),
    (radiusM + altitudeM) * cosLatitude * Math.sin(longitudeRad),
    (radiusM * (1 - WGS84_ECCENTRICITY_SQUARED) + altitudeM) * sinLatitude,
  ];
}

function validateGeodetic(
  latitudeDeg: number,
  longitudeDeg: number,
  altitudeM: number,
  label: string,
): void {
  if (![latitudeDeg, longitudeDeg, altitudeM].every(Number.isFinite)) {
    throw new RangeError(`${label} geodetic coordinates must be finite`);
  }
  if (
    latitudeDeg < -90 ||
    latitudeDeg > 90 ||
    longitudeDeg < -180 ||
    longitudeDeg > 180
  ) {
    throw new RangeError(`${label} latitude or longitude is outside WGS84`);
  }
}

function degreesToRadians(value: number): number {
  return (value * Math.PI) / 180;
}
