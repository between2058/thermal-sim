"""Generate OpenFOAM cases for chtMultiRegionSimpleFoam (two-stage)."""

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .materials import MaterialProps
from .patch_classifier import classify_patches, parse_boundary_file


TEMPLATE_DIR = Path(__file__).parent / "templates" / "cht"
_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


@dataclass
class Bounds:
    x_min: float
    x_max: float
    y_min: float
    y_max: float
    z_min: float
    z_max: float


@dataclass
class RegionSpec:
    id: str
    stl_path: str
    material: MaterialProps
    is_heat_source: bool = False
    power_watts: float = 0.0
    external_patches: list[str] = field(default_factory=list)
    interface_patches: list[str] = field(default_factory=list)
    # Point known to lie inside the region's STL volume. snappyHexMesh uses it
    # to flood-fill cellZones (more robust than `cellZoneInside inside` which
    # requires a watertight surface).
    inside_point: tuple[float, float, float] = (0.0, 0.0, 0.0)


def _base_cells_from_bounds(bounds: Bounds, target: int = 30) -> tuple[int, int, int]:
    """Pick nx/ny/nz so that the largest axis has `target` cells."""
    dx = bounds.x_max - bounds.x_min
    dy = bounds.y_max - bounds.y_min
    dz = bounds.z_max - bounds.z_min
    big = max(dx, dy, dz) or 1.0
    nx = max(int(round(dx / big * target)), 4)
    ny = max(int(round(dy / big * target)), 4)
    nz = max(int(round(dz / big * target)), 4)
    return nx, ny, nz


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def generate_case_stage1(
    case_dir: str,
    regions: list[RegionSpec],
    bounds: Bounds,
    loc_in_mesh: tuple[float, float, float],
) -> None:
    """Write case skeleton needed before snappyHexMesh + splitMeshRegions."""
    case = Path(case_dir)
    case.mkdir(parents=True, exist_ok=True)

    tri_dir = case / "constant" / "triSurface"
    tri_dir.mkdir(parents=True, exist_ok=True)
    for r in regions:
        shutil.copy2(r.stl_path, tri_dir / f"{r.id}.stl")

    nx, ny, nz = _base_cells_from_bounds(bounds)

    _write(case / "constant" / "regionProperties",
           _env.get_template("regionProperties.j2").render(regions=regions))

    _write(case / "system" / "blockMeshDict",
           _env.get_template("blockMeshDict.j2").render(
               x_min=bounds.x_min, x_max=bounds.x_max,
               y_min=bounds.y_min, y_max=bounds.y_max,
               z_min=bounds.z_min, z_max=bounds.z_max,
               nx=nx, ny=ny, nz=nz,
           ))

    _write(case / "system" / "snappyHexMeshDict",
           _env.get_template("snappyHexMeshDict.j2").render(
               regions=regions,
               loc_x=loc_in_mesh[0], loc_y=loc_in_mesh[1], loc_z=loc_in_mesh[2],
           ))

    _write(case / "system" / "surfaceFeatureExtractDict",
           _env.get_template("surfaceFeatureExtractDict.j2").render(regions=regions))

    _write(case / "system" / "meshQualityDict",
           _env.get_template("meshQualityDict.j2").render())

    _write(case / "system" / "controlDict",
           _env.get_template("controlDict.j2").render())

    _write(case / "system" / "fvSchemes",
           _env.get_template("fvSchemes.global.j2").render())

    _write(case / "system" / "fvSolution",
           _env.get_template("fvSolution.global.j2").render())

    # chtMultiRegionSimpleFoam reads constant/g at startup even with no fluids.
    # For solid-only CHT, gravity has no effect — but the file must exist.
    _write(case / "constant" / "g",
           """/*--------------------------------*- C++ -*----------------------------------*/
FoamFile
{
    version     2.0;
    format      ascii;
    class       uniformDimensionedVectorField;
    location    "constant";
    object      g;
}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

dimensions      [0 1 -2 0 0 0 0];
value           (0 0 -9.81);

// ************************************************************************* //
""")

    (case / "case.foam").touch()


def _render_solid_pressure(region: RegionSpec) -> str:
    """Render a dummy pressure field for a solid region (required by heSolidThermo)."""
    lines = [
        "/*--------------------------------*- C++ -*----------------------------------*/",
        "FoamFile",
        "{",
        "    version     2.0;",
        "    format      ascii;",
        "    class       volScalarField;",
        f"    location    \"0/{region.id}\";",
        "    object      p;",
        "}",
        "",
        "dimensions      [1 -1 -2 0 0 0 0];",
        "internalField   uniform 101325;",
        "",
        "boundaryField",
        "{",
    ]
    for iface in region.interface_patches:
        lines += [f"    {iface}",
                  "    {",
                  "        type            zeroGradient;",
                  "    }"]
    for ext in region.external_patches:
        lines += [f"    {ext}",
                  "    {",
                  "        type            zeroGradient;",
                  "    }"]
    lines.append("}")
    return "\n".join(lines) + "\n"


def generate_case_stage2(
    case_dir: str,
    regions: list[RegionSpec],
    h_convection: float,
    t_ambient: float,
) -> None:
    """After splitMeshRegions, populate per-region 0/, constant/, system/ files."""
    case = Path(case_dir)
    region_ids = [r.id for r in regions]

    for r in regions:
        boundary_file = case / "constant" / r.id / "polyMesh" / "boundary"
        if not boundary_file.exists():
            raise FileNotFoundError(f"Expected polyMesh/boundary at {boundary_file}")
        patches = parse_boundary_file(str(boundary_file))
        r.interface_patches, r.external_patches = classify_patches(
            r.id, patches, region_ids
        )

        _write(case / "0" / r.id / "T",
               _env.get_template("T.region.j2").render(
                   region=r, h_convection=h_convection, t_ambient=t_ambient,
               ))

        # Pressure field is required by heSolidThermo even in solid regions
        # (vestigial from fluid CHT); uniform 101325 Pa with zeroGradient BCs
        # is the standard placeholder.
        _write(case / "0" / r.id / "p",
               _render_solid_pressure(r))

        _write(case / "constant" / r.id / "thermophysicalProperties",
               _env.get_template("thermophysicalProperties.region.j2").render(region=r))

        if r.is_heat_source:
            _write(case / "constant" / r.id / "fvOptions",
                   _env.get_template("fvOptions.region.j2").render(region=r))

        _write(case / "system" / r.id / "fvSchemes",
               _env.get_template("fvSchemes.region.j2").render(region=r))

        _write(case / "system" / r.id / "fvSolution",
               _env.get_template("fvSolution.region.j2").render(region=r))
