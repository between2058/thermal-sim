from pathlib import Path

from backend.case_generator import (
    Bounds, MaterialProps, RegionSpec, generate_case_stage1,
)


def _region(id, stl_path, is_heat=False, power=0.0):
    return RegionSpec(
        id=id,
        stl_path=stl_path,
        material=MaterialProps(k=237.0, rho=2700.0, Cp=897.0, label="Aluminum"),
        is_heat_source=is_heat,
        power_watts=power,
    )


def test_stage1_writes_expected_files(tmp_path):
    regions = [
        _region("chip_die", str(tmp_path / "chip_die.stl"), is_heat=True, power=140.0),
        _region("case", str(tmp_path / "case.stl")),
    ]
    for r in regions:
        Path(r.stl_path).write_bytes(b"solid dummy\nendsolid\n")

    case_dir = tmp_path / "case"
    bounds = Bounds(
        x_min=-1, x_max=1, y_min=-1, y_max=1, z_min=-1, z_max=1,
    )

    generate_case_stage1(
        str(case_dir),
        regions,
        bounds,
        loc_in_mesh=(-0.9, -0.9, -0.9),
    )

    assert (case_dir / "constant" / "regionProperties").exists()
    assert (case_dir / "system" / "blockMeshDict").exists()
    assert (case_dir / "system" / "snappyHexMeshDict").exists()
    assert (case_dir / "system" / "surfaceFeatureExtractDict").exists()
    assert (case_dir / "system" / "controlDict").exists()
    assert (case_dir / "system" / "meshQualityDict").exists()
    assert (case_dir / "constant" / "triSurface" / "chip_die.stl").exists()
    assert (case_dir / "constant" / "triSurface" / "case.stl").exists()


def test_stage1_regionProperties_lists_all_regions(tmp_path):
    regions = [_region("r1", str(tmp_path / "r1.stl")), _region("r2", str(tmp_path / "r2.stl"))]
    for r in regions:
        Path(r.stl_path).write_bytes(b"solid dummy\nendsolid\n")
    bounds = Bounds(x_min=-1, x_max=1, y_min=-1, y_max=1, z_min=-1, z_max=1)

    generate_case_stage1(str(tmp_path / "case"), regions, bounds, loc_in_mesh=(-.9, -.9, -.9))

    content = (tmp_path / "case" / "constant" / "regionProperties").read_text()
    assert "solid" in content
    assert "r1" in content and "r2" in content


def test_stage1_snappy_has_cellzone_per_region(tmp_path):
    regions = [_region("chip_die", str(tmp_path / "chip_die.stl")),
               _region("pcb", str(tmp_path / "pcb.stl"))]
    for r in regions:
        Path(r.stl_path).write_bytes(b"solid dummy\nendsolid\n")
    bounds = Bounds(x_min=0, x_max=2, y_min=0, y_max=2, z_min=0, z_max=2)

    generate_case_stage1(str(tmp_path / "case"), regions, bounds, loc_in_mesh=(0.1, 0.1, 0.1))

    content = (tmp_path / "case" / "system" / "snappyHexMeshDict").read_text()
    assert "cellZone chip_die" in content
    assert "cellZone pcb" in content
    assert "cellZoneInside insidePoint" in content
    assert "locationInMesh (0.1 0.1 0.1)" in content
