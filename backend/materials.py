"""Material library for thermal simulation — k, rho, Cp with labels."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MaterialProps:
    k: float       # Thermal conductivity, W/(m·K)
    rho: float     # Density, kg/m^3
    Cp: float      # Specific heat, J/(kg·K)
    label: str     # UI-friendly name


MATERIALS: dict[str, MaterialProps] = {
    "aluminum": MaterialProps(k=237.0, rho=2700.0, Cp=897.0, label="Aluminum"),
    "copper":   MaterialProps(k=401.0, rho=8960.0, Cp=385.0, label="Copper"),
    "steel":    MaterialProps(k=50.0,  rho=7850.0, Cp=450.0, label="Steel"),
    "fr4":      MaterialProps(k=0.3,   rho=1850.0, Cp=820.0, label="FR4 (PCB)"),
    "silicon":  MaterialProps(k=148.0, rho=2329.0, Cp=712.0, label="Silicon (die)"),
    "abs":      MaterialProps(k=0.17,  rho=1040.0, Cp=1465.0, label="ABS (plastic)"),
}


def get_material(key: str) -> MaterialProps:
    """Look up material by key; raises KeyError if unknown."""
    return MATERIALS[key]
