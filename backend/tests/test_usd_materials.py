from pathlib import Path

import pytest

pytest.importorskip("pxr")

from backend.usd_materials import read_usd_material_bindings

FIXTURES = Path(__file__).parent / "fixtures"


def test_reads_prim_material_bindings():
    result = read_usd_material_bindings(str(FIXTURES / "sample_with_materials.usda"))
    assert result is not None
    assert "/Root/Materials/Silicon" in result
    assert result["/Root/Materials/Silicon"] == ["/Root/chip_mesh"]
    assert set(result["/Root/Materials/FR4"]) == {"/Root/pcb_mesh_a", "/Root/pcb_mesh_b"}


def test_returns_none_when_no_bindings():
    result = read_usd_material_bindings(str(FIXTURES / "sample_without_materials.usda"))
    assert result is None


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        read_usd_material_bindings(str(FIXTURES / "does_not_exist.usda"))


def test_excludes_lookdev_uv_subtree():
    """Prims under a top-level `*_UV` Xform are UV-layout helpers, not sim geometry."""
    result = read_usd_material_bindings(str(FIXTURES / "sample_with_lookdev_uv.usda"))
    assert result is not None
    # Only the SM_Device mesh should be bound; the Device_UV sibling is skipped.
    assert result == {"/World/Looks/M_Silicon": ["/World/SM_Device/chip_mesh"]}
