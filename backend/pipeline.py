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

from .case_generator import SimConfig, generate_case
from .mesh_convert import (
    export_preview_glb,
    export_stl,
    export_region_stls,
    get_mesh_bounds,
    load_mesh,
    load_mesh_scene,
    repair_mesh,
    split_face_groups,
)
from .postprocess import build_result_glb, read_openfoam_vtk, render_screenshot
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
) -> Job:
    """Create job, discover regions, export per-region STLs."""
    global current_job

    if current_job and current_job.job_dir.exists():
        shutil.rmtree(current_job.job_dir, ignore_errors=True)

    job = Job()
    job.job_dir.mkdir(parents=True, exist_ok=True)

    input_path = job.job_dir / original_filename
    shutil.copy2(file_path, input_path)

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

    # Preview GLB
    preview_path = str(job.job_dir / "preview.glb")
    _export_preview_from_scene(scene, preview_path)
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
    scene.export(path, file_type="glb")


async def run_simulation(config: SimConfig) -> None:
    """Run the full simulation pipeline on the current job."""
    global current_job
    job = current_job

    if not job or not job.stl_path:
        raise ValueError("No mesh uploaded")

    try:
        job.status = JobStatus.MESHING
        job.progress = 0.1
        job.message = "Generating volume mesh..."
        await _run_volume_meshing(job)

        job.status = JobStatus.SETTING_UP
        job.progress = 0.3
        job.message = "Setting up OpenFOAM case..."
        await _run_case_setup(job, config)

        job.status = JobStatus.SOLVING
        job.progress = 0.4
        job.message = "Running laplacianFoam solver..."
        await _run_solver(job)

        job.status = JobStatus.POST_PROCESSING
        job.progress = 0.8
        job.message = "Generating heatmap..."
        await _run_postprocess(job)

        job.status = JobStatus.DONE
        job.progress = 1.0
        job.message = "Simulation complete"

    except Exception as e:
        logger.exception("Pipeline error")
        job.status = JobStatus.ERROR
        job.error = str(e)
        job.message = f"Error: {e}"


async def _run_volume_meshing(job: Job) -> None:
    """Generate OpenFOAM case, run blockMesh + snappyHexMesh."""
    import trimesh

    mesh = trimesh.load(job.stl_path, force="mesh")
    bounds = get_mesh_bounds(mesh)
    face_groups = split_face_groups(mesh)

    case_dir = str(job.job_dir / "case")
    job.case_dir = case_dir

    # Store bounds/groups for later use (case setup needs them)
    job._mesh_bounds = bounds
    job._face_groups = face_groups


async def _run_case_setup(job: Job, config: SimConfig) -> None:
    """Generate OpenFOAM case files, then run meshing tools."""
    case_dir = job.case_dir
    generate_case(
        case_dir, job.stl_path, job._mesh_bounds, job._face_groups, config
    )

    case_path = Path(case_dir)
    (case_path / "case.foam").touch()

    job.message = "Running blockMesh..."
    await _run_openfoam_command(["blockMesh", "-case", case_dir])

    job.progress = 0.35
    job.message = "Running snappyHexMesh..."

    await _run_openfoam_command(
        ["snappyHexMesh", "-overwrite", "-case", case_dir]
    )


async def _run_solver(job: Job) -> None:
    """Run laplacianFoam."""
    case_dir = job.case_dir
    await _run_openfoam_command(
        ["laplacianFoam", "-case", case_dir],
        progress_callback=lambda p: _update_solver_progress(job, p),
    )


async def _run_postprocess(job: Job) -> None:
    """Read results, generate glTF and PNG."""
    case_dir = job.case_dir
    result = read_openfoam_vtk(case_dir)

    result_glb_path = str(job.job_dir / "result.glb")
    meta = build_result_glb(
        result["vertices"],
        result["faces"],
        result["temperature"],
        result_glb_path,
    )
    job.result_glb_path = result_glb_path
    job.result_meta = meta

    screenshot_path = str(OUTPUT_DIR / f"{job.id}_heatmap.png")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    render_screenshot(
        result["vertices"],
        result["faces"],
        result["temperature"],
        screenshot_path,
    )
    job.screenshot_path = screenshot_path


def _update_solver_progress(job: Job, progress_frac: float) -> None:
    """Update job progress during solving (maps 0-1 to 0.4-0.8)."""
    job.progress = 0.4 + progress_frac * 0.4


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
