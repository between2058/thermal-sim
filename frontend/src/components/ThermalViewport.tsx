"use client";

import { OrbitControls, useGLTF } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { useThermalStore } from "@/store/thermal-store";

interface TooltipData {
  x: number;
  y: number;
  temperature: number;
}

export default function ThermalViewport() {
  const [tooltip, setTooltip] = useState<TooltipData | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  return (
    <div ref={containerRef} className="relative w-full h-full">
      <Canvas
        camera={{ position: [0.3, 0.3, 0.3], fov: 45 }}
        gl={{ preserveDrawingBuffer: true, antialias: true }}
        style={{ background: "#1a1a2e" }}
        id="thermal-canvas"
      >
        <ambientLight intensity={0.6} />
        <directionalLight position={[5, 5, 5]} intensity={0.8} />
        <directionalLight position={[-3, -3, 2]} intensity={0.3} />
        <SceneContent onTooltip={setTooltip} />
        <OrbitControls makeDefault enableDamping dampingFactor={0.1} />
      </Canvas>

      {tooltip && (
        <div
          className="absolute pointer-events-none glass px-3 py-1.5 text-sm"
          style={{ left: tooltip.x + 12, top: tooltip.y - 12 }}
        >
          {tooltip.temperature.toFixed(1)} °C
        </div>
      )}
    </div>
  );
}

function SceneContent({
  onTooltip,
}: {
  onTooltip: (data: TooltipData | null) => void;
}) {
  const previewUrl = useThermalStore((s) => s.previewUrl);
  const resultUrl = useThermalStore((s) => s.resultUrl);

  const url = resultUrl || previewUrl;

  if (!url) {
    return <EmptyScene />;
  }

  return (
    <>
      <MeshModel
        url={url}
        isResult={!!resultUrl}
        onTooltip={onTooltip}
      />
      <AutoFit url={url} />
    </>
  );
}

function EmptyScene() {
  return (
    <mesh>
      <boxGeometry args={[0.15, 0.15, 0.05]} />
      <meshStandardMaterial color="#334155" wireframe />
    </mesh>
  );
}

function MeshModel({
  url,
  isResult,
  onTooltip,
}: {
  url: string;
  isResult: boolean;
  onTooltip: (data: TooltipData | null) => void;
}) {
  const { scene } = useGLTF(url);
  const meshRef = useRef<THREE.Group>(null);

  const clonedScene = useMemo(() => {
    const clone = scene.clone(true);

    clone.traverse((child) => {
      if (child instanceof THREE.Mesh) {
        if (isResult) {
          child.material = new THREE.MeshStandardMaterial({
            vertexColors: true,
            roughness: 0.6,
            metalness: 0.2,
          });
        } else {
          child.material = new THREE.MeshStandardMaterial({
            color: "#7c3aed",
            wireframe: true,
            transparent: true,
            opacity: 0.7,
          });
        }
      }
    });

    return clone;
  }, [scene, isResult]);

  const handleClick = useCallback(
    (event: any) => {
      if (!isResult) return;

      const mesh = event.object as THREE.Mesh;
      if (mesh.geometry.attributes.color) {
        const colorAttr = mesh.geometry.attributes.color;
        const face = mesh.geometry.index;
        if (face && event.faceIndex !== undefined) {
          const idx = face.getX(event.faceIndex * 3);
          const r = colorAttr.getX(idx);
          const resultMeta = useThermalStore.getState().resultMeta;
          if (resultMeta) {
            const tRange = resultMeta.t_max - resultMeta.t_min;
            const tApprox = resultMeta.t_min + r * tRange;
            onTooltip({
              x: event.clientX ?? 0,
              y: event.clientY ?? 0,
              temperature: tApprox,
            });
          }
        }
      }
    },
    [isResult, onTooltip]
  );

  return (
    <group ref={meshRef} onClick={handleClick}>
      <primitive object={clonedScene} />
    </group>
  );
}

function AutoFit({ url }: { url: string }) {
  const { camera } = useThree();
  const { scene: gltfScene } = useGLTF(url);

  useEffect(() => {
    const box = new THREE.Box3().setFromObject(gltfScene);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z);
    const dist = maxDim * 2;

    (camera as THREE.PerspectiveCamera).position.set(
      center.x + dist * 0.6,
      center.y + dist * 0.4,
      center.z + dist * 0.6
    );
    camera.lookAt(center);
    (camera as THREE.PerspectiveCamera).near = maxDim * 0.01;
    (camera as THREE.PerspectiveCamera).far = maxDim * 100;
    camera.updateProjectionMatrix();
  }, [camera, gltfScene, url]);

  return null;
}
