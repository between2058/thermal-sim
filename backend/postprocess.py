"""Post-process OpenFOAM results: VTK → vertex-colored glTF + PNG."""

import json
import logging
import struct
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


def jet_colormap(values: np.ndarray) -> np.ndarray:
    """Map normalized [0,1] values to jet RGB colors.

    Returns shape (N, 3) array of uint8 RGB values.
    """
    r = np.clip(1.5 - np.abs(4 * values - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * values - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * values - 1), 0, 1)
    return (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)


def read_openfoam_vtk(case_dir: str) -> dict:
    """Read the final timestep VTK from OpenFOAM output.

    Returns dict with 'vertices', 'faces', 'temperature' arrays.
    """
    import pyvista as pv

    case_path = Path(case_dir)

    time_dirs = []
    for d in case_path.iterdir():
        if d.is_dir():
            try:
                t = float(d.name)
                if t > 0:
                    time_dirs.append((t, d))
            except ValueError:
                continue

    if not time_dirs:
        raise FileNotFoundError(f"No time directories found in {case_dir}")

    time_dirs.sort(key=lambda x: x[0])
    latest_time = time_dirs[-1][1]
    logger.info(f"Reading results from time directory: {latest_time.name}")

    reader = pv.OpenFOAMReader(str(case_path / f"{case_path.name}.foam"))
    reader.set_active_time_value(time_dirs[-1][0])
    mesh = reader.read()

    # Try to extract the 'spark' boundary patch (the actual model surface)
    # rather than the bounding box surface
    surface = None
    if hasattr(mesh, "keys"):
        logger.info(f"OpenFOAM blocks: {list(mesh.keys())}")
        # Look for boundary patches
        for key in mesh.keys():
            if "boundary" in key.lower():
                boundary_block = mesh[key]
                if hasattr(boundary_block, "keys"):
                    logger.info(f"Boundary patches: {list(boundary_block.keys())}")
                    # Prefer 'spark' patch, fall back to any non-allBoundary patch
                    for patch_name in boundary_block.keys():
                        if patch_name == "spark" or (
                            patch_name != "allBoundary" and surface is None
                        ):
                            surface = boundary_block[patch_name]
                            logger.info(
                                f"Using boundary patch '{patch_name}': "
                                f"{surface.n_points} points, {surface.n_cells} cells"
                            )
                            if patch_name == "spark":
                                break

    # Fallback: extract surface from internal mesh
    if surface is None or surface.n_points == 0:
        logger.info("No boundary patch found, falling back to internal mesh surface")
        if hasattr(mesh, "keys") and "internalMesh" in mesh.keys():
            internal = mesh["internalMesh"]
        else:
            internal = mesh[0] if len(mesh) > 0 else mesh
        surface = internal.extract_surface()

    # Convert cell data to point data if needed
    if "T" in surface.cell_data and "T" not in surface.point_data:
        surface = surface.cell_data_to_point_data()

    vertices = np.array(surface.points, dtype=np.float32)
    faces_flat = surface.faces
    temperature = surface.point_data.get("T")

    if temperature is None:
        raise ValueError(
            f"Temperature field 'T' not found. "
            f"Point data: {list(surface.point_data.keys())}, "
            f"Cell data: {list(surface.cell_data.keys())}"
        )
    temperature = np.array(temperature)

    triangles = []
    i = 0
    while i < len(faces_flat):
        n = faces_flat[i]
        if n == 3:
            triangles.append(faces_flat[i + 1 : i + 4])
        elif n > 3:
            for j in range(1, n - 1):
                triangles.append(
                    [faces_flat[i + 1], faces_flat[i + 1 + j], faces_flat[i + 2 + j]]
                )
        i += n + 1

    faces = np.array(triangles, dtype=np.uint32)

    logger.info(
        f"Read results: {len(vertices)} verts, {len(faces)} tris, "
        f"T range: [{temperature.min():.1f}, {temperature.max():.1f}]"
    )

    return {
        "vertices": vertices,
        "faces": faces,
        "temperature": temperature.astype(np.float32),
    }


