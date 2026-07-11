from __future__ import annotations

import math

from orbital_swarm.models import DebrisState, OrbitalElements, SatelliteState, TransferPlan

EARTH_MU_KM3_S2 = 398600.4418


def wrap_degrees(angle_deg: float) -> float:
    return angle_deg % 360.0


def shortest_angle_delta_deg(a_deg: float, b_deg: float) -> float:
    delta = (a_deg - b_deg + 180.0) % 360.0 - 180.0
    return abs(delta)


def mean_motion_rad_s(semi_major_axis_km: float) -> float:
    return math.sqrt(EARTH_MU_KM3_S2 / (semi_major_axis_km ** 3))


def circular_speed_km_s(semi_major_axis_km: float) -> float:
    return math.sqrt(EARTH_MU_KM3_S2 / semi_major_axis_km)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def interpolate_orbit(start: OrbitalElements, target: OrbitalElements, t: float) -> OrbitalElements:
    return OrbitalElements(
        semi_major_axis_km=lerp(start.semi_major_axis_km, target.semi_major_axis_km, t),
        inclination_deg=lerp(start.inclination_deg, target.inclination_deg, t),
        raan_deg=lerp(start.raan_deg, target.raan_deg, t),
        phase_deg=wrap_degrees(lerp(start.phase_deg, target.phase_deg, t)),
    )


def propagated_orbit(orbit: OrbitalElements, time_s: float) -> OrbitalElements:
    phase_advance_deg = math.degrees(mean_motion_rad_s(orbit.semi_major_axis_km) * time_s)
    return OrbitalElements(
        semi_major_axis_km=orbit.semi_major_axis_km,
        inclination_deg=orbit.inclination_deg,
        raan_deg=orbit.raan_deg,
        phase_deg=wrap_degrees(orbit.phase_deg + phase_advance_deg),
    )


def position_km(orbit: OrbitalElements, time_s: float) -> tuple[float, float, float]:
    propagated = propagated_orbit(orbit, time_s)
    radius = propagated.semi_major_axis_km
    phase = math.radians(propagated.phase_deg)
    inclination = math.radians(propagated.inclination_deg)
    raan = math.radians(propagated.raan_deg)

    x_orb = radius * math.cos(phase)
    y_orb = radius * math.sin(phase)

    x = x_orb * math.cos(raan) - y_orb * math.cos(inclination) * math.sin(raan)
    y = x_orb * math.sin(raan) + y_orb * math.cos(inclination) * math.cos(raan)
    z = y_orb * math.sin(inclination)
    return (x, y, z)


def distance_km(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def estimate_transfer_between_orbits(
    source_orbit: OrbitalElements,
    target_orbit: OrbitalElements,
    time_s: float,
) -> tuple[float, float, float]:
    sat_now = propagated_orbit(source_orbit, time_s)
    debris_now = propagated_orbit(target_orbit, time_s)

    delta_a = abs(sat_now.semi_major_axis_km - debris_now.semi_major_axis_km)
    delta_i = abs(sat_now.inclination_deg - debris_now.inclination_deg)
    delta_raan = shortest_angle_delta_deg(sat_now.raan_deg, debris_now.raan_deg)
    delta_phase = shortest_angle_delta_deg(sat_now.phase_deg, debris_now.phase_deg)

    delta_v = 0.045 * delta_a + 0.9 * delta_i + 0.4 * delta_raan + 0.25 * delta_phase + 8.0
    eta_s = 900.0 + 18.0 * delta_a + 35.0 * delta_phase + 55.0 * delta_i + 20.0 * delta_raan
    fuel_cost_kg = 0.018 * delta_v + 0.04
    return delta_v, fuel_cost_kg, eta_s


def estimate_transfer(satellite: SatelliteState, debris: DebrisState, time_s: float) -> tuple[float, float, float]:
    return estimate_transfer_between_orbits(satellite.orbit, debris.orbit, time_s)


def plan_transfer(satellite: SatelliteState, debris: DebrisState, time_s: float) -> TransferPlan:
    delta_v, fuel_cost_kg, eta_s = estimate_transfer(satellite, debris, time_s)
    return TransferPlan(
        target_debris_id=debris.debris_id,
        start_time_s=time_s,
        eta_s=eta_s,
        delta_v_m_s=delta_v,
        fuel_cost_kg=fuel_cost_kg,
        start_orbit=satellite.orbit.copy(),
        target_orbit=debris.orbit.copy(),
    )


def orbit_for_satellite_at(satellite: SatelliteState, query_time_s: float) -> OrbitalElements:
    plan = satellite.transfer_plan
    if plan is None or query_time_s <= plan.start_time_s:
        return satellite.orbit.copy()

    if query_time_s >= plan.end_time_s:
        return plan.target_orbit.copy()

    progress = (query_time_s - plan.start_time_s) / max(plan.eta_s, 1.0)
    return interpolate_orbit(plan.start_orbit, plan.target_orbit, progress)


def predicted_position_for_satellite(satellite: SatelliteState, query_time_s: float) -> tuple[float, float, float]:
    orbit = orbit_for_satellite_at(satellite, query_time_s)
    return position_km(orbit, query_time_s)


def apply_transfer_progress(satellite: SatelliteState, current_time_s: float) -> None:
    _ = (satellite, current_time_s)


def apply_avoidance_burn(satellite: SatelliteState, phase_shift_deg: float, altitude_shift_km: float, fuel_cost_kg: float) -> None:
    satellite.orbit.phase_deg = wrap_degrees(satellite.orbit.phase_deg + phase_shift_deg)
    satellite.orbit.semi_major_axis_km += altitude_shift_km
    satellite.fuel_kg = max(0.0, satellite.fuel_kg - fuel_cost_kg)
    satellite.avoidance_cooldown_steps = 3
    satellite.maneuvers += 1
