"""Read USD material bindings and group prim paths by material."""

from collections import defaultdict
from pathlib import Path
from typing import Optional


def read_usd_material_bindings(usd_path: str) -> Optional[dict[str, list[str]]]:
    """Parse material:binding for every Mesh prim in the USD stage.

    Returns:
        None if no prim has a material binding (caller should fall back).
        Otherwise: {material_prim_path: [prim_path, ...]} with prim paths sorted.
    """
    if not Path(usd_path).exists():
        raise FileNotFoundError(usd_path)

    from pxr import Usd, UsdShade  # lazy import so tests without pxr still collect

    stage = Usd.Stage.Open(usd_path)
    if stage is None:
        raise ValueError(f"Could not open USD stage: {usd_path}")

    groups: dict[str, list[str]] = defaultdict(list)
    for prim in stage.Traverse():
        if prim.GetTypeName() != "Mesh":
            continue
        binding_api = UsdShade.MaterialBindingAPI(prim)
        bound = binding_api.ComputeBoundMaterial()[0]
        if bound and bound.GetPrim().IsValid():
            mat_path = str(bound.GetPrim().GetPath())
            groups[mat_path].append(str(prim.GetPath()))

    if not groups:
        return None

    return {k: sorted(v) for k, v in groups.items()}