def build_result_glb(
    vertices: np.ndarray,
    faces: np.ndarray,
    temperature: np.ndarray,
    output_path: str,
) -> dict:
    """Build a binary glTF (.glb) with vertex colors from temperature."""
    t_min = float(temperature.min())
    t_max = float(temperature.max())
    t_range = t_max - t_min if t_max > t_min else 1.0

    t_norm = (temperature - t_min) / t_range
    colors = jet_colormap(t_norm)

    _write_glb(vertices, faces, colors, output_path)

    face_normals = _compute_face_normals(vertices, faces)
    groups = _classify_face_groups(face_normals)

    logger.info(f"Wrote result GLB: {output_path}")

    return {
        "t_min": t_min,
        "t_max": t_max,
        "vertex_count": len(vertices),
        "face_count": len(faces),
        "groups": {name: len(indices) for name, indices in groups.items()},
    }


def render_screenshot(
    vertices: np.ndarray,
    faces: np.ndarray,
    temperature: np.ndarray,
    output_path: str,
    width: int = 1920,
    height: int = 1080,
) -> str:
    """Render a PNG screenshot of the heatmap using pyvista offscreen."""
    import pyvista as pv

    pv.OFF_SCREEN = True

    t_min = float(temperature.min())
    t_max = float(temperature.max())

    faces_pv = np.column_stack(
        [np.full(len(faces), 3, dtype=np.int32), faces]
    ).ravel()
    mesh = pv.PolyData(vertices, faces_pv)
    mesh.point_data["Temperature"] = temperature

    plotter = pv.Plotter(off_screen=True, window_size=[width, height])
    plotter.set_background("#1a1a2e")
    plotter.add_mesh(
        mesh,
        scalars="Temperature",
        cmap="jet",
        clim=[t_min, t_max],
        scalar_bar_args={
            "title": "Temperature (°C)",
            "color": "white",
        },
    )
    plotter.view_isometric()
    plotter.screenshot(output_path)
    plotter.close()

    logger.info(f"Rendered screenshot: {output_path}")
    return output_path


