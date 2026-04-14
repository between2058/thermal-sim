"""Parse OpenFOAM polyMesh/boundary, classify patches into external vs interface."""

import re
from pathlib import Path


def parse_boundary_file(path: str) -> list[str]:
    """Return the list of patch names in a polyMesh/boundary file."""
    text = Path(path).read_text()
    start = text.find("(")
    if start < 0:
        return []
    body = text[start + 1:]
    depth = 1
    end = 0
    for i, ch in enumerate(body):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                end = i
                break
    body = body[:end]

    names: list[str] = []
    for match in re.finditer(r"(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\{", body):
        names.append(match.group(1))
    return names


def classify_patches(
    region_id: str,
    patch_names: list[str],
    region_ids: list[str],
) -> tuple[list[str], list[str]]:
    """Split patches into (interface, external) for this region.

    Interface patches follow the convention `<region_id>_to_<other_region_id>`
    where `other_region_id` is also in `region_ids`.
    """
    interface: list[str] = []
    external: list[str] = []
    for name in patch_names:
        matched_interface = False
        if name.startswith(f"{region_id}_to_"):
            other = name[len(region_id) + 4:]
            if other in region_ids:
                interface.append(name)
                matched_interface = True
        if not matched_interface:
            external.append(name)
    return interface, external
