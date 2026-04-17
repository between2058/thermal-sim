"""Unified region discovery: USD material binding → JSON mapping → single fallback."""

import re
from dataclasses import dataclass
from typing import Literal, Optional

from .prim_glob import apply_mapping
from .usd_materials import is_lookdev_prim, read_usd_material_bindings

RegionSource = Literal["usd_material", "json_mapping", "fallback_single"]


@dataclass
class DiscoveredRegion:
    id: str
    prim_paths: list[str]


@dataclass
class RegionDiscoveryResult:
    regions: list[DiscoveredRegion]
    region_source: RegionSource


def _sanitize_region_id(material_path: str) -> str:
    """Convert '/Root/Materials/FR4' -> 'fr4'."""
    leaf = material_path.rstrip("/").split("/")[-1]
    s = re.sub(r"[^A-Za-z0-9]+", "_", leaf).strip("_").lower()
    return s or "unnamed"


def _all_mesh_prims(usd_path: str) -> list[str]:
    from pxr import Usd

    stage = Usd.Stage.Open(usd_path)
    return sorted(
        str(p.GetPath())
        for p in stage.Traverse()
        if p.GetTypeName() == "Mesh" and not is_lookdev_prim(str(p.GetPath()))
    )


def discover_regions(
    usd_path: str,
    json_mapping: Optional[dict[str, str]] = None,
) -> RegionDiscoveryResult:
    """Decide regions via hybrid strategy. Priority: USD material > JSON > single."""
    usd_bindings = read_usd_material_bindings(usd_path)

    if usd_bindings is not None:
        regions = [
            DiscoveredRegion(id=_sanitize_region_id(mat), prim_paths=prims)
            for mat, prims in sorted(usd_bindings.items())
        ]
        return RegionDiscoveryResult(regions=regions, region_source="usd_material")

    all_prims = _all_mesh_prims(usd_path)

    if json_mapping:
        assigned, _unmatched = apply_mapping(all_prims, json_mapping)
        by_region: dict[str, list[str]] = {}
        for prim, rid in assigned.items():
            by_region.setdefault(rid, []).append(prim)
        regions = [
            DiscoveredRegion(id=rid, prim_paths=sorted(prims))
            for rid, prims in sorted(by_region.items())
        ]
        if regions:
            return RegionDiscoveryResult(regions=regions, region_source="json_mapping")

    return RegionDiscoveryResult(
        regions=[DiscoveredRegion(id="all_regions", prim_paths=all_prims)],
        region_source="fallback_single",
    )
