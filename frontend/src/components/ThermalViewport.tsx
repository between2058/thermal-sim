"use client";

import { Suspense, useEffect, useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, useGLTF } from "@react-three/drei";
import * as THREE from "three";
import { useThermalStore } from "@/store/thermal-store";

function ResultMesh({ url }: { url: string }) {
  const { scene } = useGLTF(url);
  const visibility = useThermalStore((s) => s.regionVisibility);

  const regionMeshes = useMemo(() => {
    const map: Record<string, THREE.Mesh[]> = {};
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        const userData = mesh.userData as Record<string, unknown>;
        const regionId =
          (userData?.region as string | undefined) ??
          ((userData?.gltfExtensions as Record<string, unknown> | undefined)
            ?.region as string | undefined) ??
          ((userData?.extras as Record<string, unknown> | undefined)
            ?.region as string | undefined);
        const material = new THREE.MeshStandardMaterial({
          vertexColors: true,
          metalness: 0.0,
          roughness: 0.6,
          side: THREE.DoubleSide,
        });
        mesh.material = material;
        if (regionId) {
          userData.region = regionId;
          (map[regionId] ||= []).push(mesh);
        }
      }
    });
    return map;
  }, [scene]);

  useEffect(() => {
    for (const [rid, meshes] of Object.entries(regionMeshes)) {
      const visible = visibility[rid] ?? true;
      meshes.forEach((m) => { m.visible = visible; });
    }
  }, [regionMeshes, visibility]);

  return <primitive object={scene} />;
}

function PreviewMesh({ url }: { url: string }) {
  const { scene } = useGLTF(url);
  useEffect(() => {
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        (obj as THREE.Mesh).material = new THREE.MeshStandardMaterial({
          color: 0x8080a0, metalness: 0.1, roughness: 0.7, side: THREE.DoubleSide,
        });
      }
    });
  }, [scene]);
  return <primitive object={scene} />;
}

export default function ThermalViewport() {
  const resultUrl = useThermalStore((s) => s.resultUrl);
  const previewUrl = useThermalStore((s) => s.previewUrl);

  return (
    <Canvas
      camera={{ position: [3, 2, 3], fov: 45 }}
      style={{ background: "#1a1a2e" }}
    >
      <ambientLight intensity={0.6} />
      <directionalLight position={[5, 5, 5]} intensity={0.7} />
      <directionalLight position={[-5, -3, -5]} intensity={0.3} />
      <Suspense fallback={null}>
        {resultUrl ? (
          <ResultMesh url={resultUrl} />
        ) : previewUrl ? (
          <PreviewMesh url={previewUrl} />
        ) : null}
      </Suspense>
      <OrbitControls makeDefault />
    </Canvas>
  );
}
