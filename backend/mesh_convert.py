"""Convert USD/GLB/STL meshes to repaired STL with face groups."""

import logging
import os
from pathlib import Path

import numpy as np
import trimesh

from .region_discovery import DiscoveredRegion
from .usd_materials import is_lookdev_prim

logger = logging.getLogger(__name__)


def load_mesh(file_path: str) -> trimesh.Trimesh:
    """Load a mesh from USD, GLB, or STL file and return a single trimesh."""
    ext = Path(file_path).suffix.lower()

    if ext in (".usd", ".usda", ".usdc"):
        return _load_usd(file_path)
    elif ext in (".glb", ".gltf"):
        return _load_glb(file_path)
    elif ext == ".stl":
        return trimesh.load(file_path, force="mesh")
    else:
        raise ValueError(f"Unsupported format: {ext}")


def _load_usd(file_path: str) -> trimesh.Trimesh:
    """Extract geometry from a USD stage, merge all mesh prims."""
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(file_path)
    meshes = []

    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue

        usd_mesh = UsdGeom.Mesh(prim)
        points = np.array(usd_mesh.GetPointsAttr().Get(), dtype=np.float64)
        face_vertex_counts = np.array(
            usd_mesh.GetFaceVertexCountsAttr().Get(), dtype=np.int32
        )
        face_vertex_indices = np.array(
            usd_mesh.GetFaceVertexIndicesAttr().Get(), dtype=np.int32
        )

        faces = []
        idx = 0
        for count in face_vertex_counts:
            if count == 3:
                faces.append(face_vertex_indices[idx : idx + 3])
            elif count > 3:
                for i in range(1, count - 1):
                    faces.append(
                        [
                            face_vertex_indices[idx],
                            face_vertex_indices[idx + i],
                            face_vertex_indices[idx + i + 1],
                        ]
                    )
            idx += count

        if len(faces) > 0:
            mesh = trimesh.Trimesh(vertices=points, faces=np.array(faces))
            xform = UsdGeom.Xformable(prim)
            world_transform = xform.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            mat = np.array(world_transform, dtype=np.float64)
            mesh.apply_transform(mat)
            meshes.append(mesh)
            logger.info(f"Extracted mesh prim: {prim.GetPath()} ({len(faces)} tris)")

    if not meshes:
        raise ValueError("No mesh prims found in USD file")

    combined = trimesh.util.concatenate(meshes)
    logger.info(
        f"Combined {len(meshes)} prims: {len(combined.vertices)} verts, "
        f"{len(combined.faces)} faces"
    )
    return combined


def _load_glb(file_path: str) -> trimesh.Trimesh:
    """Load a GLB file and merge all meshes."""
    scene = trimesh.load(file_path)
    if isinstance(scene, trimesh.Trimesh):
        return scene
    if isinstance(scene, trimesh.Scene):
        meshes = [g for g in scene.geometry.values() if isinstance(g, trimesh.Trimesh)]
        if not meshes:
            raise ValueError("No triangle meshes found in GLB file")
        return trimesh.util.concatenate(meshes)
    raise ValueError(f"Unexpected trimesh result type: {type(scene)}")


