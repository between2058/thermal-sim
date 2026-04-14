from pathlib import Path

from backend.case_generator import (
    Bounds, MaterialProps, RegionSpec, generate_case_stage2,
)


SAMPLE_BOUNDARY = """FoamFile {{ version 2.0; format ascii; class polyBoundaryMesh; object boundary; }}
3
(
    {rid}_to_other
    {{
        type mappedWall;
        nFaces 50;
        startFace 0;
    }}
    {rid}
    {{
        type patch;
        nFaces 200;
        startFace 50;
    }}
    outer
    {{
        type patch;
        nFaces 24;
        startFace 250;
    }}
)
"""


def _make_polymesh_boundary(region_dir: Path, rid: str):
    poly = region_dir / "constant" / rid / "polyMesh"
    poly.mkdir(parents=True, exist_ok=True)
    (poly / "boundary").write_text(SAMPLE_BOUNDARY.format(rid=rid))


def _region(id, is_heat=False, power=0.0, k=237.0, rho=2700.0, Cp=897.0):
    return RegionSpec(
        id=id,
        stl_path="",
        material=MaterialProps(k=k, rho=rho, Cp=Cp, label=id.title()),
        is_heat_source=is_heat,
        power_watts=power,
    )


def test_stage2_writes_T_with_coupled_and_external_bcs(tmp_path):
    regions = [_region("chip_die", is_heat=True, power=140.0, k=148.0),
               _region("other")]
    for r in regions:
        _make_polymesh_boundary(tmp_path, r.id)

    generate_case_stage2(str(tmp_path), regions, h_convection=10.0, t_ambient=25.0)

    t_file = (tmp_path / "0" / "chip_die" / "T").read_text()
    assert "compressible::turbulentTemperatureCoupledBaffleMixed" in t_file
    assert "externalWallHeatFluxTemperature" in t_file
    assert "uniform 25" in t_file
    assert "chip_die_to_other" in t_file


def test_stage2_thermophysical_uses_material_values(tmp_path):
    regions = [_region("chip_die", k=148.0, rho=2329.0, Cp=712.0)]
    _make_polymesh_boundary(tmp_path, "chip_die")

    generate_case_stage2(str(tmp_path), regions, h_convection=10.0, t_ambient=25.0)

    tp = (tmp_path / "constant" / "chip_die" / "thermophysicalProperties").read_text()
    assert "kappa 148" in tp or "kappa 148.0" in tp
    assert "Cp 712" in tp or "Cp 712.0" in tp
    assert "rho 2329" in tp or "rho 2329.0" in tp


def test_stage2_fvoptions_only_for_heat_source(tmp_path):
    regions = [_region("chip_die", is_heat=True, power=140.0),
               _region("pcb")]
    for r in regions:
        _make_polymesh_boundary(tmp_path, r.id)

    generate_case_stage2(str(tmp_path), regions, h_convection=10.0, t_ambient=25.0)

    assert (tmp_path / "constant" / "chip_die" / "fvOptions").exists()
    assert not (tmp_path / "constant" / "pcb" / "fvOptions").exists()
    src = (tmp_path / "constant" / "chip_die" / "fvOptions").read_text()
    assert "scalarSemiImplicitSource" in src
    assert "(140" in src


def test_stage2_writes_per_region_fv_system(tmp_path):
    regions = [_region("r1"), _region("r2")]
    for r in regions:
        _make_polymesh_boundary(tmp_path, r.id)

    generate_case_stage2(str(tmp_path), regions, h_convection=10.0, t_ambient=25.0)

    for rid in ("r1", "r2"):
        assert (tmp_path / "system" / rid / "fvSchemes").exists()
        assert (tmp_path / "system" / rid / "fvSolution").exists()
