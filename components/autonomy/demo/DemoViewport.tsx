"use client";

import {
  Line,
  OrbitControls,
  OrthographicCamera,
  PerspectiveCamera,
} from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";

import { H3SpatialOverlay } from "./H3SpatialOverlay";
import type {
  DemoCoordinateFrame,
  DemoRadarFrame,
  DemoTrajectorySample,
  DemoViewMode,
  DemoWorldFeature,
} from "./types";

interface DemoViewportProps {
  timeSeconds: number;
  trajectory: readonly DemoTrajectorySample[];
  radarFrames: readonly DemoRadarFrame[];
  features: readonly DemoWorldFeature[];
  worldUpdated: boolean;
  viewMode: DemoViewMode;
  coordinateFrame: DemoCoordinateFrame;
  targetH3Cell: string;
  baselineFreshness: number;
  refreshedFreshness: number;
  playbackProgress: number;
}

function nearestByTime<T extends { time_s: number }>(
  values: readonly T[],
  timeSeconds: number,
): T | undefined {
  return values.reduce<T | undefined>((nearest, value) => {
    if (!nearest) return value;
    return Math.abs(value.time_s - timeSeconds) <
      Math.abs(nearest.time_s - timeSeconds)
      ? value
      : nearest;
  }, undefined);
}

function Scene({
  timeSeconds,
  trajectory,
  radarFrames,
  features,
  worldUpdated,
  viewMode,
  coordinateFrame,
  targetH3Cell,
  baselineFreshness,
  refreshedFreshness,
  playbackProgress,
}: DemoViewportProps) {
  const pose = nearestByTime(trajectory, timeSeconds);
  const frame = nearestByTime(radarFrames, timeSeconds);
  const vehicleEast = pose?.position_enu_m[0] ?? 0;
  const vehicleNorth = pose?.position_enu_m[1] ?? 0;
  const yaw = pose?.yaw_rad ?? 0;
  const isLocalFrame =
    coordinateFrame === "enu" || coordinateFrame === "worldgraph";
  const sceneEast = isLocalFrame ? vehicleEast : 0;
  const sceneNorth = isLocalFrame ? vehicleNorth : 0;
  const sceneYaw = isLocalFrame ? yaw : 0;
  const cameraTarget: [number, number, number] = [sceneEast, 0, -sceneNorth];
  const path = useMemo(
    () =>
      trajectory.map<[number, number, number]>((sample) => [
        sample.position_enu_m[0],
        0.04,
        -sample.position_enu_m[1],
      ]),
    [trajectory],
  );
  const showLiveReturns = coordinateFrame !== "worldgraph";

  return (
    <>
      <color attach="background" args={["#080a0d"]} />
      <ambientLight intensity={1.5} />
      <directionalLight position={[20, 40, 10]} intensity={2.1} />
      <gridHelper
        args={
          isLocalFrame
            ? [1_200, 48, "#323844", "#171b22"]
            : [100, 20, "#303945", "#161b22"]
        }
        position={[0, 0, 0]}
      />

      {isLocalFrame && (
        <>
          <RoadContextLayer path={path} />
          <H3SpatialOverlay
            targetCell={targetH3Cell}
            baselineFreshness={baselineFreshness}
            refreshedFreshness={refreshedFreshness}
            playbackProgress={playbackProgress}
          />
        </>
      )}

      {coordinateFrame === "enu" && (
        <Line points={path} color="#738091" lineWidth={1.2} />
      )}

      {coordinateFrame === "worldgraph" && (
        <WorldGraphLayer
          path={path}
          features={features}
          worldUpdated={worldUpdated}
        />
      )}

      {coordinateFrame === "sensor" && <SensorFrame frame={frame} />}

      {coordinateFrame !== "sensor" && (
        <group
          position={[sceneEast, 0.55, -sceneNorth]}
          rotation={[0, -sceneYaw, 0]}
        >
          <Vehicle
            ghosted={coordinateFrame === "worldgraph"}
            showSensorMounts
          />
          <SensorCoverageEnvelope
            timeSeconds={timeSeconds}
            localScale={isLocalFrame ? 1 : 0.2}
          />
          {coordinateFrame === "body" && <BodyFrameAxes />}
          {showLiveReturns && frame && <RadarReturns frame={frame} />}
        </group>
      )}

      {viewMode === "bev" ? (
        <OrthographicCamera
          makeDefault
          position={[cameraTarget[0], 110, cameraTarget[2]]}
          zoom={isLocalFrame ? 0.82 : 3.6}
          near={0.1}
          far={2_000}
          onUpdate={(camera) => camera.lookAt(...cameraTarget)}
        />
      ) : (
        <PerspectiveCamera
          makeDefault
          position={
            isLocalFrame
              ? [cameraTarget[0] + 270, 220, cameraTarget[2] + 310]
              : [cameraTarget[0] + 54, 42, cameraTarget[2] + 66]
          }
          fov={44}
          near={0.1}
          far={2_000}
          onUpdate={(camera) => camera.lookAt(...cameraTarget)}
        />
      )}
      <OrbitControls
        makeDefault
        enableDamping
        enablePan={viewMode === "perspective"}
        enableRotate={viewMode === "perspective"}
        minDistance={12}
        maxDistance={900}
        target={cameraTarget}
      />
    </>
  );
}

