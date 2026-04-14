from pathlib import Path

import trimesh
import pytest
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).parent / "fixtures"


def test_upload_returns_region_list_from_fallback(tmp_path, monkeypatch):
    # Patch WORK_DIR before importing app so pipeline uses tmp_path
    import backend.pipeline as _pipeline
    monkeypatch.setattr(_pipeline, "WORK_DIR", tmp_path)

    from backend.main import app

    glb_path = tmp_path / "simple.glb"
    trimesh.creation.box(extents=(1, 1, 1)).export(str(glb_path))

    client = TestClient(app)
    with open(glb_path, "rb") as f:
        r = client.post("/api/upload", files={"file": ("simple.glb", f, "model/gltf-binary")})

    assert r.status_code == 200
    body = r.json()
    assert "job_id" in body
    assert "regions" in body
    assert "region_source" in body
    assert body["region_source"] == "fallback_single"
    assert len(body["regions"]) == 1
    r0 = body["regions"][0]
    assert {"id", "prim_count", "volume", "bbox"} <= set(r0.keys())