def _compute_face_normals(
    vertices: np.ndarray, faces: np.ndarray
) -> np.ndarray:
    v0 = vertices[faces[:, 0]]
    v1 = vertices[faces[:, 1]]
    v2 = vertices[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(normals, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return normals / norms


def _classify_face_groups(normals: np.ndarray) -> dict[str, np.ndarray]:
    threshold = 0.7
    bottom = np.where(normals[:, 2] < -threshold)[0]
    top = np.where(normals[:, 2] > threshold)[0]
    sides = np.where(
        (normals[:, 2] >= -threshold) & (normals[:, 2] <= threshold)
    )[0]

    groups = {}
    if len(bottom) > 0:
        groups["bottom"] = bottom
    if len(top) > 0:
        groups["top"] = top
    if len(sides) > 0:
        groups["sides"] = sides
    return groups


def _write_glb(
    vertices: np.ndarray,
    faces: np.ndarray,
    colors: np.ndarray,
    output_path: str,
) -> None:
    """Write a minimal binary glTF with positions and vertex colors."""
    positions = vertices.astype(np.float32)
    indices = faces.astype(np.uint32).ravel()
    rgba = np.column_stack(
        [colors, np.full(len(colors), 255, dtype=np.uint8)]
    ).astype(np.uint8)

    pos_bytes = positions.tobytes()
    idx_bytes = indices.tobytes()
    color_bytes = rgba.tobytes()

    def pad4(b: bytes) -> bytes:
        remainder = len(b) % 4
        return b + b"\x00" * (4 - remainder) if remainder else b

    pos_bytes = pad4(pos_bytes)
    idx_bytes = pad4(idx_bytes)
    color_bytes = pad4(color_bytes)

    buffer_data = idx_bytes + pos_bytes + color_bytes
    total_len = len(buffer_data)

    pos_min = positions.min(axis=0).tolist()
    pos_max = positions.max(axis=0).tolist()

    gltf_json = {
        "asset": {"version": "2.0", "generator": "phidias-thermal-sim"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": 1, "COLOR_0": 2},
                        "indices": 0,
                        "mode": 4,
                    }
                ]
            }
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5125,
                "count": len(indices),
                "type": "SCALAR",
                "max": [int(indices.max())],
                "min": [int(indices.min())],
            },
            {
                "bufferView": 1,
                "componentType": 5126,
                "count": len(positions),
                "type": "VEC3",
                "max": pos_max,
                "min": pos_min,
            },
            {
                "bufferView": 2,
                "componentType": 5121,
                "count": len(rgba),
                "type": "VEC4",
                "normalized": True,
            },
        ],
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(idx_bytes),
                "target": 34963,
            },
            {
                "buffer": 0,
                "byteOffset": len(idx_bytes),
                "byteLength": len(pos_bytes),
                "target": 34962,
            },
            {
                "buffer": 0,
                "byteOffset": len(idx_bytes) + len(pos_bytes),
                "byteLength": len(color_bytes),
                "target": 34962,
            },
        ],
        "buffers": [{"byteLength": total_len}],
    }

    json_str = json.dumps(gltf_json, separators=(",", ":"))
    json_bytes = json_str.encode("utf-8")
    json_pad = (4 - len(json_bytes) % 4) % 4
    json_bytes += b" " * json_pad

    glb_length = 12 + 8 + len(json_bytes) + 8 + len(buffer_data)

    with open(output_path, "wb") as f:
        f.write(struct.pack("<I", 0x46546C67))
        f.write(struct.pack("<I", 2))
        f.write(struct.pack("<I", glb_length))
        f.write(struct.pack("<I", len(json_bytes)))
        f.write(struct.pack("<I", 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<I", len(buffer_data)))
        f.write(struct.pack("<I", 0x004E4942))
        f.write(buffer_data)


# ---------------------------------------------------------------------------
# Multi-region support (Task 14)
# ---------------------------------------------------------------------------
from dataclasses import dataclass
from typing import Any


@dataclass
class RegionSurface:
    id: str
    vertices: np.ndarray   # (N, 3)
    faces: np.ndarray      # (M, 3)
    temperature: np.ndarray  # (N,)


def filter_external_faces_by_patch(
    vertices: np.ndarray,
    faces: np.ndarray,
    patch_per_face: np.ndarray,
    region_id: str,
    all_region_ids: list,
) -> tuple:
    """Keep faces whose patch is external (not <region_id>_to_<other_known_region>)."""
    keep_mask = np.ones(len(faces), dtype=bool)
    for i, patch in enumerate(patch_per_face):
        if str(patch).startswith(f"{region_id}_to_"):
            other = str(patch)[len(region_id) + 4:]
            if other in all_region_ids:
                keep_mask[i] = False
    return vertices, faces[keep_mask]


def merge_region_surfaces(surfaces: list) -> dict:
    """Concatenate region surfaces, track per-region face index ranges."""
    all_verts = []
    all_faces = []
    all_temps = []
    region_ranges: dict = {}
    per_region: dict = {}
    face_offset = 0
    vert_offset = 0

    for s in surfaces:
        n_faces = len(s.faces)
        region_ranges[s.id] = (face_offset, face_offset + n_faces)
        per_region[s.id] = {
            "t_min": float(s.temperature.min()),
            "t_max": float(s.temperature.max()),
            "vertex_count": int(len(s.vertices)),
            "face_count": int(n_faces),
        }
        all_verts.append(s.vertices)
        all_faces.append(s.faces + vert_offset)
        all_temps.append(s.temperature)
        face_offset += n_faces
        vert_offset += len(s.vertices)

    merged_verts = np.vstack(all_verts).astype(np.float32)
    merged_faces = np.vstack(all_faces).astype(np.uint32)
    merged_temps = np.concatenate(all_temps).astype(np.float32)
    return {
        "vertices": merged_verts,
        "faces": merged_faces,
        "temperature": merged_temps,
        "region_ranges": region_ranges,
        "per_region": per_region,
        "global_t_min": float(merged_temps.min()),
        "global_t_max": float(merged_temps.max()),
    }


def read_cht_multi_region(case_dir: str, region_ids: list) -> list:
    """Read each region's volume mesh, extract external boundary, return surfaces.

    Uses pyvista; runs only in environments where pyvista+vtk are installed
    (typically the Docker container that has OpenFOAM + vtk).
    """
    import pyvista as pv

    reader = pv.OpenFOAMReader(f"{case_dir}/case.foam")
    reader.set_active_time_value(reader.time_values[-1])
    multi = reader.read()

    surfaces: list = []
    for rid in region_ids:
        if rid not in multi.keys():
            continue
        region_vol = multi[rid]
        # extract_surface() returns mixed tri/quad polydata for hex meshes;
        # triangulate so all faces have exactly 3 vertices — otherwise
        # `surf.faces.reshape(-1, 4)` reads a 5-element quad row as tris
        # and the resulting indices point to arbitrary vertices, producing
        # spike/fan artifacts in the glTF output.
        surf = region_vol.extract_surface().triangulate()
        if "T" in surf.cell_data and "T" not in surf.point_data:
            surf = surf.cell_data_to_point_data()
        pv_faces = surf.faces.reshape(-1, 4)[:, 1:4]
        patch_names = _patch_per_face(surf, rid, case_dir)
        verts, faces = filter_external_faces_by_patch(
            np.array(surf.points), pv_faces, patch_names, rid, region_ids,
        )
        t = np.array(surf.point_data["T"])
        surfaces.append(RegionSurface(id=rid, vertices=verts, faces=faces, temperature=t))
    return surfaces


def _patch_per_face(surf, region_id: str, case_dir: str) -> np.ndarray:
    """Approximate patch name per face via `CellEntityIds` or boundary file."""
    if "CellEntityIds" in surf.cell_data:
        ids = np.array(surf.cell_data["CellEntityIds"])
        from .patch_classifier import parse_boundary_file
        bpath = f"{case_dir}/constant/{region_id}/polyMesh/boundary"
        patches = parse_boundary_file(bpath)
        return np.array([
            patches[int(i) - 1] if 0 < int(i) <= len(patches) else ""
            for i in ids
        ])
    return np.array([""] * surf.n_cells)


# ---------------------------------------------------------------------------
# Multi-primitive glTF writer (Task 15)
# ---------------------------------------------------------------------------

def write_multi_region_glb(
    regions: list[RegionSurface],
    global_t_min: float,
    global_t_max: float,
    output_path: str,
) -> None:
    """Write a single glb with one primitive per region, extras.region = id."""
    from pygltflib import (
        GLTF2, Mesh, Primitive, Accessor, BufferView, Buffer, Scene, Node, Attributes,
        FLOAT, UNSIGNED_INT, SCALAR, VEC3, VEC4, ELEMENT_ARRAY_BUFFER,
        ARRAY_BUFFER, TRIANGLES,
    )

    t_range = (global_t_max - global_t_min) or 1.0

    buf = bytearray()
    buffer_views = []
    accessors = []
    primitives = []

    def _append_bv(data: bytes, target: int) -> int:
        offset = len(buf)
        buf.extend(data)
        pad = (4 - len(buf) % 4) % 4
        buf.extend(b"\x00" * pad)
        bv = BufferView(buffer=0, byteOffset=offset, byteLength=len(data), target=target)
        buffer_views.append(bv)
        return len(buffer_views) - 1

    for region in regions:
        t_norm = (region.temperature - global_t_min) / t_range
        r = np.clip(1.5 - np.abs(4 * t_norm - 3), 0, 1)
        g = np.clip(1.5 - np.abs(4 * t_norm - 2), 0, 1)
        b = np.clip(1.5 - np.abs(4 * t_norm - 1), 0, 1)
        rgba = np.column_stack([r, g, b, np.ones_like(r)]).astype(np.float32)

        verts = region.vertices.astype(np.float32)
        indices = region.faces.astype(np.uint32).ravel()

        bv_idx = _append_bv(indices.tobytes(), ELEMENT_ARRAY_BUFFER)
        bv_pos = _append_bv(verts.tobytes(), ARRAY_BUFFER)
        bv_col = _append_bv(rgba.tobytes(), ARRAY_BUFFER)

        acc_idx = len(accessors)
        accessors.append(Accessor(
            bufferView=bv_idx, componentType=UNSIGNED_INT, count=len(indices),
            type=SCALAR, max=[int(indices.max())], min=[int(indices.min())],
        ))
        acc_pos = len(accessors)
        accessors.append(Accessor(
            bufferView=bv_pos, componentType=FLOAT, count=len(verts), type=VEC3,
            max=verts.max(axis=0).tolist(), min=verts.min(axis=0).tolist(),
        ))
        acc_col = len(accessors)
        accessors.append(Accessor(
            bufferView=bv_col, componentType=FLOAT, count=len(rgba), type=VEC4,
        ))

        prim = Primitive(
            attributes=Attributes(POSITION=acc_pos, COLOR_0=acc_col),
            indices=acc_idx, mode=TRIANGLES,
            extras={"region": region.id},
        )
        primitives.append(prim)

    gltf = GLTF2(
        scene=0,
        scenes=[Scene(nodes=[0])],
        nodes=[Node(mesh=0)],
        meshes=[Mesh(primitives=primitives)],
        accessors=accessors,
        bufferViews=buffer_views,
        buffers=[Buffer(byteLength=len(buf))],
    )
    gltf.set_binary_blob(bytes(buf))
    gltf.save(output_path)
