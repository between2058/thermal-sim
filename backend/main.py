"""FastAPI application for thermal simulation POC."""

import asyncio
import json
import json as _json
import logging
import os
import tempfile
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

INPUT_DIR = Path(os.environ.get("THERMAL_INPUT_DIR", "/app/input")).resolve()
MESH_EXTS = (".usd", ".usda", ".usdc", ".glb", ".gltf", ".stl")

from .materials import MATERIALS
from .mesh_convert import load_mesh_scene
from .pipeline import (
    JobStatus,
    create_upload_job,
    get_current_job,
    run_simulation,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Phidias Thermal Simulation", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RegionConfigIn(BaseModel):
    id: str
    material: str
    is_heat_source: bool
    power_watts: float


class SimulateRequest(BaseModel):
    regions: list[RegionConfigIn]
    h_convection: float
    t_ambient: float


class UploadPathRequest(BaseModel):
    path: str
    regions_json_path: str | None = None


def _resolve_input(rel_path: str) -> Path:
    """Resolve rel_path under INPUT_DIR, rejecting traversal."""
    candidate = (INPUT_DIR / rel_path).resolve()
    try:
        candidate.relative_to(INPUT_DIR)
    except ValueError:
        raise HTTPException(400, "Path escapes INPUT_DIR")
    if not candidate.is_file():
        raise HTTPException(404, f"File not found: {rel_path}")
    return candidate


def _summarize_region(region, scene_geom_by_name) -> dict:
    """Compute prim_count, volume, bbox for UI display."""
    import trimesh
    meshes = [
        scene_geom_by_name[p.split("/")[-1]]
        for p in region.prim_paths
        if p.split("/")[-1] in scene_geom_by_name
    ]
    if not meshes:
        return {"id": region.id, "prim_count": 0, "volume": 0.0, "bbox": None}
    merged = trimesh.util.concatenate(meshes)
    bb = merged.bounds.tolist()
    return {
        "id": region.id,
        "prim_count": len(region.prim_paths),
        "volume": float(merged.volume) if merged.volume > 0 else 0.0,
        "bbox": [bb[0], bb[1]],
    }


@app.post("/api/upload")
async def upload_mesh(
    file: UploadFile = File(...),
    regions_json: UploadFile | None = File(None),
):
    """Upload a mesh (optionally with JSON region mapping); return regions[]."""
    if not file.filename:
        raise HTTPException(400, "No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in MESH_EXTS:
        raise HTTPException(400, f"Unsupported format: {ext}")

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    json_mapping = None
    if regions_json is not None:
        json_mapping = _json.loads((await regions_json.read()).decode("utf-8"))

    try:
        job = create_upload_job(tmp_path, file.filename, json_mapping=json_mapping)
        scene = load_mesh_scene(str(job.job_dir / file.filename))
        return {
            "job_id": job.id,
            "message": job.message,
            "preview_url": f"/api/preview/{job.id}",
            "regions": [
                _summarize_region(r, scene.geometry)
                for r in job.region_discovery.regions
            ],
            "region_source": job.region_discovery.region_source,
        }
    except Exception as e:
        logger.exception("Upload failed")
        raise HTTPException(500, f"Mesh conversion failed: {e}")
    finally:
        os.unlink(tmp_path)


@app.get("/api/inputs")
async def list_inputs():
    """List mesh files available under the INPUT_DIR mount."""
    if not INPUT_DIR.exists():
        return {"inputs": [], "input_dir": str(INPUT_DIR)}
    files = []
    for p in sorted(INPUT_DIR.rglob("*")):
        if p.is_file() and p.suffix.lower() in MESH_EXTS:
            try:
                size = p.stat().st_size
            except OSError:
                continue
            files.append({
                "path": str(p.relative_to(INPUT_DIR)),
                "size_bytes": size,
            })
    return {"inputs": files, "input_dir": str(INPUT_DIR)}


@app.post("/api/upload-path")
async def upload_by_path(req: UploadPathRequest):
    """Register a file already present on the INPUT_DIR mount (no body upload).

    Skips the multipart body and the work-dir copy so nested USD references
    (SubUSDs/, materials/, textures/) keep resolving from the original path.
    """
    src = _resolve_input(req.path)
    if src.suffix.lower() not in MESH_EXTS:
        raise HTTPException(400, f"Unsupported format: {src.suffix}")

    json_mapping = None
    if req.regions_json_path:
        mapping_file = _resolve_input(req.regions_json_path)
        json_mapping = _json.loads(mapping_file.read_text(encoding="utf-8"))

    try:
        job = create_upload_job(
            str(src), src.name, json_mapping=json_mapping, copy_input=False,
        )
        scene = load_mesh_scene(str(src))
        return {
            "job_id": job.id,
            "message": job.message,
            "preview_url": f"/api/preview/{job.id}",
            "regions": [
                _summarize_region(r, scene.geometry)
                for r in job.region_discovery.regions
            ],
            "region_source": job.region_discovery.region_source,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("upload-path failed")
        raise HTTPException(500, f"Mesh conversion failed: {e}")


@app.get("/api/preview/{job_id}")
async def get_preview(job_id: str):
    """Return preview GLB for the uploaded mesh."""
    job = get_current_job()
    if not job or job.id != job_id:
        raise HTTPException(404, "Job not found")
    if not job.preview_glb_path or not Path(job.preview_glb_path).exists():
        raise HTTPException(404, "Preview not available")

    return FileResponse(
        job.preview_glb_path,
        media_type="model/gltf-binary",
        filename="preview.glb",
    )


@app.post("/api/simulate")
async def start_simulation(
    request: SimulateRequest, background_tasks: BackgroundTasks
):
    job = get_current_job()
    if not job:
        raise HTTPException(400, "No mesh uploaded. Upload a mesh first.")
    if job.status in (JobStatus.MESHING, JobStatus.SETTING_UP,
                      JobStatus.SOLVING, JobStatus.POST_PROCESSING):
        raise HTTPException(409, "Simulation already running")

    heat_sources = [r for r in request.regions if r.is_heat_source]
    if len(heat_sources) != 1:
        raise HTTPException(
            400,
            f"Exactly one heat-source region required (got {len(heat_sources)})",
        )
    if heat_sources[0].power_watts <= 0:
        raise HTTPException(400, "Heat-source power_watts must be > 0")
    if request.h_convection <= 0:
        raise HTTPException(400, "h_convection must be > 0")

    background_tasks.add_task(
        run_simulation,
        {
            "regions": [r.model_dump() for r in request.regions],
            "h_convection": request.h_convection,
            "t_ambient": request.t_ambient,
        },
    )
    return {"job_id": job.id, "message": "Simulation started"}


@app.get("/api/status/{job_id}")
async def get_status(job_id: str):
    """SSE stream of job status updates."""
    job = get_current_job()
    if not job or job.id != job_id:
        raise HTTPException(404, "Job not found")

    async def event_stream():
        last_status = None
        last_progress = None

        while True:
            if job.status != last_status or job.progress != last_progress:
                is_terminal = job.status in (JobStatus.DONE, JobStatus.ERROR)
                data = json.dumps({
                    "status": job.status.value,
                    "progress": job.progress,
                    "message": job.message,
                    "error": job.error,
                    **({"result_meta": job.result_meta} if is_terminal else {}),
                })
                yield f"data: {data}\n\n"
                last_status = job.status
                last_progress = job.progress

                if is_terminal:
                    break

            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/api/poll/{job_id}")
async def poll_status(job_id: str):
    """JSON polling endpoint for job status (fallback for SSE)."""
    job = get_current_job()
    if not job or job.id != job_id:
        raise HTTPException(404, "Job not found")
    return {
        "status": job.status.value,
        "progress": job.progress,
        "message": job.message,
        "error": job.error,
        "result_meta": job.result_meta,
    }


@app.get("/api/result/{job_id}")
async def get_result(job_id: str):
    """Return result GLB with temperature vertex colors."""
    job = get_current_job()
    if not job or job.id != job_id:
        raise HTTPException(404, "Job not found")
    if job.status != JobStatus.DONE:
        raise HTTPException(400, f"Job not done yet (status: {job.status.value})")
    if not job.result_glb_path or not Path(job.result_glb_path).exists():
        raise HTTPException(404, "Result not available")

    return FileResponse(
        job.result_glb_path,
        media_type="model/gltf-binary",
        filename="thermal_result.glb",
    )


@app.get("/api/result/{job_id}/screenshot")
async def get_screenshot(job_id: str):
    """Return heatmap PNG screenshot."""
    job = get_current_job()
    if not job or job.id != job_id:
        raise HTTPException(404, "Job not found")
    if job.status != JobStatus.DONE:
        raise HTTPException(400, f"Job not done yet (status: {job.status.value})")
    if not job.screenshot_path or not Path(job.screenshot_path).exists():
        raise HTTPException(404, "Screenshot not available")

    return FileResponse(
        job.screenshot_path,
        media_type="image/png",
        filename="thermal_heatmap.png",
    )


@app.get("/api/materials")
async def get_materials():
    """Return available materials with thermal properties."""
    return {
        key: {"k": m.k, "rho": m.rho, "Cp": m.Cp, "label": m.label}
        for key, m in MATERIALS.items()
    }


@app.get("/api/health")
async def health():
    return {"status": "ok"}