function SensorFrame({
  frame,
}: {
  readonly frame: DemoRadarFrame | undefined;
}) {
  return (
    <group position={[0, 0.48, 0]}>
      <mesh rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.32, 0.32, 0.9, 20]} />
        <meshStandardMaterial color="#e7e3da" roughness={0.42} />
      </mesh>
      {[10, 20, 30, 40].map((radius) => (
        <mesh key={radius} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[radius - 0.045, radius, 72]} />
          <meshBasicMaterial color="#52616b" transparent opacity={0.52} />
        </mesh>
      ))}
      {[0, Math.PI / 2, Math.PI, (Math.PI * 3) / 2].map((rotation) => (
        <mesh
          key={rotation}
          rotation={[-Math.PI / 2, 0, rotation]}
          position={[0, -0.42, 0]}
        >
          <ringGeometry args={[2, 38, 40, 1, -Math.PI / 4, Math.PI / 2]} />
          <meshBasicMaterial color="#61b9ad" transparent opacity={0.075} />
        </mesh>
      ))}
      {frame && <RadarReturns frame={frame} />}
    </group>
  );
}

function Vehicle({
  ghosted,
  showSensorMounts,
}: {
  readonly ghosted: boolean;
  readonly showSensorMounts: boolean;
}) {
  return (
    <>
      <mesh>
        <boxGeometry args={[2, 0.7, 4.2]} />
        <meshStandardMaterial
          color="#e7e3da"
          roughness={0.55}
          transparent={ghosted}
          opacity={ghosted ? 0.3 : 1}
        />
      </mesh>
      <mesh>
        <boxGeometry args={[2.3, 1.25, 4.6]} />
        <meshBasicMaterial
          color={ghosted ? "#7d8a95" : "#d99173"}
          transparent
          opacity={ghosted ? 0.24 : 0.72}
          wireframe
        />
      </mesh>
      {showSensorMounts &&
        [
          [-0.88, 0.18, -1.65],
          [0.88, 0.18, -1.65],
          [-0.88, 0.18, 1.65],
          [0.88, 0.18, 1.65],
        ].map(([east, up, north], index) => (
          <mesh key={index} position={[east, up, north]}>
            <boxGeometry args={[0.18, 0.18, 0.34]} />
            <meshBasicMaterial color="#65e0cf" />
          </mesh>
        ))}
      {showSensorMounts && (
        <group position={[0, 1.05, 0]}>
          <mesh>
            <cylinderGeometry args={[0.34, 0.42, 0.24, 24]} />
            <meshStandardMaterial
              color="#202831"
              metalness={0.5}
              roughness={0.32}
            />
          </mesh>
          <mesh position={[0, 0.14, 0]}>
            <cylinderGeometry args={[0.29, 0.29, 0.08, 24]} />
            <meshBasicMaterial color="#65e0cf" />
          </mesh>
        </group>
      )}
    </>
  );
}

