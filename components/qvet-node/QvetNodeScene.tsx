"use client";

import {
  Environment,
  Html,
  Lightformer,
  OrbitControls,
  PerformanceMonitor,
  useGLTF,
  useProgress,
} from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";

import type { LiveRadarTarget } from "@/components/shared/useLiveRadarFeed";
import { siteContent } from "@/content/site-content";

type OrbitControlsImpl = React.ComponentRef<typeof OrbitControls>;

type SceneCommand = {
  action: "left" | "right" | "zoomIn" | "zoomOut" | "reset";
  nonce: number;
};

type QvetNodeSceneProps = {
  isVisible: boolean;
  command: SceneCommand;
  tier: "desktop" | "mobile";
  onCameraDistanceChange: (distance: number) => void;
  onFailure: () => void;
  onReady: () => void;
  radarTargets: readonly LiveRadarTarget[];
};

function ModelLoader() {
  const { progress } = useProgress();

  return (
    <Html center>
      <div
        className="node-canvas-loader"
        role="status"
        aria-label={`${siteContent.systemOverview.model.loading} ${Math.round(progress)} percent`}
      >
        <span />
        {siteContent.systemOverview.model.loading} {Math.round(progress)}%
      </div>
    </Html>
  );
}

function NodeModel({
  tier,
  onReady,
}: {
  tier: "desktop" | "mobile";
  onReady: () => void;
}) {
  const modelUrl =
    tier === "mobile"
      ? "/qvet-node-mobile-v1.glb"
      : "/qvet-node-desktop-v1.glb";
  const { scene } = useGLTF(modelUrl);

  const { model, materials } = useMemo(() => {
    const clone = scene.clone(true);
    const clonedMaterials: THREE.Material[] = [];

    clone.traverse((object) => {
      if (!(object instanceof THREE.Mesh)) return;

      const sourceMaterials = Array.isArray(object.material)
        ? object.material
        : [object.material];
      const nextMaterials = sourceMaterials.map((sourceMaterial) => {
        const material = sourceMaterial.clone();
        clonedMaterials.push(material);

        if (material instanceof THREE.MeshStandardMaterial) {
          material.envMapIntensity = 0.72;
          material.emissiveIntensity = 1.35;
          if (material.map) material.map.colorSpace = THREE.SRGBColorSpace;
          if (material.emissiveMap) {
            material.emissiveMap.colorSpace = THREE.SRGBColorSpace;
          }
          if (material.normalMap) {
            material.normalMap.colorSpace = THREE.NoColorSpace;
          }
          if (material.metalnessMap) {
            material.metalnessMap.colorSpace = THREE.NoColorSpace;
          }
          if (material.roughnessMap) {
            material.roughnessMap.colorSpace = THREE.NoColorSpace;
          }
          material.needsUpdate = true;
        }

        return material;
      });

      object.material = Array.isArray(object.material)
        ? nextMaterials
        : nextMaterials[0]!;
    });

    return { model: clone, materials: clonedMaterials };
  }, [scene]);

  useEffect(
    () => () => materials.forEach((material) => material.dispose()),
    [materials],
  );
  useEffect(onReady, [onReady]);

  return (
    <group scale={1.3} rotation={[0.04, -0.28, 0]}>
      <primitive object={model} />
    </group>
  );
}

function ContextLossGuard({ onFailure }: { onFailure: () => void }) {
  const { gl } = useThree();

  useEffect(() => {
    const canvas = gl.domElement;
    const handleContextLost = (event: Event) => {
      event.preventDefault();
      onFailure();
    };

    canvas.addEventListener("webglcontextlost", handleContextLost);
    return () =>
      canvas.removeEventListener("webglcontextlost", handleContextLost);
  }, [gl, onFailure]);

  return null;
}

function RadarTargetCloud({
  targets,
}: {
  targets: readonly LiveRadarTarget[];
}) {
  return (
    <group>
      {targets.slice(0, 24).map((target) => (
        <mesh
          key={target.targetId}
          position={[target.x / 18, target.z / 8 - 0.75, target.y / 18]}
        >
          <sphereGeometry args={[0.035, 8, 8]} />
          <meshBasicMaterial color="#ffffff" transparent opacity={0.82} />
        </mesh>
      ))}
    </group>
  );
}

