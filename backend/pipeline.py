"""Pipeline orchestrator: runs the 5-step thermal simulation."""

import asyncio
import logging
import os
import shutil
import subprocess
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from .case_generator import (
    Bounds, MaterialProps, RegionSpec, generate_case_stage1, generate_case_stage2,
)
from .materials import get_material
from .mesh_convert import (
    export_preview_glb,
    export_preview_multi_region_glb,
    export_stl,
    export_region_stls,
    get_mesh_bounds,
    load_mesh,
    load_mesh_scene,
    repair_mesh,
    split_face_groups,
)
from .postprocess import (
    read_cht_multi_region, merge_region_surfaces, write_multi_region_glb,
    render_screenshot,
)
from .region_discovery import DiscoveredRegion, RegionDiscoveryResult, discover_regions

logger = logging.getLogger(__name__)

WORK_DIR = Path(os.environ.get("THERMAL_WORK_DIR", "/app/work"))
OUTPUT_DIR = Path(os.environ.get("THERMAL_OUTPUT_DIR", "/app/output"))


class JobStatus(str, Enum):
    UPLOADING = "uploading"
    MESHING = "meshing"
    SETTING_UP = "setting_up"
    SOLVING = "solving"
    POST_PROCESSING = "post_processing"
    DONE = "done"
    ERROR = "error"


@dataclass
class Job:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: JobStatus = JobStatus.UPLOADING
    progress: float = 0.0
    message: str = ""
    error: Optional[str] = None
    stl_path: Optional[str] = None
    preview_glb_path: Optional[str] = None
    result_glb_path: Optional[str] = None
    screenshot_path: Optional[str] = None
    result_meta: Optional[dict] = None
    case_dir: Optional[str] = None
    region_stls: Optional[dict[str, str]] = None  # {region_id: stl_path}
    region_discovery: Optional[RegionDiscoveryResult] = None

    @property
    def job_dir(self) -> Path:
        return WORK_DIR / self.id


# Global current job (one at a time for POC)
current_job: Optional[Job] = None


def get_current_job() -> Optional[Job]:
    return current_job


def create_upload_job(
    file_path: str,
    original_filename: str,
    json_mapping: Optional[dict] = None,
    copy_input: bool = True,
) -> Job:
    """Create job, discover regions, export per-region STLs.

    copy_input=False keeps the source in place — required for nested USD
    assets whose SubLayers / material refs resolve relative to the original
    directory.
    """
    global current_job

    if current_job and current_job.job_dir.exists():
        shutil.rmtree(current_job.job_dir, ignore_errors=True)

    job = Job()
    job.job_dir.mkdir(parents=True, exist_ok=True)

    if copy_input:
        input_path = job.job_dir / original_filename
        shutil.copy2(file_path, input_path)
    else:
        input_path = Path(file_path)

    # Load mesh scene preserving grouping
    scene = load_mesh_scene(str(input_path))

    # Discover regions (USD → JSON → single fallback)
    suffix = Path(original_filename).suffix.lower()
    if suffix in {".usd", ".usda", ".usdc"}:
        discovery = discover_regions(str(input_path), json_mapping)
    else:
        # Non-USD: always fallback_single with one region = all geometry
        all_prims = list(scene.geometry.keys())
        discovery = RegionDiscoveryResult(
            regions=[DiscoveredRegion(id="all_regions", prim_paths=all_prims)],
            region_source="fallback_single",
        )
    job.region_discovery = discovery

    # Export one STL per region
    region_dir = str(job.job_dir / "regions")
    job.region_stls = export_region_stls(scene, discovery.regions, region_dir)

    # Keep a combined STL for preview (downstream steps still use this)
    combined = str(job.job_dir / "model.stl")
    _write_combined_stl(scene, combined)
    job.stl_path = combined

    # Preview GLB — multi-primitive so frontend can hide/ghost regions
    # before the sim runs and identify which prim is which visually.
    preview_path = str(job.job_dir / "preview.glb")
    export_preview_multi_region_glb(scene, discovery.regions, preview_path)
    job.preview_glb_path = preview_path

    job.status = JobStatus.UPLOADING
    job.message = "Mesh uploaded, regions detected"
    current_job = job
    return job


def _write_combined_stl(scene, path: str) -> None:
    import trimesh
    combined = trimesh.util.concatenate(list(scene.geometry.values()))
    combined.export(path, file_type="stl")


