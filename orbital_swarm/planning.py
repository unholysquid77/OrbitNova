from __future__ import annotations

from orbital_swarm.models import Bid, DebrisState, SatelliteState
from orbital_swarm.models import OrbitalElements
from orbital_swarm.orbital import estimate_transfer, estimate_transfer_between_orbits


def cheapest_return_station(
    target_orbit,
    stations: list[dict],
    time_s: float,
) -> tuple[str, float, float, float] | None:
    best: tuple[str, float, float, float] | None = None
    for station in stations:
        station_orbit = station["orbit"]
        if isinstance(station_orbit, dict):
            station_orbit = OrbitalElements(**station_orbit)
        delta_v, fuel_cost, eta_s = estimate_transfer_between_orbits(target_orbit, station_orbit, time_s)
        candidate = (station["station_id"], delta_v, fuel_cost, eta_s)
        if best is None or candidate[2] < best[2]:
            best = candidate
    return best


def score_bid(
    satellite: SatelliteState,
    debris: DebrisState,
    time_s: float,
    stations: list[dict] | None = None,
    enforce_station_return: bool = False,
    minimum_reserve_kg: float = 0.0,
) -> Bid | None:
    if debris.captured or not satellite.available():
        return None

    delta_v, fuel_cost, eta_s = estimate_transfer(satellite, debris, time_s)
    if fuel_cost >= satellite.fuel_kg or delta_v >= satellite.max_delta_v_m_s:
        return None

    station_id = None
    return_delta_v = 0.0
    return_fuel_cost = 0.0
    return_eta_s = 0.0
    if enforce_station_return and stations:
        return_plan = cheapest_return_station(debris.orbit, stations, time_s + eta_s)
        if return_plan is None:
            return None
        station_id, return_delta_v, return_fuel_cost, return_eta_s = return_plan
        total_fuel_need = fuel_cost + return_fuel_cost + minimum_reserve_kg
        total_delta_v_need = delta_v + return_delta_v
        if total_fuel_need > satellite.fuel_kg or total_delta_v_need > satellite.max_delta_v_m_s:
            return None

    workload_penalty = len(satellite.collected_debris) * 8.0
    confidence_bonus = (1.0 - satellite.confidence) * 10.0
    priority_bonus = debris.priority * 6.0
    score = (
        delta_v
        + 0.0025 * eta_s
        + return_delta_v * 0.35
        + 0.001 * return_eta_s
        + workload_penalty
        + confidence_bonus
        - priority_bonus
    )
    return Bid(
        sat_id=satellite.sat_id,
        debris_id=debris.debris_id,
        score=score,
        delta_v_m_s=delta_v,
        fuel_cost_kg=fuel_cost,
        eta_s=eta_s,
        station_id=station_id,
        return_delta_v_m_s=return_delta_v,
        return_fuel_cost_kg=return_fuel_cost,
    )


def distributed_auction(
    satellites: list[SatelliteState],
    debris_objects: list[DebrisState],
    time_s: float,
    stations: list[dict] | None = None,
    enforce_station_return: bool = False,
    minimum_reserve_kg: float = 0.0,
) -> tuple[dict[str, str], list[Bid]]:
    remaining_satellites = {sat.sat_id: sat for sat in satellites if sat.available()}
    remaining_debris = {debris.debris_id: debris for debris in debris_objects if not debris.captured}
    assignments: dict[str, str] = {}
    winning_bids: list[Bid] = []

    while remaining_satellites and remaining_debris:
        round_bids: list[Bid] = []
        for satellite in remaining_satellites.values():
            sat_bids = [
                score_bid(
                    satellite,
                    debris,
                    time_s,
                    stations=stations,
                    enforce_station_return=enforce_station_return,
                    minimum_reserve_kg=minimum_reserve_kg,
                )
                for debris in remaining_debris.values()
            ]
            valid_bids = [bid for bid in sat_bids if bid is not None]
            if valid_bids:
                round_bids.append(min(valid_bids, key=lambda bid: (bid.score, bid.eta_s, bid.sat_id)))

        if not round_bids:
            break

        winner = min(round_bids, key=lambda bid: (bid.score, bid.eta_s, bid.sat_id, bid.debris_id))
        assignments[winner.sat_id] = winner.debris_id
        winning_bids.append(winner)
        remaining_satellites.pop(winner.sat_id, None)
        remaining_debris.pop(winner.debris_id, None)

    return assignments, winning_bids
