"""Match prim paths against glob patterns for region assignment."""

import fnmatch


def _specificity(pattern: str) -> tuple[int, int]:
    """Higher specificity wins. Exact > single-star > double-star; longer wins."""
    has_wild = "*" in pattern
    has_double = "**" in pattern
    rank = 2 if not has_wild else (0 if has_double else 1)
    return (rank, len(pattern))


def _match(prim_path: str, pattern: str) -> bool:
    if "**" in pattern:
        base = pattern.replace("/**", "")
        return prim_path == base or prim_path.startswith(base + "/")
    return fnmatch.fnmatchcase(prim_path, pattern)


def apply_mapping(
    prim_paths: list[str],
    mapping: dict[str, str],
) -> tuple[dict[str, str], list[str]]:
    """Assign each prim path to a region id via the most-specific matching pattern.

    Returns:
        (assigned, unmatched)
        assigned: {prim_path: region_id}
        unmatched: list of prim paths with no matching pattern
    """
    sorted_patterns = sorted(mapping.keys(), key=_specificity, reverse=True)
    assigned: dict[str, str] = {}
    unmatched: list[str] = []
    for p in prim_paths:
        match = next((pat for pat in sorted_patterns if _match(p, pat)), None)
        if match is None:
            unmatched.append(p)
        else:
            assigned[p] = mapping[match]
    return assigned, unmatched
