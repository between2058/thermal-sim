import pytest

from backend.pipeline import _mesh_pipeline_commands


def test_mesh_pipeline_command_sequence():
    """Pipeline runs: blockMesh → surfaceFeatureExtract → snappyHexMesh → splitMeshRegions."""
    cmds = _mesh_pipeline_commands("/tmp/case")
    binaries = [c[0] for c in cmds]
    assert binaries == [
        "blockMesh",
        "surfaceFeatureExtract",
        "snappyHexMesh",
        "splitMeshRegions",
    ]
    split = next(c for c in cmds if c[0] == "splitMeshRegions")
    assert "-cellZonesOnly" in split
    assert "-overwrite" in split
    snappy = next(c for c in cmds if c[0] == "snappyHexMesh")
    assert "-overwrite" in snappy
