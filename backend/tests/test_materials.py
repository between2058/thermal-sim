import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.materials import MATERIALS, MaterialProps, get_material


def test_materials_contains_required_keys():
    required = {"aluminum", "copper", "steel", "fr4", "silicon", "abs"}
    assert required <= set(MATERIALS.keys())


def test_material_props_have_physical_fields():
    m = MATERIALS["aluminum"]
    assert isinstance(m, MaterialProps)
    assert m.k > 0
    assert m.rho > 0
    assert m.Cp > 0
    assert m.label


def test_get_material_lookup():
    m = get_material("silicon")
    assert m.k == 148.0


def test_get_material_unknown_raises():
    with pytest.raises(KeyError):
        get_material("unobtanium")


def test_get_materials_endpoint_returns_all_materials():
    client = TestClient(app)
    r = client.get("/api/materials")
    assert r.status_code == 200
    data = r.json()
    assert "aluminum" in data
    assert data["aluminum"]["k"] == 237.0
    assert data["aluminum"]["label"] == "Aluminum"
    assert "silicon" in data and data["silicon"]["k"] == 148.0
