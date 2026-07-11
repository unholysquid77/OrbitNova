from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OrbitalElements:
    semi_major_axis_km: float
    inclination_deg: float
    raan_deg: float
    phase_deg: float

    def copy(self) -> "OrbitalElements":
        return OrbitalElements(
            semi_major_axis_km=self.semi_major_axis_km,
            inclination_deg=self.inclination_deg,
            raan_deg=self.raan_deg,
            phase_deg=self.phase_deg,
        )


@dataclass
class DebrisState:
    debris_id: str
    orbit: OrbitalElements
    size_class: str
    priority: int
    captured: bool = False
    captured_by: str | None = None
    captured_at_s: float | None = None


@dataclass
class TransferPlan:
    target_debris_id: str
    start_time_s: float
    eta_s: float
    delta_v_m_s: float
    fuel_cost_kg: float
    start_orbit: OrbitalElements
    target_orbit: OrbitalElements

    @property
    def end_time_s(self) -> float:
        return self.start_time_s + self.eta_s


@dataclass
class SatelliteState:
    sat_id: str
    orbit: OrbitalElements
    fuel_kg: float
    dry_mass_kg: float
    max_delta_v_m_s: float
    priority: int
    confidence: float = 1.0
    status: str = "idle"
    assigned_debris_id: str | None = None
    transfer_plan: TransferPlan | None = None
    collected_debris: list[str] = field(default_factory=list)
    comms_log: list[dict[str, Any]] = field(default_factory=list)
    maneuvers: int = 0
    avoidance_cooldown_steps: int = 0

    def available(self) -> bool:
        return self.fuel_kg > 0.0 and self.transfer_plan is None


@dataclass
class Bid:
    sat_id: str
    debris_id: str
    score: float
    delta_v_m_s: float
    fuel_cost_kg: float
    eta_s: float
    station_id: str | None = None
    return_delta_v_m_s: float = 0.0
    return_fuel_cost_kg: float = 0.0


@dataclass
class CloseApproach:
    sat_a: str
    sat_b: str
    time_to_ca_s: float
    miss_distance_km: float
    step_index: int


@dataclass
class MissionEvent:
    time_s: float
    event_type: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "time_s": round(self.time_s, 2),
            "event_type": self.event_type,
            "message": self.message,
            "metadata": self.metadata,
        }