def _export_preview_from_scene(scene, path: str) -> None:
    """Flatten all geometry into one mesh before export.

    USD files can have hundreds of prims; exporting the Scene preserves that
    hierarchy and three.js's GLTFLoader hits a recursion-depth limit on
    deeply-nested node trees. A single concatenated mesh sidesteps that.
    """
    import trimesh

    geometries = list(scene.geometry.values())
    if not geometries:
        # Nothing to preview; write an empty GLB so the endpoint doesn't 404.
        trimesh.Scene().export(path, file_type="glb")
        return
    combined = trimesh.util.concatenate(geometries)
    combined.export(path, file_type="glb")


def _mesh_pipeline_commands(case_dir: str) -> list[list[str]]:
    """Commands to run in order for multi-region meshing."""
    return [
        ["blockMesh", "-case", case_dir],
        ["surfaceFeatureExtract", "-case", case_dir],
        ["snappyHexMesh", "-overwrite", "-case", case_dir],
        # -cellZones (not -cellZonesOnly): splits by cellZones and lets cells
        # that are outside every STL go into a residual background region we
        # don't list in regionProperties, so the solver ignores it. With
        # -cellZonesOnly, any un-zoned cell makes splitMeshRegions abort.
        ["splitMeshRegions", "-cellZones", "-overwrite", "-case", case_dir],
    ]


def _compute_bounds(job: "Job") -> Bounds:
    import trimesh
    m = trimesh.load(job.stl_path, force="mesh")
    bb = m.bounds
    padding = (bb[1] - bb[0]) * 0.1
    return Bounds(
        x_min=float(bb[0][0] - padding[0]), x_max=float(bb[1][0] + padding[0]),
        y_min=float(bb[0][1] - padding[1]), y_max=float(bb[1][1] + padding[1]),
        z_min=float(bb[0][2] - padding[2]), z_max=float(bb[1][2] + padding[2]),
    )


def _compute_inside_point(stl_path: str) -> tuple[float, float, float]:
    """Find a point that lies inside the STL volume for snappy's `insidePoint`.

    Strategy: (1) try mesh centroid — good for roughly convex shapes.
    (2) if centroid isn't inside (common for non-convex / hollow shells),
    use `trimesh.sample.volume_mesh` which samples points INSIDE the mesh.
    (3) as a last resort, offset a vertex slightly toward the centroid.

    snappyHexMesh uses this point to flood-fill the cellZone, so it must be
    on the solid side of the surface; otherwise the cellZone ends up empty.
    """
    import trimesh
    m = trimesh.load(stl_path, force="mesh")
    centroid = m.centroid
    try:
        if bool(m.contains([centroid])[0]):
            return (float(centroid[0]), float(centroid[1]), float(centroid[2]))
    except Exception:
        pass  # contains() can fail on non-watertight meshes
    try:
        samples = trimesh.sample.volume_mesh(m, 10)
        if len(samples) > 0:
            p = samples[0]
            return (float(p[0]), float(p[1]), float(p[2]))
    except Exception:
        pass
    # Fallback: offset a vertex 1% of mesh extent toward the centroid.
    v = m.vertices[0]
    extent = float(max(m.extents)) or 1.0
    direction = centroid - v
    norm = float((direction ** 2).sum() ** 0.5) or 1.0
    p = v + direction / norm * extent * 0.01
    return (float(p[0]), float(p[1]), float(p[2]))


def _pick_location_in_mesh(bounds: Bounds) -> tuple[float, float, float]:
    """Pick a point inside the bbox but outside any STL (corner quarter-padding)."""
    pad_x = (bounds.x_max - bounds.x_min) * 0.025
    pad_y = (bounds.y_max - bounds.y_min) * 0.025
    pad_z = (bounds.z_max - bounds.z_min) * 0.025
    return (
        bounds.x_min + pad_x,
        bounds.y_min + pad_y,
        bounds.z_min + pad_z,
    )


def _update_solver_progress(job: "Job", frac: float) -> None:
    """Solver progress maps 0..1 → 0.5..0.9."""
    job.progress = 0.5 + frac * 0.4


