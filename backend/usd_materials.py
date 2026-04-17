"""Read USD material bindings and group prim paths by material."""

from collections import defaultdict
from pathlib import Path
from typing import Optional

# Top-level subtrees (direct children of the pseudo-root, e.g. /World/Foo_UV)
# whose names end with these suffixes are lookdev helpers — flat UV texture
# layouts that sit alongside the actual device geometry. Excluded from load
# and discovery so they don't inflate the simulation bbox into an anisotropic
# slab. See GTC26_SPARK_LookDev.usd: /World/Spark_UV is a 5-mesh flat layout
# bound to the same materials as /World/SM_Spark.
_LOOKDEV_SUFFIXES: tuple[str, ...] = ("_UV",)


def is_lookdev_prim(prim_path: str) -> bool:
    """True if the prim lives under a top-level `*_UV` subtree."""
    parts = prim_path.strip("/").split("/")
    if len(parts) < 2:
        return False
    return any(parts[1].endswith(s) for s in _LOOKDEV_SUFFIXES)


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
        prim_path = str(prim.GetPath())
        if is_lookdev_prim(prim_path):
            continue
        binding_api = UsdShade.MaterialBindingAPI(prim)
        bound = binding_api.ComputeBoundMaterial()[0]
        if bound and bound.GetPrim().IsValid():
            mat_path = str(bound.GetPrim().GetPath())
            groups[mat_path].append(prim_path)

    if not groups:
        return None

    return {k: sorted(v) for k, v in groups.items()}