function SensorCoverageEnvelope({
  timeSeconds,
  localScale,
}: {
  readonly timeSeconds: number;
  readonly localScale: number;
}) {
  const radii = [75, 150, 225] as const;
  const pulsePhases = [0, 0.34, 0.68].map(
    (offset) => (timeSeconds * 0.32 + offset) % 1,
  );
  return (
    <group scale={[localScale, localScale, localScale]}>
      {radii.map((radius) => (
        <mesh
          key={radius}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[0, -0.5, 0]}
        >
          <ringGeometry args={[radius - 0.18, radius, 96]} />
          <meshBasicMaterial color="#65e0cf" transparent opacity={0.18} />
        </mesh>
      ))}
      <mesh position={[0, 0, 0]}>
        <sphereGeometry args={[225, 48, 20, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshBasicMaterial
          color="#65e0cf"
          transparent
          opacity={0.018}
          wireframe
          depthWrite={false}
        />
      </mesh>
      {pulsePhases.map((phase, index) => (
        <mesh key={index} position={[0, 0, 0]}>
          <sphereGeometry args={[18 + phase * 207, 40, 20]} />
          <meshBasicMaterial
            color="#b8fff5"
            transparent
            opacity={(1 - phase) * 0.1}
            wireframe
            depthWrite={false}
          />
        </mesh>
      ))}
    </group>
  );
}

function BodyFrameAxes() {
  return (
    <>
      <Line
        points={[
          [0, 0.1, 0],
          [0, 0.1, -16],
        ]}
        color="#ec8f69"
      />
      <Line
        points={[
          [0, 0.1, 0],
          [12, 0.1, 0],
        ]}
        color="#66c7d3"
      />
      <mesh position={[0, 0.28, -1.8]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[2, 28, 48, 1, -Math.PI / 4, Math.PI / 2]} />
        <meshBasicMaterial color="#7fa7a0" transparent opacity={0.08} />
      </mesh>
    </>
  );
}

function RadarReturns({ frame }: { readonly frame: DemoRadarFrame }) {
  return frame.detections.map((point, index) => (
    <mesh
      key={`${frame.time_s}-${index}`}
      position={[
        point.position_radar_m[0],
        0.35 + point.position_radar_m[2],
        -point.position_radar_m[1],
      ]}
    >
      <sphereGeometry args={[radarPointRadius(point.power_db), 8, 8]} />
      <meshBasicMaterial
        color={radarPointColor(point.doppler_velocity_mps, point.power_db)}
      />
    </mesh>
  ));
}

function RoadContextLayer({
  path,
}: {
  readonly path: readonly [number, number, number][];
}) {
  const leftEdge = path.map<[number, number, number]>(([x, y, z]) => [
    x - 3.6,
    y + 0.015,
    z,
  ]);
  const rightEdge = path.map<[number, number, number]>(([x, y, z]) => [
    x + 3.6,
    y + 0.015,
    z,
  ]);
  return (
    <>
      <Line points={path} color="#20262d" lineWidth={15} />
      <Line points={path} color="#818a92" lineWidth={1} dashed dashScale={8} />
      <Line points={leftEdge} color="#b5b9b8" lineWidth={1.2} />
      <Line points={rightEdge} color="#b5b9b8" lineWidth={1.2} />
    </>
  );
}

function WorldGraphLayer({
  path,
  features,
  worldUpdated,
}: {
  readonly path: readonly [number, number, number][];
  readonly features: readonly DemoWorldFeature[];
  readonly worldUpdated: boolean;
}) {
  const leftEdge = path.map<[number, number, number]>(([x, y, z]) => [
    x - 3.2,
    y,
    z,
  ]);
  const rightEdge = path.map<[number, number, number]>(([x, y, z]) => [
    x + 3.2,
    y,
    z,
  ]);
  return (
    <>
      <Line points={path} color="#8a949f" lineWidth={1} dashed />
      <Line points={leftEdge} color="#4cb9ad" lineWidth={1.6} />
      <Line points={rightEdge} color="#4cb9ad" lineWidth={1.6} />
      {features.flatMap((feature) =>
        feature.geometry_xyz_m.map((point, index) => (
          <group
            key={`${feature.feature_id}-${index}`}
            position={[point[0], Math.max(0.28, point[2]), -point[1]]}
          >
            <mesh>
              <sphereGeometry args={[0.28, 12, 12]} />
              <meshStandardMaterial
                color={worldUpdated ? "#92e1d5" : "#a9b2ba"}
                emissive={worldUpdated ? "#396d66" : "#303942"}
                emissiveIntensity={0.45}
              />
            </mesh>
            <mesh>
              <sphereGeometry
                args={[0.4 + feature.confidence * 0.12, 12, 12]}
              />
              <meshBasicMaterial
                color="#8fcfc7"
                transparent
                opacity={0.08 + feature.confidence * 0.08}
                wireframe
              />
            </mesh>
          </group>
        )),
      )}
    </>
  );
}

export function DemoViewport(props: DemoViewportProps) {
  return (
    <div
      className="autonomy-demo__viewport"
      aria-label="Interactive radar and WorldGraph viewport"
      data-view-mode={props.viewMode}
      data-coordinate-frame={props.coordinateFrame}
    >
      <Canvas
        dpr={[1, 1.5]}
        gl={{ antialias: true, powerPreference: "high-performance" }}
      >
        <Scene {...props} />
      </Canvas>
      <div className="autonomy-demo__viewport-label">
        <span>76-81 GHZ FMCW</span>
        <span>{coordinateFrameLabel(props.coordinateFrame)}</span>
        <span>
          {props.viewMode === "bev" ? "ORTHOGRAPHIC BEV" : "PERSPECTIVE 3D"}
        </span>
        <span>CONFIGURABLE MULTI-HEAD SURROUND</span>
      </div>
      <p className="autonomy-demo__frame-description">
        {coordinateFrameDescription(props.coordinateFrame)}
      </p>
      <div className="autonomy-demo__meter-scale" aria-hidden="true">
        <span>-40 m</span>
        <span>0 m</span>
        <span>+40 m</span>
      </div>
    </div>
  );
}

function radarPointColor(
  velocityMps: number | null,
  powerDb: number | null,
): string {
  if (velocityMps === null) {
    if (powerDb === null) return "#6f7885";
    return powerDb >= 42 ? "#67d3cc" : powerDb >= 38 ? "#72aeb1" : "#55717a";
  }
  if (velocityMps < -0.5) return "#f08b62";
  if (velocityMps > 0.5) return "#6fa9dc";
  return "#67d3cc";
}

function radarPointRadius(powerDb: number | null): number {
  if (powerDb === null) return 0.17;
  return Math.min(0.34, Math.max(0.12, 0.12 + (powerDb - 32) * 0.012));
}

function coordinateFrameLabel(frame: DemoCoordinateFrame): string {
  if (frame === "sensor") return "SENSOR POLAR / RAW";
  if (frame === "body") return "BODY CARTESIAN / METERS";
  if (frame === "enu") return "LOCAL ENU / EGO COMPENSATED";
  return "PERSISTENT WORLDGRAPH";
}

function coordinateFrameDescription(frame: DemoCoordinateFrame): string {
  if (frame === "sensor") {
    return "Raw range and Doppler returns around the active radar arrangement.";
  }
  if (frame === "body") {
    return "Detections resolved against the vehicle axes and sensor mounts.";
  }
  if (frame === "enu") {
    return "Live observations stabilized in the local East-North-Up tangent plane.";
  }
  return "Persistent clustered landmarks and road boundaries after aggregation.";
}
