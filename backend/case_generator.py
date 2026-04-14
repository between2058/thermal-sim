"""Generate OpenFOAM case directory from templates and user config."""

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from jinja2 import Environment, FileSystemLoader

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).parent / "templates"

MATERIALS = {
    "aluminum": {"k": 237.0, "rho": 2700.0, "cp": 900.0},
    "copper": {"k": 401.0, "rho": 8960.0, "cp": 385.0},
    "steel": {"k": 50.0, "rho": 7850.0, "cp": 500.0},
}


@dataclass
class SimConfig:
    material: str = "aluminum"
    power_watts: float = 140.0
    h_convection: float = 10.0
    t_ambient: float = 25.0

    @property
    def mat(self) -> dict:
        return MATERIALS[self.material]

    @property
    def dt_diffusivity(self) -> float:
        """Thermal diffusivity DT = k / (rho * Cp)."""
        m = self.mat
        return m["k"] / (m["rho"] * m["cp"])


def generate_case(
    case_dir: str,
    stl_path: str,
    mesh_bounds: dict,
    face_groups: dict[str, np.ndarray],
    config: SimConfig,
) -> str:
    """Generate a complete OpenFOAM case directory."""
    case_path = Path(case_dir)

    if case_path.exists():
        shutil.rmtree(case_path)
    for subdir in [
        "system",
        "constant/triSurface",
        "constant/polyMesh",
        "0",
    ]:
        (case_path / subdir).mkdir(parents=True, exist_ok=True)

    stl_filename = Path(stl_path).name
    shutil.copy2(stl_path, case_path / "constant" / "triSurface" / stl_filename)

    bounds_min = mesh_bounds["min"]
    bounds_max = mesh_bounds["max"]
    extents = mesh_bounds["extents"]
    centroid = mesh_bounds["centroid"]

    padding = [e * 0.2 for e in extents]
    x_min = bounds_min[0] - padding[0]
    x_max = bounds_max[0] + padding[0]
    y_min = bounds_min[1] - padding[1]
    y_max = bounds_max[1] + padding[1]
    z_min = bounds_min[2] - padding[2]
    z_max = bounds_max[2] + padding[2]

    max_extent = max(extents)
    base_cells = 30  # Moderate resolution for POC under Docker emulation
    n_cells_x = max(8, int(base_cells * extents[0] / max_extent))
    n_cells_y = max(8, int(base_cells * extents[1] / max_extent))
    n_cells_z = max(8, int(base_cells * extents[2] / max_extent))

    # locationInMesh must be OUTSIDE the STL but inside the blockMesh domain
    # Place it near the corner of the bounding box (guaranteed outside STL)
    loc_x = x_min + padding[0] * 0.25
    loc_y = y_min + padding[1] * 0.25
    loc_z = z_min + padding[2] * 0.25

    a_bottom = extents[0] * extents[1]
    heat_flux = config.power_watts / a_bottom if a_bottom > 0 else 0.0
    heat_flux_gradient = heat_flux / config.mat["k"]

    template_vars = {
        "xMin": f"{x_min:.6f}",
        "xMax": f"{x_max:.6f}",
        "yMin": f"{y_min:.6f}",
        "yMax": f"{y_max:.6f}",
        "zMin": f"{z_min:.6f}",
        "zMax": f"{z_max:.6f}",
        "nCellsX": n_cells_x,
        "nCellsY": n_cells_y,
        "nCellsZ": n_cells_z,
        "stlFileName": stl_filename,
        "refinementMin": 1,
        "refinementMax": 2,
        "locX": f"{loc_x:.6f}",
        "locY": f"{loc_y:.6f}",
        "locZ": f"{loc_z:.6f}",
        "DT": f"{config.dt_diffusivity:.6e}",
        "Tambient": f"{config.t_ambient:.1f}",
        "heatFluxGradient": f"{heat_flux_gradient:.6f}",
    }

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))

    template_map = {
        "blockMeshDict.j2": "system/blockMeshDict",
        "snappyHexMeshDict.j2": "system/snappyHexMeshDict",
        "controlDict.j2": "system/controlDict",
        "fvSchemes.j2": "system/fvSchemes",
        "fvSolution.j2": "system/fvSolution",
        "transportProperties.j2": "constant/transportProperties",
        "T.j2": "0/T",
    }

    for template_name, output_file in template_map.items():
        template = env.get_template(template_name)
        rendered = template.render(**template_vars)
        output_path = case_path / output_file
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered)
        logger.info(f"Rendered: {output_file}")

    (case_path / "system" / "decomposeParDict").write_text(
        """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      decomposeParDict;
}

numberOfSubdomains 1;
method          simple;
simpleCoeffs
{
    n               (1 1 1);
    delta           0.001;
}
"""
    )

    logger.info(f"OpenFOAM case generated at: {case_dir}")
    return case_dir
