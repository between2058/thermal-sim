from pathlib import Path

import pytest

pytest.importorskip("pxr")

from backend.region_discovery import discover_regions, RegionDiscoveryResult

FIXTURES = Path(__file__).parent / "fixtures"


def test_usd_material_path():
    result = discover_regions(
        usd_path=str(FIXTURES / "sample_with_materials.usda"),
        json_mapping=None,
    )
    assert result.region_source == "usd_material"
    ids = {r.id for r in result.regions}
    assert ids == {"silicon", "fr4"}
    by_id = {r.id: r for r in result.regions}
    assert by_id["fr4"].prim_paths == ["/Root/pcb_mesh_a", "/Root/pcb_mesh_b"]


def test_json_mapping_when_no_usd_material():
    mapping = {"/Root/mesh_a": "case", "/Root/mesh_b": "pcb"}
    result = discover_regions(
        usd_path=str(FIXTURES / "sample_without_materials.usda"),
        json_mapping=mapping,
    )
    assert result.region_source == "json_mapping"
    ids = {r.id for r in result.regions}
    assert ids == {"case", "pcb"}


def test_fallback_single_when_neither():
    result = discover_regions(
        usd_path=str(FIXTURES / "sample_without_materials.usda"),
        json_mapping=None,
    )
    assert result.region_source == "fallback_single"
    assert len(result.regions) == 1
    assert result.regions[0].id == "all_regions"
    assert set(result.regions[0].prim_paths) == {"/Root/mesh_a", "/Root/mesh_b"}


def test_usd_material_sanitizes_region_id():
    result = discover_regions(
        usd_path=str(FIXTURES / "sample_with_materials.usda"),
        json_mapping=None,
    )
    for r in result.regions:
        assert r.id.islower()
        assert "/" not in r.id and " " not in r.id
