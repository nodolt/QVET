"use client";

import { Line, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";

import type {
  DemoRadarFrame,
  DemoTrajectorySample,
  DemoWorldFeature,
} from "./types";

interface DemoViewportProps {
  timeSeconds: number;
  trajectory: readonly DemoTrajectorySample[];
  radarFrames: readonly DemoRadarFrame[];
  features: readonly DemoWorldFeature[];
  worldUpdated: boolean;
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
}: DemoViewportProps) {
  const pose = nearestByTime(trajectory, timeSeconds);
  const frame = nearestByTime(radarFrames, timeSeconds);
  const vehicleEast = pose?.position_enu_m[0] ?? 0;
  const vehicleNorth = pose?.position_enu_m[1] ?? 0;
  const yaw = pose?.yaw_rad ?? 0;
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
      <Line points={path} color="#647083" lineWidth={1} />
      {worldUpdated &&
        features.flatMap((feature) =>
          feature.geometry_xyz_m.map((point, index) => (
            <mesh
              key={`${feature.feature_id}-${index}`}
              position={[point[0], Math.max(0.25, point[2]), -point[1]]}
            >
              <sphereGeometry args={[0.28, 12, 12]} />
              <meshStandardMaterial
                color="#f2efe8"
                emissive="#7d897b"
                emissiveIntensity={0.35}
              />
            </mesh>
          )),
        )}
      <group
        position={[vehicleEast, 0.55, -vehicleNorth]}
        rotation={[0, -yaw, 0]}
      >
        <mesh>
          <boxGeometry args={[2, 0.7, 4.2]} />
          <meshStandardMaterial color="#e7e3da" roughness={0.55} />
        </mesh>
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
              color={point.doppler_velocity_mps < -0.5 ? "#d99173" : "#7fa7a0"}
            />
          </mesh>
        ))}
      </group>
      <OrbitControls
        makeDefault
        enableDamping
        minDistance={18}
        maxDistance={130}
        target={[0, 0, -42]}
      />
    </>
  );
}

export function DemoViewport(props: DemoViewportProps) {
  return (
    <div
      className="autonomy-demo__viewport"
      aria-label="Interactive radar and WorldGraph viewport"
    >
      <Canvas
        dpr={[1, 1.5]}
        camera={{ position: [34, 52, 38], fov: 42, near: 0.1, far: 400 }}
        gl={{ antialias: true, powerPreference: "high-performance" }}
      >
        <Scene {...props} />
      </Canvas>
      <div className="autonomy-demo__viewport-label">
        <span>76-81 GHZ FMCW</span>
        <span>LOCAL ENU / METERS</span>
      </div>
    </div>
  );
}
