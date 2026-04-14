import numpy as np

from backend.postprocess import (
    RegionSurface, filter_external_faces_by_patch, merge_region_surfaces,
)


def test_filter_external_drops_interface_named_faces():
    vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    faces = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]], dtype=int)
    patch_per_face = np.array(["chip_die_to_pcb", "chip_die", "outer", "chip_die_to_case"])

    v, f = filter_external_faces_by_patch(
        vertices, faces, patch_per_face,
        region_id="chip_die", all_region_ids=["chip_die", "pcb", "case"],
    )

    assert len(f) == 2


def test_merge_produces_global_bounds_and_ranges():
    surfaces = [
        RegionSurface(
            id="inner",
            vertices=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=float),
            faces=np.array([[0, 1, 2]], dtype=int),
            temperature=np.array([100.0, 90.0, 95.0]),
        ),
        RegionSurface(
            id="outer",
            vertices=np.array([[2, 0, 0], [3, 0, 0], [2, 1, 0]], dtype=float),
            faces=np.array([[0, 1, 2]], dtype=int),
            temperature=np.array([30.0, 28.0, 29.0]),
        ),
    ]
    merged = merge_region_surfaces(surfaces)

    assert merged["global_t_min"] == 28.0
    assert merged["global_t_max"] == 100.0
    assert merged["per_region"]["inner"]["t_max"] == 100.0
    assert merged["per_region"]["outer"]["t_min"] == 28.0
    assert merged["region_ranges"]["inner"] == (0, 1)
    assert merged["region_ranges"]["outer"] == (1, 2)
    assert merged["vertices"].shape == (6, 3)
    assert merged["faces"].shape == (2, 3)
