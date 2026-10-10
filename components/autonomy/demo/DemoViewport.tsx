"use client";

import {
  Line,
  OrbitControls,
  OrthographicCamera,
  PerspectiveCamera,
} from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";

import type {
  DemoRadarFrame,
  DemoCoordinateFrame,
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
}: DemoViewportProps) {
  const pose = nearestByTime(trajectory, timeSeconds);
  const frame = nearestByTime(radarFrames, timeSeconds);
  const vehicleEast = pose?.position_enu_m[0] ?? 0;
  const vehicleNorth = pose?.position_enu_m[1] ?? 0;
  const yaw = pose?.yaw_rad ?? 0;
  const stabilized =
    coordinateFrame === "enu" || coordinateFrame === "worldgraph";
  const showWorldGraph =
    coordinateFrame === "worldgraph" ||
    (coordinateFrame === "enu" && worldUpdated);
  const sceneEast = stabilized ? vehicleEast : 0;
  const sceneNorth = stabilized ? vehicleNorth : 0;
  const sceneYaw = stabilized ? yaw : 0;
  const cameraTarget: [number, number, number] = stabilized
    ? [vehicleEast, 0, -vehicleNorth]
    : [0, 0, 0];
  const path = useMemo(
    () =>
      trajectory.map<[number, number, number]>((sample) => [
        sample.position_enu_m[0],
        0.03,
        -sample.position_enu_m[1],
      ]),
    [trajectory],
  );

  return (
    <>
      <color attach="background" args={["#080a0d"]} />
      <ambientLight intensity={1.6} />
      <directionalLight position={[20, 40, 10]} intensity={2.2} />
      <gridHelper
        args={[120, 24, "#323844", "#171b22"]}
        position={[0, 0, -40]}
      />
      {stabilized && <Line points={path} color="#647083" lineWidth={1} />}
      {showWorldGraph &&
        features.flatMap((feature) =>
          feature.geometry_xyz_m.map((point, index) => (
            <group
              key={`${feature.feature_id}-${index}`}
              position={[point[0], Math.max(0.25, point[2]), -point[1]]}
            >
              <mesh>
                <sphereGeometry args={[0.24, 12, 12]} />
                <meshStandardMaterial
                  color="#a9d8d2"
                  emissive="#4d7772"
                  emissiveIntensity={0.45}
                />
              </mesh>
              <mesh>
                <sphereGeometry
                  args={[0.35 + feature.confidence * 0.12, 12, 12]}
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
      <group
        position={[sceneEast, 0.55, -sceneNorth]}
        rotation={[0, -sceneYaw, 0]}
      >
        {coordinateFrame === "sensor" ? (
          <mesh rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.28, 0.28, 0.8, 18]} />
            <meshStandardMaterial color="#e7e3da" roughness={0.4} />
          </mesh>
        ) : (
          <>
            <mesh>
              <boxGeometry args={[2, 0.7, 4.2]} />
              <meshStandardMaterial color="#e7e3da" roughness={0.55} />
            </mesh>
            <mesh>
              <boxGeometry args={[2.3, 1.25, 4.6]} />
              <meshBasicMaterial
                color="#d99173"
                transparent
                opacity={0.75}
                wireframe
              />
            </mesh>
          </>
        )}
        {coordinateFrame === "sensor" &&
          [10, 20, 30].map((radius) => (
            <mesh key={radius} rotation={[-Math.PI / 2, 0, 0]}>
              <ringGeometry args={[radius - 0.04, radius, 64]} />
              <meshBasicMaterial color="#52616b" transparent opacity={0.5} />
            </mesh>
          ))}
        <mesh position={[0, 0.32, -1.8]} rotation={[-Math.PI / 2, 0, 0]}>
          <coneGeometry
            args={[18, 38, 48, 1, true, -Math.PI / 4, Math.PI / 2]}
          />
          <meshBasicMaterial
            color="#7fa7a0"
            transparent
            opacity={0.075}
            wireframe
          />
        </mesh>
        {frame?.detections.map((point, index) => (
          <mesh
            key={`${frame.time_s}-${index}`}
            position={[
              point.position_radar_m[0],
              0.35 + point.position_radar_m[2],
              -point.position_radar_m[1],
            ]}
          >
            <sphereGeometry args={[0.17, 8, 8]} />
            <meshBasicMaterial
              color={dopplerColor(point.doppler_velocity_mps)}
            />
          </mesh>
        ))}
      </group>
      {viewMode === "bev" ? (
        <OrthographicCamera
          makeDefault
          position={[cameraTarget[0], 110, cameraTarget[2]]}
          zoom={7.5}
          near={0.1}
          far={400}
          onUpdate={(camera) => camera.lookAt(...cameraTarget)}
        />
      ) : (
        <PerspectiveCamera
          makeDefault
          position={[cameraTarget[0] + 34, 38, cameraTarget[2] + 42]}
          fov={42}
          near={0.1}
          far={400}
          onUpdate={(camera) => camera.lookAt(...cameraTarget)}
        />
      )}
      <OrbitControls
        makeDefault
        enableDamping
        enableRotate={viewMode === "perspective"}
        minDistance={18}
        maxDistance={130}
        target={cameraTarget}
      />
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
      </div>
      <div className="autonomy-demo__meter-scale" aria-hidden="true">
        <span>-40 m</span>
        <span>0 m</span>
        <span>+40 m</span>
      </div>
    </div>
  );
}

function dopplerColor(velocityMps: number): string {
  if (velocityMps < -0.5) return "#f08b62";
  if (velocityMps > 0.5) return "#6fa9dc";
  return "#67d3cc";
}

function coordinateFrameLabel(frame: DemoCoordinateFrame): string {
  if (frame === "sensor") return "SENSOR POLAR / RAW";
  if (frame === "body") return "BODY CARTESIAN / METERS";
  if (frame === "enu") return "LOCAL ENU / METERS";
  return "PERSISTENT WORLDGRAPH";
}
