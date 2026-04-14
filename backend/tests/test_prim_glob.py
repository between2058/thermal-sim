from backend.prim_glob import apply_mapping


def test_exact_path_match():
    mapping = {"/Root/Chips/GPU": "chip_die"}
    prims = ["/Root/Chips/GPU", "/Root/PCB/board"]
    assigned, unmatched = apply_mapping(prims, mapping)
    assert assigned == {"/Root/Chips/GPU": "chip_die"}
    assert unmatched == ["/Root/PCB/board"]


def test_glob_star_matches_children():
    mapping = {"/Root/PCB/*": "pcb"}
    prims = ["/Root/PCB/board_main", "/Root/PCB/board_aux", "/Root/Chip"]
    assigned, unmatched = apply_mapping(prims, mapping)
    assert assigned == {
        "/Root/PCB/board_main": "pcb",
        "/Root/PCB/board_aux": "pcb",
    }
    assert unmatched == ["/Root/Chip"]


def test_first_match_wins_with_overlap():
    mapping = {"/Root/Chips/GPU": "chip_die", "/Root/Chips/*": "other_chips"}
    prims = ["/Root/Chips/GPU", "/Root/Chips/Memory"]
    assigned, _ = apply_mapping(prims, mapping)
    assert assigned["/Root/Chips/GPU"] == "chip_die"
    assert assigned["/Root/Chips/Memory"] == "other_chips"


def test_double_star_recursive():
    mapping = {"/Root/Case/**": "case"}
    prims = ["/Root/Case/Top/Left", "/Root/Case/Bottom"]
    assigned, unmatched = apply_mapping(prims, mapping)
    assert assigned == {
        "/Root/Case/Top/Left": "case",
        "/Root/Case/Bottom": "case",
    }
    assert unmatched == []
