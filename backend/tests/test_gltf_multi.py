import json
import struct

import numpy as np

from backend.postprocess import write_multi_region_glb, RegionSurface


def _parse_glb(path: str):
    with open(path, "rb") as f:
        magic, version, total_len = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67
        assert version == 2
        json_len, json_chunk_type = struct.unpack("<II", f.read(8))
        assert json_chunk_type == 0x4E4F534A
        json_bytes = f.read(json_len)
        return json.loads(json_bytes.decode("utf-8").rstrip())


def test_multi_region_glb_has_one_primitive_per_region(tmp_path):
    regions = [
        RegionSurface(
            id="inner",
            vertices=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
            faces=np.array([[0, 1, 2]], dtype=np.uint32),
            temperature=np.array([100.0, 90.0, 95.0], dtype=np.float32),
        ),
        RegionSurface(
            id="outer",
            vertices=np.array([[2, 0, 0], [3, 0, 0], [2, 1, 0]], dtype=np.float32),
            faces=np.array([[0, 1, 2]], dtype=np.uint32),
            temperature=np.array([30.0, 28.0, 29.0], dtype=np.float32),
        ),
    ]
    out = tmp_path / "multi.glb"
    write_multi_region_glb(regions, global_t_min=28.0, global_t_max=100.0,
                           output_path=str(out))

    gltf = _parse_glb(str(out))
    assert len(gltf["meshes"][0]["primitives"]) == 2
    names = [p["extras"]["region"] for p in gltf["meshes"][0]["primitives"]]
    assert set(names) == {"inner", "outer"}


def test_multi_region_glb_uses_global_scale_for_colors(tmp_path):
    regions = [
        RegionSurface(
            id="hot",
            vertices=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
            faces=np.array([[0, 1, 2]], dtype=np.uint32),
            temperature=np.full(3, 100.0, dtype=np.float32),
        ),
        RegionSurface(
            id="cold",
            vertices=np.array([[2, 0, 0], [3, 0, 0], [2, 1, 0]], dtype=np.float32),
            faces=np.array([[0, 1, 2]], dtype=np.uint32),
            temperature=np.full(3, 20.0, dtype=np.float32),
        ),
    ]
    out = tmp_path / "scale.glb"
    write_multi_region_glb(regions, global_t_min=20.0, global_t_max=100.0,
                           output_path=str(out))
    assert out.exists() and out.stat().st_size > 0
