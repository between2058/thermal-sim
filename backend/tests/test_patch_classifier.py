from backend.patch_classifier import classify_patches, parse_boundary_file


SAMPLE_BOUNDARY = """FoamFile
{
    version 2.0; format ascii; class polyBoundaryMesh; object boundary;
}
4
(
    chip_die_to_pcb
    {
        type mappedWall;
        nFaces 120;
        startFace 10000;
        sampleMode nearestPatchFace;
        sampleRegion pcb;
        samplePatch pcb_to_chip_die;
    }
    chip_die_to_case
    {
        type mappedWall;
        nFaces 40;
        startFace 10120;
        sampleMode nearestPatchFace;
        sampleRegion case;
        samplePatch case_to_chip_die;
    }
    chip_die
    {
        type patch;
        nFaces 300;
        startFace 10160;
    }
    outer
    {
        type patch;
        nFaces 24;
        startFace 10460;
    }
)
"""


def test_parse_boundary_extracts_patch_names(tmp_path):
    path = tmp_path / "boundary"
    path.write_text(SAMPLE_BOUNDARY)
    patches = parse_boundary_file(str(path))
    assert set(patches) == {"chip_die_to_pcb", "chip_die_to_case", "chip_die", "outer"}


def test_classify_separates_interface_from_external():
    patches = ["chip_die_to_pcb", "chip_die_to_case", "chip_die", "outer"]
    region_ids = ["chip_die", "pcb", "case"]
    interface, external = classify_patches("chip_die", patches, region_ids)
    assert set(interface) == {"chip_die_to_pcb", "chip_die_to_case"}
    assert set(external) == {"chip_die", "outer"}


def test_classify_ignores_other_region_interface_patches():
    patches = ["pcb_to_unknown", "pcb"]
    region_ids = ["pcb", "case"]
    interface, external = classify_patches("pcb", patches, region_ids)
    assert interface == []
    assert set(external) == {"pcb_to_unknown", "pcb"}
