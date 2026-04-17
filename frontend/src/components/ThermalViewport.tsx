"use client";

import { Suspense, useEffect, useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls, useGLTF } from "@react-three/drei";
import * as THREE from "three";
import { useThermalStore } from "@/store/thermal-store";

function ResultMesh({ url }: { url: string }) {
  const { scene } = useGLTF(url);
  const visibility = useThermalStore((s) => s.regionVisibility);
  const opacity = useThermalStore((s) => s.regionOpacity);

  const regionMeshes = useMemo(() => {
    const map: Record<string, THREE.Mesh[]> = {};
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        const meshUserData = mesh.userData as Record<string, unknown>;
        // three.js GLTFLoader stores per-primitive `extras` on geometry.userData,
        // not on the mesh — older paths kept here for safety with future loaders.
        const geomUserData = (mesh.geometry?.userData ?? {}) as Record<string, unknown>;
        const regionId =
          (geomUserData?.region as string | undefined) ??
          (meshUserData?.region as string | undefined) ??
          ((meshUserData?.gltfExtensions as Record<string, unknown> | undefined)
            ?.region as string | undefined) ??
          ((meshUserData?.extras as Record<string, unknown> | undefined)
            ?.region as string | undefined);
        const material = new THREE.MeshStandardMaterial({
          vertexColors: true,
          metalness: 0.0,
          roughness: 0.6,
          side: THREE.DoubleSide,
        });
        mesh.material = material;
        if (regionId) {
          meshUserData.region = regionId;
          (map[regionId] ||= []).push(mesh);
        }
      }
    });
    return map;
  }, [scene]);

  useEffect(() => {
    for (const [rid, meshes] of Object.entries(regionMeshes)) {
      const visible = visibility[rid] ?? true;
      const op = opacity[rid] ?? 1;
      meshes.forEach((m) => {
        m.visible = visible;
        const mat = m.material as THREE.MeshStandardMaterial;
        mat.transparent = op < 1;
        mat.opacity = op;
        mat.depthWrite = op >= 1;  // let hidden surfaces show through ghosts
        mat.needsUpdate = true;
      });
    }
  }, [regionMeshes, visibility, opacity]);

  return <primitive object={scene} />;
}

function PreviewMesh({ url }: { url: string }) {
  const { scene } = useGLTF(url);
  const visibility = useThermalStore((s) => s.regionVisibility);
  const opacity = useThermalStore((s) => s.regionOpacity);

  const regionMeshes = useMemo(() => {
    const map: Record<string, THREE.Mesh[]> = {};
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        const geomUserData = (mesh.geometry?.userData ?? {}) as Record<string, unknown>;
        const meshUserData = mesh.userData as Record<string, unknown>;
        const regionId =
          (geomUserData?.region as string | undefined) ??
          (meshUserData?.region as string | undefined);
        mesh.material = new THREE.MeshStandardMaterial({
          color: 0x8080a0, metalness: 0.1, roughness: 0.7, side: THREE.DoubleSide,
        });
        if (regionId) {
          meshUserData.region = regionId;
          (map[regionId] ||= []).push(mesh);
        }
      }
    });
    return map;
  }, [scene]);

  useEffect(() => {
    for (const [rid, meshes] of Object.entries(regionMeshes)) {
      const visible = visibility[rid] ?? true;
      const op = opacity[rid] ?? 1;
      meshes.forEach((m) => {
        m.visible = visible;
        const mat = m.material as THREE.MeshStandardMaterial;
        mat.transparent = op < 1;
        mat.opacity = op;
        mat.depthWrite = op >= 1;
        mat.needsUpdate = true;
      });
    }
  }, [regionMeshes, visibility, opacity]);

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