async def _run_meshing_and_split(
    job: "Job",
    config_regions: list[dict],
    h_convection: float,
    t_ambient: float,
) -> None:
    """Stage 1 case gen + blockMesh/surfaceFeatureExtract/snappy/split + stage 2 case gen."""
    case_dir = str(job.job_dir / "case")
    job.case_dir = case_dir

    bounds = _compute_bounds(job)
    loc = _pick_location_in_mesh(bounds)

    region_specs: list[RegionSpec] = [
        RegionSpec(
            id=rc["id"],
            stl_path=job.region_stls[rc["id"]],
            material=get_material(rc["material"]),
            is_heat_source=rc["is_heat_source"],
            power_watts=float(rc["power_watts"]),
            inside_point=_compute_inside_point(job.region_stls[rc["id"]]),
        )
        for rc in config_regions
    ]

    generate_case_stage1(case_dir, region_specs, bounds, loc)

    job.progress = 0.1
    cmds = _mesh_pipeline_commands(case_dir)
    for i, cmd in enumerate(cmds):
        job.message = f"Running {cmd[0]}..."
        await _run_openfoam_command(cmd)
        job.progress = 0.1 + (i + 1) * (0.35 / len(cmds))  # 0.1 → 0.45

    job.progress = 0.45
    job.message = "Populating per-region case files..."
    surviving = generate_case_stage2(case_dir, region_specs, h_convection, t_ambient)
    if len(surviving) < len(region_specs):
        dropped = sorted(set(r.id for r in region_specs) - set(r.id for r in surviving))
        logger.warning(
            "Dropped %d region(s) with no mesh after split: %s",
            len(dropped), ", ".join(dropped),
        )
    job.progress = 0.5

    job._region_specs = surviving  # postprocess reads only meshed regions


async def _run_cht_solver(job: "Job") -> None:
    case_dir = job.case_dir
    await _run_openfoam_command(
        ["chtMultiRegionSimpleFoam", "-case", case_dir],
        progress_callback=lambda p: _update_solver_progress(job, p),
    )


async def _run_postprocess(job: "Job") -> None:
    case_dir = job.case_dir
    region_ids = [r.id for r in job._region_specs]

    surfaces = read_cht_multi_region(case_dir, region_ids)
    merged = merge_region_surfaces(surfaces)

    result_path = str(job.job_dir / "result.glb")
    write_multi_region_glb(
        surfaces,
        global_t_min=merged["global_t_min"],
        global_t_max=merged["global_t_max"],
        output_path=result_path,
    )
    job.result_glb_path = result_path

    screenshot_path = str(OUTPUT_DIR / f"{job.id}_heatmap.png")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    render_screenshot(
        merged["vertices"], merged["faces"], merged["temperature"],
        screenshot_path,
    )
    job.screenshot_path = screenshot_path

    job.result_meta = {
        "global_t_min": merged["global_t_min"],
        "global_t_max": merged["global_t_max"],
        "per_region": merged["per_region"],
        "total_vertex_count": int(len(merged["vertices"])),
        "total_face_count": int(len(merged["faces"])),
    }


async def run_simulation(sim_config: dict) -> None:
    """Execute full CHT pipeline. sim_config is the validated API body as a plain dict:
        {"regions": [RegionConfigIn.model_dump()...], "h_convection": float, "t_ambient": float}
    """
    global current_job
    job = current_job
    if not job or not job.stl_path:
        raise ValueError("No mesh uploaded")

    try:
        job.status = JobStatus.MESHING
        job.progress = 0.05
        job.message = "Preparing case..."
        await _run_meshing_and_split(
            job,
            sim_config["regions"],
            sim_config["h_convection"],
            sim_config["t_ambient"],
        )

        job.status = JobStatus.SOLVING
        job.progress = 0.5
        job.message = "Running chtMultiRegionSimpleFoam..."
        await _run_cht_solver(job)

        job.status = JobStatus.POST_PROCESSING
        job.progress = 0.9
        job.message = "Generating result glTF..."
        await _run_postprocess(job)

        job.status = JobStatus.DONE
        job.progress = 1.0
        job.message = "Simulation complete"
    except Exception as e:
        logger.exception("Pipeline error")
        job.status = JobStatus.ERROR
        job.error = str(e)
        job.message = f"Error: {e}"


async def _run_openfoam_command(
    cmd: list[str],
    progress_callback=None,
) -> str:
    """Run an OpenFOAM command via subprocess."""
    logger.info(f"Running: {' '.join(cmd)}")

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env={**os.environ, "FOAM_ABORT": ""},
    )

    output_lines = []
    iteration_count = 0
    total_iterations = 50

    while True:
        line = await process.stdout.readline()
        if not line:
            break
        decoded = line.decode("utf-8", errors="replace").strip()
        output_lines.append(decoded)

        if progress_callback and decoded.startswith("Time = "):
            try:
                time_val = float(decoded.split("=")[1].strip())
                progress_callback(min(time_val / total_iterations, 1.0))
            except (ValueError, IndexError):
                pass

    await process.wait()

    full_output = "\n".join(output_lines)

    if process.returncode != 0:
        logger.error(f"Command failed (exit {process.returncode}):\n{full_output[-2000:]}")
        raise RuntimeError(
            f"OpenFOAM command failed: {' '.join(cmd)}\n"
            f"Exit code: {process.returncode}\n"
            f"Last output:\n{full_output[-1000:]}"
        )

    logger.info(f"Command completed: {' '.join(cmd)}")
    return full_output
