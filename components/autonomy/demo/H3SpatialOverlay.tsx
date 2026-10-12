"use client";

import { Html, Line } from "@react-three/drei";
import { cellToBoundary, cellToLatLng, gridDisk } from "h3-js";
import { useMemo } from "react";
import { Color, DoubleSide, Shape } from "three";

import { wgs84ToEnu } from "@/lib/autonomy/geodesy";

interface H3SpatialOverlayProps {
  targetCell: string;
  baselineFreshness: number;
  refreshedFreshness: number;
  playbackProgress: number;
}

interface ProjectedCell {
  readonly id: string;
  readonly points: readonly (readonly [number, number, number])[];
  readonly shape: Shape;
}

export function H3SpatialOverlay({
  targetCell,
  baselineFreshness,
  refreshedFreshness,
  playbackProgress,
}: H3SpatialOverlayProps) {
  const cells = useMemo(() => projectCells(targetCell), [targetCell]);
  const target = cells[0];
  const progress = Math.min(1, Math.max(0, playbackProgress));
  const freshness =
    baselineFreshness + (refreshedFreshness - baselineFreshness) * progress;
  const fillColor = useMemo(
    () => new Color("#ef4444").lerp(new Color("#10b981"), progress),
    [progress],
  );
  const borderColor = useMemo(
    () => new Color("#f08b62").lerp(new Color("#67d3cc"), progress),
    [progress],
  );

  if (!target) return null;

  return (
    <group name="h3-resolution-9-overlay">
      {cells.slice(1).map((cell) => (
        <Line
          key={cell.id}
          points={cell.points}
          color="#313c45"
          lineWidth={0.75}
          transparent
          opacity={0.62}
        />
      ))}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <shapeGeometry args={[target.shape]} />
        <meshBasicMaterial
          color={fillColor}
          transparent
          opacity={0.15 + progress * 0.1}
          side={DoubleSide}
          depthWrite={false}
        />
      </mesh>
      <Line
        points={target.points}
        color={borderColor}
        lineWidth={1.75}
        dashed={progress < 0.995}
        dashSize={7}
        gapSize={5}
      />
      <Html center position={[0, 0.5, 0]} zIndexRange={[4, 0]}>
        <div className="autonomy-demo__h3-label" aria-hidden="true">
          <strong>{targetCell}</strong>
          <span>{Math.round(freshness * 100)}% fresh</span>
        </div>
      </Html>
    </group>
  );
}

function projectCells(targetCell: string): readonly ProjectedCell[] {
  const [referenceLatitude, referenceLongitude] = cellToLatLng(targetCell);
  return gridDisk(targetCell, 1).map((cellId) => {
    const points = cellToBoundary(cellId).map<
      readonly [number, number, number]
    >(([latitude, longitude]) => {
      const [eastM, northM] = wgs84ToEnu(
        latitude,
        longitude,
        0,
        referenceLatitude,
        referenceLongitude,
        0,
      );
      return [eastM, 0.025, -northM];
    });
    const closedPoints = [...points, points[0]].filter(
      (point): point is readonly [number, number, number] =>
        point !== undefined,
    );
    const shape = new Shape();
    const first = points[0];
    if (first) {
      shape.moveTo(first[0], -first[2]);
      for (const point of points.slice(1)) shape.lineTo(point[0], -point[2]);
      shape.closePath();
    }
    return { id: cellId, points: closedPoints, shape };
  });
}