function Scene({
  isVisible,
  command,
  tier,
  onCameraDistanceChange,
  onFailure,
  onReady,
  radarTargets,
}: {
  isVisible: boolean;
  command: SceneCommand;
  tier: "desktop" | "mobile";
  onCameraDistanceChange: (distance: number) => void;
  onFailure: () => void;
  onReady: () => void;
  radarTargets: readonly LiveRadarTarget[];
}) {
  const controlsRef = useRef<OrbitControlsImpl>(null);
  const [isDragging, setIsDragging] = useState(false);
  const { invalidate, setFrameloop } = useThree();

  useEffect(() => {
    setFrameloop(isVisible ? "always" : "demand");
    invalidate();
  }, [invalidate, isVisible, setFrameloop]);

  useEffect(() => {
    if (!command.nonce || !controlsRef.current) return;

    const controls = controlsRef.current;

    if (command.action === "reset") {
      controls.reset();
    } else if (command.action === "zoomIn") {
      const offset = controls.object.position.clone().sub(controls.target);
      offset.setLength(
        THREE.MathUtils.clamp(
          offset.length() / 1.2,
          controls.minDistance,
          controls.maxDistance,
        ),
      );
      controls.object.position.copy(controls.target).add(offset);
      controls.update();
    } else if (command.action === "zoomOut") {
      const offset = controls.object.position.clone().sub(controls.target);
      offset.setLength(
        THREE.MathUtils.clamp(
          offset.length() * 1.2,
          controls.minDistance,
          controls.maxDistance,
        ),
      );
      controls.object.position.copy(controls.target).add(offset);
      controls.update();
    } else {
      const direction = command.action === "left" ? -1 : 1;
      controls.setAzimuthalAngle(
        controls.getAzimuthalAngle() + direction * 0.3,
      );
      controls.update();
    }
    onCameraDistanceChange(controls.getDistance());
    invalidate();
  }, [command, invalidate, onCameraDistanceChange]);

  return (
    <>
      <ContextLossGuard onFailure={onFailure} />
      <ambientLight intensity={0.22} />
      <directionalLight position={[4, 5, 6]} intensity={1.65} color="#ffffff" />
      <directionalLight
        position={[-4, 0.5, -3]}
        intensity={0.38}
        color="#b7bcc2"
      />
      <pointLight position={[0, -2, 2.5]} intensity={0.28} color="#d8d8d8" />

      <Environment resolution={64}>
        <Lightformer
          form="rect"
          intensity={1.8}
          color="#ffffff"
          position={[0, 4, 5]}
          scale={[4, 1, 1]}
        />
        <Lightformer
          form="rect"
          intensity={0.75}
          color="#90949a"
          position={[-4, 0, 1]}
          rotation={[0, Math.PI / 2, 0]}
          scale={[3, 1, 1]}
        />
        <Lightformer
          form="ring"
          intensity={0.45}
          color="#ffffff"
          position={[0, -3, -2]}
          scale={2}
        />
      </Environment>

      <Suspense fallback={<ModelLoader />}>
        <NodeModel tier={tier} onReady={onReady} />
      </Suspense>
      <RadarTargetCloud targets={radarTargets} />

      <OrbitControls
        ref={controlsRef}
        makeDefault
        enablePan={false}
        enableZoom={false}
        enableDamping
        dampingFactor={0.065}
        minDistance={3.1}
        maxDistance={6}
        minPolarAngle={Math.PI * 0.42}
        maxPolarAngle={Math.PI * 0.58}
        autoRotate={isVisible && !isDragging}
        autoRotateSpeed={0.72}
        onStart={() => setIsDragging(true)}
        onEnd={() => setIsDragging(false)}
        onChange={() => invalidate()}
      />
    </>
  );
}

export function QvetNodeScene({
  isVisible,
  command,
  tier,
  onCameraDistanceChange,
  onFailure,
  onReady,
  radarTargets,
}: QvetNodeSceneProps) {
  const [dpr, setDpr] = useState<[number, number]>(() =>
    tier === "mobile" ? [1, 1.15] : [1, 1.5],
  );

  return (
    <Canvas
      className="node-canvas"
      dpr={dpr}
      camera={{
        position: [3.35, 1.45, 4.2],
        fov: 31,
        near: 0.1,
        far: 100,
      }}
      gl={{
        alpha: true,
        antialias: dpr[1] > 1,
        powerPreference: "high-performance",
        toneMapping: THREE.ACESFilmicToneMapping,
        toneMappingExposure: 1.05,
        outputColorSpace: THREE.SRGBColorSpace,
      }}
      role="img"
      aria-label="Interactive three-dimensional view of the QVET Node"
    >
      <PerformanceMonitor onDecline={() => setDpr([1, 1])}>
        <Scene
          isVisible={isVisible}
          command={command}
          tier={tier}
          onCameraDistanceChange={onCameraDistanceChange}
          onFailure={onFailure}
          onReady={onReady}
          radarTargets={radarTargets}
        />
      </PerformanceMonitor>
    </Canvas>
  );
}
