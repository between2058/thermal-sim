from pathlib import Path

import numpy as np
import trimesh

from backend.mesh_convert import export_region_stls, load_mesh_scene
from backend.region_discovery import DiscoveredRegion

FIXTURES = Path(__file__).parent / "fixtures"


def _make_cube_scene(tmp_path):
    """Scene with two named prims: /Root/cube_a, /Root/cube_b."""
    scene = trimesh.Scene()
    cube_a = trimesh.creation.box(extents=(1, 1, 1))
    cube_b = trimesh.creation.box(extents=(1, 1, 1))
    cube_b.apply_translation([2, 0, 0])
    scene.add_geometry(cube_a, node_name="/Root/cube_a", geom_name="cube_a")
    scene.add_geometry(cube_b, node_name="/Root/cube_b", geom_name="cube_b")
    path = tmp_path / "two_cubes.glb"
    scene.export(str(path))
    return str(path)


def test_export_region_stls_produces_one_file_per_region(tmp_path):
    glb_path = _make_cube_scene(tmp_path)
    scene = load_mesh_scene(glb_path)
    regions = [
        DiscoveredRegion(id="inner", prim_paths=["/Root/cube_a"]),
        DiscoveredRegion(id="outer", prim_paths=["/Root/cube_b"]),
    ]

    stl_paths = export_region_stls(scene, regions, str(tmp_path))

    assert set(stl_paths.keys()) == {"inner", "outer"}
    for rid, path in stl_paths.items():
        assert Path(path).exists()
        m = trimesh.load(path, force="mesh")
        assert len(m.faces) > 0


def test_export_region_stls_fallback_single(tmp_path):
    glb_path = _make_cube_scene(tmp_path)
    scene = load_mesh_scene(glb_path)
    regions = [
        DiscoveredRegion(id="all_regions",
                         prim_paths=["/Root/cube_a", "/Root/cube_b"]),
    ]

    stl_paths = export_region_stls(scene, regions, str(tmp_path))

    assert set(stl_paths.keys()) == {"all_regions"}
    m = trimesh.load(stl_paths["all_regions"], force="mesh")
    assert len(m.faces) >= 24
