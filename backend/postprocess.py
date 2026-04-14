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
