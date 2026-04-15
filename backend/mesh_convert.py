"""Convert USD/GLB/STL meshes to repaired STL with face groups."""

import logging
import os
from pathlib import Path

import numpy as np
import trimesh

from .region_discovery import DiscoveredRegion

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
    """Load a file preserving per-prim grouping (USD/GLB) as a trimesh Scene."""
    obj = trimesh.load(path, force="scene", process=False)
    if isinstance(obj, trimesh.Trimesh):
        scene = trimesh.Scene()
        scene.add_geometry(obj, node_name="/Root/mesh", geom_name="mesh")
        return scene
    return obj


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
