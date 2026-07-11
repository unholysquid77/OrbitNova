from __future__ import annotations

from itertools import combinations

from orbital_swarm.models import CloseApproach, SatelliteState
from orbital_swarm.orbital import apply_avoidance_burn, distance_km, predicted_position_for_satellite


def predict_close_approaches(
    satellites: list[SatelliteState],
    time_s: float,
    horizon_s: float,
    step_s: float,
    danger_radius_km: float,
) -> list[CloseApproach]:
    approaches: list[CloseApproach] = []

    for sat_a, sat_b in combinations(satellites, 2):
        min_distance = float("inf")
        min_step = 0

        steps = max(1, int(horizon_s // step_s))
        for step_index in range(1, steps + 1):
            query_time = time_s + step_index * step_s
            pos_a = predicted_position_for_satellite(sat_a, query_time)
            pos_b = predicted_position_for_satellite(sat_b, query_time)
            miss_distance = distance_km(pos_a, pos_b)
            if miss_distance < min_distance:
                min_distance = miss_distance
                min_step = step_index

        if min_distance < danger_radius_km:
            approaches.append(
                CloseApproach(
                    sat_a=sat_a.sat_id,
                    sat_b=sat_b.sat_id,
                    time_to_ca_s=min_step * step_s,
                    miss_distance_km=min_distance,
                    step_index=min_step,
                )
            )

    return approaches


def maneuver_score(satellite: SatelliteState) -> float:
    fuel_margin = satellite.fuel_kg * 1.2
    mission_penalty = 20.0 if satellite.assigned_debris_id else 5.0
    priority_penalty = satellite.priority * 8.0
    cooldown_penalty = 60.0 if satellite.avoidance_cooldown_steps > 0 else 0.0
    return fuel_margin - mission_penalty - priority_penalty - cooldown_penalty


def resolve_close_approach(sat_a: SatelliteState, sat_b: SatelliteState) -> tuple[SatelliteState, SatelliteState, float]:
    score_a = maneuver_score(sat_a)
    score_b = maneuver_score(sat_b)
    mover = sat_a if score_a >= score_b else sat_b
    keeper = sat_b if mover is sat_a else sat_a

    phase_shift_deg = 1.4 if mover is sat_a else -1.4
    altitude_shift_km = 2.0 if mover is sat_a else -2.0
    fuel_cost_kg = 0.08
    apply_avoidance_burn(mover, phase_shift_deg=phase_shift_deg, altitude_shift_km=altitude_shift_km, fuel_cost_kg=fuel_cost_kg)
    mover.status = "avoiding"
    return mover, keeper, fuel_cost_kg
