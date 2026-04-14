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
    assert m.k == 148


def test_get_material_unknown_raises():
    import pytest
    with pytest.raises(KeyError):
        get_material("unobtanium")