def repair_mesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Apply basic mesh repairs. Skips expensive operations on large meshes."""
    face_count = len(mesh.faces)
    logger.info(f"Repairing mesh with {face_count} faces...")

    # For large meshes (>500k faces), skip expensive graph-based repairs
    # (fix_normals uses networkx face adjacency which is very slow)
    if face_count < 500_000:
        trimesh.repair.fix_normals(mesh)
        trimesh.repair.fix_inversion(mesh)
        trimesh.repair.fill_holes(mesh)
    else:
        logger.info("Large mesh — skipping graph-based repairs for performance")

    mesh.merge_vertices()

    # Filter degenerate faces (zero-area)
    mask = mesh.nondegenerate_faces()
    if not mask.all():
        removed = (~mask).sum()
        mesh.update_faces(mask)
        logger.info(f"Removed {removed} degenerate faces")

    # Decimate large meshes for faster meshing (thermal sim doesn't need render-quality detail)
    max_faces = 200_000
    if len(mesh.faces) > max_faces:
        ratio = max_faces / len(mesh.faces)
        logger.info(
            f"Decimating from {len(mesh.faces)} to ~{max_faces} faces (ratio={ratio:.3f})"
        )
        reduction = 1.0 - ratio  # e.g. 0.84 means remove 84% of faces
        mesh = mesh.simplify_quadric_decimation(reduction)
        logger.info(f"After decimation: {len(mesh.faces)} faces")

    logger.info(
        f"After repair: {len(mesh.vertices)} verts, {len(mesh.faces)} faces, "
        f"watertight={mesh.is_watertight}"
    )
    return mesh


def split_face_groups(
    mesh: trimesh.Trimesh,
) -> dict[str, np.ndarray]:
    """Split mesh faces into groups by normal direction: bottom, top, sides."""
    normals = mesh.face_normals
    threshold = 0.7
    bottom_mask = normals[:, 2] < -threshold
    top_mask = normals[:, 2] > threshold
    sides_mask = ~bottom_mask & ~top_mask

    groups = {}
    if np.any(bottom_mask):
        groups["bottom"] = np.where(bottom_mask)[0]
    if np.any(top_mask):
        groups["top"] = np.where(top_mask)[0]
    if np.any(sides_mask):
        groups["sides"] = np.where(sides_mask)[0]

    for name, indices in groups.items():
        logger.info(f"Face group '{name}': {len(indices)} faces")

    return groups


def export_stl(mesh: trimesh.Trimesh, output_path: str) -> str:
    """Export mesh to binary STL."""
    mesh.export(output_path, file_type="stl")
    logger.info(f"Exported STL: {output_path} ({os.path.getsize(output_path)} bytes)")
    return output_path


def export_preview_glb(mesh: trimesh.Trimesh, output_path: str) -> str:
    """Export mesh as GLB for Three.js preview (no vertex colors)."""
    mesh.export(output_path, file_type="glb")
    logger.info(f"Exported preview GLB: {output_path}")
    return output_path


def get_mesh_bounds(mesh: trimesh.Trimesh) -> dict:
    """Return mesh bounding box info for blockMesh generation."""
    bounds = mesh.bounds
    extents = mesh.extents
    centroid = mesh.centroid

    return {
        "min": bounds[0].tolist(),
        "max": bounds[1].tolist(),
        "extents": extents.tolist(),
        "centroid": centroid.tolist(),
    }


def load_mesh_scene(path: str) -> trimesh.Scene:
    """Load a file preserving per-prim grouping (USD/GLB) as a trimesh Scene.

    USD is routed through pxr because trimesh has no native USD reader.
    Each Mesh prim becomes a scene geometry keyed on its prim path so
    downstream `_concat_prims` and region discovery can look it up.
    """
    ext = Path(path).suffix.lower()
    if ext in {".usd", ".usda", ".usdc"}:
        return _load_usd_scene(path)

    obj = trimesh.load(path, force="scene", process=False)
    if isinstance(obj, trimesh.Trimesh):
        scene = trimesh.Scene()
        scene.add_geometry(obj, node_name="/Root/mesh", geom_name="mesh")
        return scene
    return obj


def _load_usd_scene(path: str) -> trimesh.Scene:
    """Traverse a USD stage and build a trimesh Scene with per-prim grouping."""
    import re as _re
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(path)
    if stage is None:
        raise ValueError(f"Could not open USD stage: {path}")

    scene = trimesh.Scene()
    time = Usd.TimeCode.Default()
    seen_geom_names: set[str] = set()

    for prim in stage.Traverse():
        if prim.GetTypeName() != "Mesh":
            continue
        if is_lookdev_prim(str(prim.GetPath())):
            continue
        mesh = UsdGeom.Mesh(prim)
        raw_points = mesh.GetPointsAttr().Get(time)
        counts = mesh.GetFaceVertexCountsAttr().Get(time)
        indices = mesh.GetFaceVertexIndicesAttr().Get(time)
        if raw_points is None or counts is None or indices is None:
            continue
        points = np.array([(p[0], p[1], p[2]) for p in raw_points], dtype=np.float64)
        if len(points) == 0 or len(indices) == 0:
            continue

        # Apply the prim's local-to-world transform so multiple prims sit in
        # a common coordinate frame (skipping this leaves every prim at origin).
        try:
            xform = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(time)
            mat = np.array([[xform[r][c] for c in range(4)] for r in range(4)],
                           dtype=np.float64)
            # USD matrices are column-major in math but row-major in python API;
            # transforming a point is p_world = p_local @ M (row vector form).
            homogeneous = np.column_stack([points, np.ones(len(points))])
            points = (homogeneous @ mat)[:, :3]
        except Exception:
            pass  # leave points in local frame if xform lookup fails

        # Fan-triangulate polygonal faces (n-gons → n-2 triangles).
        tris: list[list[int]] = []
        cursor = 0
        for n in counts:
            base = indices[cursor]
            for k in range(1, int(n) - 1):
                tris.append([base, indices[cursor + k], indices[cursor + k + 1]])
            cursor += int(n)
        if not tris:
            continue
        faces = np.array(tris, dtype=np.int64)

        tm = trimesh.Trimesh(vertices=points, faces=faces, process=False)

        prim_path = str(prim.GetPath())
        leaf = _re.sub(r"[^A-Za-z0-9_]+", "_",
                       prim_path.rstrip("/").split("/")[-1]) or "mesh"
        # Avoid collisions when two prims share a leaf name.
        geom_name = leaf
        suffix = 2
        while geom_name in seen_geom_names:
            geom_name = f"{leaf}_{suffix}"
            suffix += 1
        seen_geom_names.add(geom_name)

        scene.add_geometry(tm, node_name=prim_path, geom_name=geom_name)

    if not scene.geometry:
        raise ValueError(f"No usable Mesh prims found in USD stage: {path}")
    return scene


def _concat_prims(scene: trimesh.Scene, prim_paths: list[str]) -> trimesh.Trimesh:
    """Pull named nodes out of a scene and merge into a single trimesh."""
    meshes = []
    graph = scene.graph
    for prim in prim_paths:
        geom_name = None
        if prim in graph.nodes:
            data = graph[prim]
            geom_name = data[1] if data else None
        if geom_name is None:
            leaf = prim.rstrip("/").split("/")[-1]
            if leaf in scene.geometry:
                geom_name = leaf
        if geom_name and geom_name in scene.geometry:
            meshes.append(scene.geometry[geom_name])
    if not meshes:
        raise ValueError(f"No geometry found for prim paths: {prim_paths}")
    return trimesh.util.concatenate(meshes)


def export_preview_multi_region_glb(
    scene: trimesh.Scene,
    regions: list[DiscoveredRegion],
    output_path: str,
) -> None:
    """Multi-primitive GLB with `extras.region` per primitive (no vertex colors).

    Lets the frontend hide/ghost regions before the sim runs. We deliberately
    skip COLOR_0 so the frontend can pick a neutral preview material.
    """
    import struct
    import json as _json

    primitives_data: list[tuple[str, np.ndarray, np.ndarray]] = []
    for region in regions:
        try:
            merged = _concat_prims(scene, region.prim_paths)
        except ValueError:
            continue
        verts = np.asarray(merged.vertices, dtype=np.float32)
        faces = np.asarray(merged.faces, dtype=np.uint32)
        if len(verts) == 0 or len(faces) == 0:
            continue
        primitives_data.append((region.id, verts, faces))

    if not primitives_data:
        trimesh.Scene().export(output_path, file_type="glb")
        return

    buf = bytearray()
    buffer_views: list[dict] = []
    accessors: list[dict] = []
    primitives: list[dict] = []

    def _bv(data: bytes, target: int) -> int:
        offset = len(buf)
        buf.extend(data)
        pad = (4 - len(buf) % 4) % 4
        buf.extend(b"\x00" * pad)
        buffer_views.append({"buffer": 0, "byteOffset": offset,
                             "byteLength": len(data), "target": target})
        return len(buffer_views) - 1

    for rid, verts, faces in primitives_data:
        idx = faces.ravel()
        bv_idx = _bv(idx.tobytes(), 34963)        # ELEMENT_ARRAY_BUFFER
        bv_pos = _bv(verts.tobytes(), 34962)      # ARRAY_BUFFER
        accessors.append({"bufferView": bv_idx, "componentType": 5125,
                          "count": int(len(idx)), "type": "SCALAR",
                          "max": [int(idx.max())], "min": [int(idx.min())]})
        accessors.append({"bufferView": bv_pos, "componentType": 5126,
                          "count": int(len(verts)), "type": "VEC3",
                          "max": verts.max(axis=0).tolist(),
                          "min": verts.min(axis=0).tolist()})
        primitives.append({
            "attributes": {"POSITION": len(accessors) - 1},
            "indices": len(accessors) - 2,
            "mode": 4,                            # TRIANGLES
            "extras": {"region": rid},
        })

    gltf = {
        "asset": {"version": "2.0", "generator": "phidias-thermal-sim-preview"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": primitives}],
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(buf)}],
    }
    json_bytes = _json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_pad = (4 - len(json_bytes) % 4) % 4
    json_bytes += b" " * json_pad

    glb_length = 12 + 8 + len(json_bytes) + 8 + len(buf)
    with open(output_path, "wb") as f:
        f.write(struct.pack("<I", 0x46546C67))     # magic 'glTF'
        f.write(struct.pack("<I", 2))              # version
        f.write(struct.pack("<I", glb_length))
        f.write(struct.pack("<I", len(json_bytes)))
        f.write(struct.pack("<I", 0x4E4F534A))     # 'JSON'
        f.write(json_bytes)
        f.write(struct.pack("<I", len(buf)))
        f.write(struct.pack("<I", 0x004E4942))     # 'BIN'
        f.write(bytes(buf))


def export_region_stls(
    scene: trimesh.Scene,
    regions: list[DiscoveredRegion],
    out_dir: str,
) -> dict[str, str]:
    """Write one STL per region. Returns {region_id: stl_path}.

    Each region's concatenated mesh is repaired (fix_normals, fill_holes,
    remove degenerate/duplicate faces, decimate if large) before export.
    snappyHexMesh relies on watertight STLs to mark cellZones via
    `cellZoneInside inside`; without repair, concatenated prims may leave
    cellZones empty and downstream splitMeshRegions produces no region mesh.
    """
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}
    for region in regions:
        merged = _concat_prims(scene, region.prim_paths)
        merged = repair_mesh(merged)
        out = str(Path(out_dir) / f"{region.id}.stl")
        merged.export(out, file_type="stl")
        paths[region.id] = out
    return paths
