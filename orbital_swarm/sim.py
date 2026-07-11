from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from orbital_swarm.models import DebrisState, MissionEvent, OrbitalElements, SatelliteState
from orbital_swarm.orbital import apply_transfer_progress, distance_km, estimate_transfer, plan_transfer, position_km, predicted_position_for_satellite
from orbital_swarm.planning import cheapest_return_station, distributed_auction
from orbital_swarm.risk import predict_close_approaches, resolve_close_approach


class MissionSimulator:
    def __init__(self, mission_config: dict, satellites: list[SatelliteState], debris_objects: list[DebrisState]):
        self.mission_config = mission_config
        self.satellites = satellites
        self.debris_objects = debris_objects
        self.time_s = 0.0
        self.step_count = 0
        self.events: list[MissionEvent] = []
        self.assignment_round = 0
        self.history: list[dict] = []

    @classmethod
    def from_config_dir(cls, config_dir: str | Path) -> "MissionSimulator":
        config_path = Path(config_dir)
        with open(config_path / "mission.json", "r", encoding="utf-8") as handle:
            mission = json.load(handle)
        with open(config_path / "satellites.json", "r", encoding="utf-8") as handle:
            satellites_json = json.load(handle)
        with open(config_path / "debris.json", "r", encoding="utf-8") as handle:
            debris_json = json.load(handle)

        satellites = [
            SatelliteState(
                sat_id=item["sat_id"],
                orbit=OrbitalElements(**item["orbit"]),
                fuel_kg=item["fuel_kg"],
                dry_mass_kg=item["dry_mass_kg"],
                max_delta_v_m_s=item["max_delta_v_m_s"],
                priority=item["priority"],
                confidence=item.get("confidence", 1.0),
            )
            for item in satellites_json["satellites"]
        ]
        debris_objects = [
            DebrisState(
                debris_id=item["debris_id"],
                orbit=OrbitalElements(**item["orbit"]),
                size_class=item["size_class"],
                priority=item["priority"],
            )
            for item in debris_json["debris"]
        ]
        return cls(mission_config=mission, satellites=satellites, debris_objects=debris_objects)

    def target_capture_count(self) -> int:
        return int(self.mission_config.get("capture_goal", 3))

    def captured_count(self) -> int:
        return sum(1 for debris in self.debris_objects if debris.captured)

    def remaining_fuel_kg(self) -> float:
        return round(sum(sat.fuel_kg for sat in self.satellites), 3)

    def add_event(self, event_type: str, message: str, metadata: dict | None = None) -> None:
        self.events.append(
            MissionEvent(
                time_s=self.time_s,
                event_type=event_type,
                message=message,
                metadata=metadata or {},
            )
        )

    def debris_by_id(self, debris_id: str) -> DebrisState:
        return next(debris for debris in self.debris_objects if debris.debris_id == debris_id)

    def satellite_by_id(self, sat_id: str) -> SatelliteState:
        return next(sat for sat in self.satellites if sat.sat_id == sat_id)

    def assign_tasks(self) -> None:
        if self.captured_count() >= self.target_capture_count():
            return

        assignments, bids = distributed_auction(
            self.satellites,
            self.debris_objects,
            self.time_s,
            stations=self.stations(),
            enforce_station_return=self.station_return_enforced(),
            minimum_reserve_kg=self.minimum_return_reserve_kg(),
        )
        if not assignments:
            return

        self.assignment_round += 1
        for bid in bids:
            satellite = self.satellite_by_id(bid.sat_id)
            debris = self.debris_by_id(bid.debris_id)
            satellite.transfer_plan = plan_transfer(satellite, debris, self.time_s)
            satellite.assigned_debris_id = debris.debris_id
            satellite.status = "intercepting"
            satellite.fuel_kg = max(0.0, satellite.fuel_kg - satellite.transfer_plan.fuel_cost_kg)
            satellite.comms_log.append(
                {
                    "type": "assignment",
                    "target": debris.debris_id,
                    "score": round(bid.score, 3),
                    "eta_s": round(bid.eta_s, 1),
                    "return_station_id": bid.station_id,
                }
            )
            self.add_event(
                "assignment",
                f"{satellite.sat_id} won auction for {debris.debris_id}",
                {
                    "round": self.assignment_round,
                    "score": round(bid.score, 3),
                    "fuel_cost_kg": round(bid.fuel_cost_kg, 3),
                    "eta_s": round(bid.eta_s, 1),
                    "return_station_id": bid.station_id,
                    "return_fuel_cost_kg": round(bid.return_fuel_cost_kg, 3),
                },
            )

    def complete_due_transfers(self) -> None:
        for satellite in self.satellites:
            apply_transfer_progress(satellite, self.time_s)
            plan = satellite.transfer_plan
            if plan is None or self.time_s < plan.end_time_s:
                continue

            debris = self.debris_by_id(plan.target_debris_id)
            satellite.orbit = plan.target_orbit.copy()
            if not debris.captured:
                debris.captured = True
                debris.captured_by = satellite.sat_id
                debris.captured_at_s = self.time_s
                satellite.collected_debris.append(debris.debris_id)
                self.add_event(
                    "capture",
                    f"{satellite.sat_id} captured {debris.debris_id}",
                    {"captured_total": self.captured_count()},
                )

            satellite.transfer_plan = None
            satellite.assigned_debris_id = None
            satellite.status = "idle"

    def handle_collision_risk(self, dt_s: float) -> None:
        approaches = predict_close_approaches(
            self.satellites,
            time_s=self.time_s,
            horizon_s=self.mission_config.get("collision_lookahead_s", 1800.0),
            step_s=max(60.0, dt_s / 2.0),
            danger_radius_km=self.mission_config.get("danger_radius_km", 5.0),
        )
        seen_pairs: set[tuple[str, str]] = set()
        for approach in approaches:
            pair = tuple(sorted((approach.sat_a, approach.sat_b)))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            sat_a = self.satellite_by_id(approach.sat_a)
            sat_b = self.satellite_by_id(approach.sat_b)
            mover, keeper, fuel_cost = resolve_close_approach(sat_a, sat_b)
            self.add_event(
                "avoidance",
                f"{mover.sat_id} yielded to {keeper.sat_id} for collision avoidance",
                {
                    "miss_distance_km": round(approach.miss_distance_km, 3),
                    "time_to_ca_s": round(approach.time_to_ca_s, 1),
                    "fuel_cost_kg": fuel_cost,
                },
            )

    def step(self, dt_s: float) -> None:
        self.time_s += dt_s
        self.step_count += 1
        for satellite in self.satellites:
            if satellite.avoidance_cooldown_steps > 0:
                satellite.avoidance_cooldown_steps -= 1

        self.complete_due_transfers()
        self.assign_tasks()
        self.handle_collision_risk(dt_s=dt_s)
        self.complete_due_transfers()

    def record_frame(self) -> None:
        orbit_signatures: list[dict] = []
        for orbit in [sat.orbit for sat in self.satellites] + [debris.orbit for debris in self.debris_objects if not debris.captured]:
            signature = {
                "semi_major_axis_km": round(orbit.semi_major_axis_km, 3),
                "inclination_deg": round(orbit.inclination_deg, 3),
                "raan_deg": round(orbit.raan_deg, 3),
                "phase_deg": round(orbit.phase_deg, 3),
            }
            if signature not in orbit_signatures:
                orbit_signatures.append(signature)

        for station in self.stations():
            signature = station["orbit"]
            if signature not in orbit_signatures:
                orbit_signatures.append(signature)

        self.history.append(
            {
                "time_s": round(self.time_s, 2),
                "graph": self.mission_graph(),
                "summary": self.summary(),
                "orbits": orbit_signatures,
            }
        )

    def run(self, steps: int, dt_s: float) -> None:
        self.add_event("start", "Mission initialized", {"capture_goal": self.target_capture_count()})
        self.handle_collision_risk(dt_s=dt_s)
        self.assign_tasks()
        self.record_frame()
        for _ in range(steps):
            if self.captured_count() >= self.target_capture_count():
                break
            self.step(dt_s)
            self.record_frame()
        self.add_event("summary", "Mission loop ended", self.summary())

    def current_positions(self) -> dict[str, tuple[float, float, float]]:
        positions: dict[str, tuple[float, float, float]] = {}
        for satellite in self.satellites:
            positions[satellite.sat_id] = predicted_position_for_satellite(satellite, self.time_s)
        for debris in self.debris_objects:
            positions[debris.debris_id] = position_km(debris.orbit, self.time_s)
        for station in self.stations():
            positions[station["station_id"]] = position_km(OrbitalElements(**station["orbit"]), self.time_s)
        return positions

    def stations(self) -> list[dict]:
        stations = self.mission_config.get("stations")
        if stations:
            return [station for station in stations if station.get("enabled", True)]

        legacy_station = self.mission_config.get("service_station")
        if legacy_station and legacy_station.get("enabled", False):
            return [legacy_station]
        return []

    def service_station(self) -> dict | None:
        stations = self.stations()
        return stations[0] if stations else None

    def station_return_enforced(self) -> bool:
        policy = self.mission_config.get("fuel_policy", {})
        return bool(policy.get("enforce_station_return", False) and self.stations())

    def minimum_return_reserve_kg(self) -> float:
        policy = self.mission_config.get("fuel_policy", {})
        return float(policy.get("minimum_reserve_kg", 0.0))

    def mission_graph(self) -> dict:
        positions = self.current_positions()
        nodes: list[dict] = []
        edges: list[dict] = []

        for satellite in self.satellites:
            nodes.append(
                {
                    "id": satellite.sat_id,
                    "kind": "satellite",
                    "position": positions[satellite.sat_id],
                    "status": satellite.status,
                    "fuel_kg": round(satellite.fuel_kg, 3),
                    "assigned_debris_id": satellite.assigned_debris_id,
                }
            )

        uncaptured_debris = [debris for debris in self.debris_objects if not debris.captured]
        for debris in uncaptured_debris:
            nodes.append(
                {
                    "id": debris.debris_id,
                    "kind": "debris",
                    "position": positions[debris.debris_id],
                    "priority": debris.priority,
                    "size_class": debris.size_class,
                }
            )

        stations = self.stations()
        for station in stations:
            nodes.append(
                {
                    "id": station["station_id"],
                    "kind": "station",
                    "position": positions[station["station_id"]],
                    "status": "standby",
                }
            )

        edge_ids: set[tuple[str, str, str]] = set()
        for satellite in self.satellites:
            for debris in uncaptured_debris:
                key = tuple(sorted((satellite.sat_id, debris.debris_id)) + ["opportunity"])
                if key in edge_ids:
                    continue
                edge_ids.add(key)
                delta_v, fuel_cost, eta_s = estimate_transfer(satellite, debris, self.time_s)
                edge = {
                    "source": satellite.sat_id,
                    "target": debris.debris_id,
                    "kind": "opportunity",
                    "delta_v_m_s": round(delta_v, 3),
                    "fuel_cost_kg": round(fuel_cost, 3),
                    "eta_s": round(eta_s, 1),
                }
                if stations:
                    best_station = cheapest_return_station(debris.orbit, stations, self.time_s + eta_s)
                    if best_station is not None:
                        station_id, return_delta_v, return_fuel_cost, return_eta_s = best_station
                        total_fuel_cost = fuel_cost + return_fuel_cost + self.minimum_return_reserve_kg()
                        total_delta_v = delta_v + return_delta_v
                        edge.update(
                            {
                                "return_station_id": station_id,
                                "return_delta_v_m_s": round(return_delta_v, 3),
                                "return_fuel_cost_kg": round(return_fuel_cost, 3),
                                "return_eta_s": round(return_eta_s, 1),
                                "total_fuel_cost_kg": round(total_fuel_cost, 3),
                                "return_feasible": (
                                    total_fuel_cost <= satellite.fuel_kg
                                    and total_delta_v <= satellite.max_delta_v_m_s
                                ),
                            }
                        )
                edges.append(
                    edge
                )

            if satellite.assigned_debris_id is not None:
                key = tuple(sorted((satellite.sat_id, satellite.assigned_debris_id)) + ["assignment"])
                if key not in edge_ids:
                    edge_ids.add(key)
                    edges.append(
                        {
                            "source": satellite.sat_id,
                            "target": satellite.assigned_debris_id,
                            "kind": "assignment",
                        }
                    )

            if stations:
                best_station = cheapest_return_station(satellite.orbit, stations, self.time_s)
                if best_station is not None:
                    station_id, return_delta_v, return_fuel_cost, return_eta_s = best_station
                    key = tuple(sorted((satellite.sat_id, station_id)) + ["return_path"])
                    if key not in edge_ids:
                        edge_ids.add(key)
                        feasible = return_fuel_cost + self.minimum_return_reserve_kg() <= satellite.fuel_kg
                        edges.append(
                            {
                                "source": satellite.sat_id,
                                "target": station_id,
                                "kind": "return_path",
                                "delta_v_m_s": round(return_delta_v, 3),
                                "fuel_cost_kg": round(return_fuel_cost, 3),
                                "eta_s": round(return_eta_s, 1),
                                "feasible": feasible,
                            }
                        )

        for debris in uncaptured_debris:
            if stations:
                best_station = cheapest_return_station(debris.orbit, stations, self.time_s)
                if best_station is not None:
                    station_id, return_delta_v, return_fuel_cost, return_eta_s = best_station
                    key = tuple(sorted((debris.debris_id, station_id)) + ["station_link"])
                    if key not in edge_ids:
                        edge_ids.add(key)
                        edges.append(
                            {
                                "source": debris.debris_id,
                                "target": station_id,
                                "kind": "station_link",
                                "delta_v_m_s": round(return_delta_v, 3),
                                "fuel_cost_kg": round(return_fuel_cost, 3),
                                "eta_s": round(return_eta_s, 1),
                            }
                        )

            neighbors = sorted(
                [other for other in uncaptured_debris if other.debris_id != debris.debris_id],
                key=lambda other: distance_km(positions[debris.debris_id], positions[other.debris_id]),
            )[:2]
            for other in neighbors:
                key = tuple(sorted((debris.debris_id, other.debris_id)) + ["debris_mesh"])
                if key in edge_ids:
                    continue
                edge_ids.add(key)
                edges.append(
                    {
                        "source": debris.debris_id,
                        "target": other.debris_id,
                        "kind": "debris_mesh",
                    }
                )

        return {"nodes": nodes, "edges": edges}

    def summary(self) -> dict:
        return {
            "time_s": round(self.time_s, 1),
            "steps": self.step_count,
            "capture_goal": self.target_capture_count(),
            "captured": self.captured_count(),
            "remaining_fuel_kg": self.remaining_fuel_kg(),
            "maneuvers": sum(sat.maneuvers for sat in self.satellites),
            "station_return_enforced": self.station_return_enforced(),
            "stations": [station["station_id"] for station in self.stations()],
            "satellites": [
                {
                    "sat_id": sat.sat_id,
                    "fuel_kg": round(sat.fuel_kg, 3),
                    "status": sat.status,
                    "assigned_debris_id": sat.assigned_debris_id,
                    "collected_debris": list(sat.collected_debris),
                    "maneuvers": sat.maneuvers,
                }
                for sat in self.satellites
            ],
        }

    def write_outputs(self, output_dir: Path) -> None:
        summary_path = output_dir / "mission_summary.json"
        events_path = output_dir / "mission_events.json"
        snapshot_path = output_dir / "mission_snapshot.json"
        report_path = output_dir / "mission_report.md"
        with open(summary_path, "w", encoding="utf-8") as handle:
            json.dump(self.summary(), handle, indent=2)
        with open(events_path, "w", encoding="utf-8") as handle:
            json.dump([event.as_dict() for event in self.events], handle, indent=2)
        snapshot = {
            "time_s": self.time_s,
            "positions": self.current_positions(),
            "graph": self.mission_graph(),
            "timeline_frames": len(self.history),
            "satellites": [asdict(sat) for sat in self.satellites],
            "debris": [asdict(debris) for debris in self.debris_objects],
        }
        timeline = {
            "frames": self.history,
            "events": [event.as_dict() for event in self.events],
            "max_radius_km": max(
                [sat.orbit.semi_major_axis_km for sat in self.satellites]
                + [debris.orbit.semi_major_axis_km for debris in self.debris_objects]
                + [station["orbit"]["semi_major_axis_km"] for station in self.stations()]
            ),
            "rotation_deg_per_frame": float(self.mission_config.get("visualization", {}).get("globe_rotation_deg_per_step", 1.2)),
            "pitch_deg": float(self.mission_config.get("visualization", {}).get("pitch_deg", 24.0)),
        }
        with open(snapshot_path, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, indent=2)
        with open(output_dir / "mission_timeline.json", "w", encoding="utf-8") as handle:
            json.dump(timeline, handle, indent=2)
        with open(report_path, "w", encoding="utf-8") as handle:
            handle.write(self._build_markdown_report())

    def _build_markdown_report(self) -> str:
        lines = [
            "# Mission Report",
            "",
            f"- Mission time: `{int(self.time_s)} s`",
            f"- Capture goal: `{self.target_capture_count()}`",
            f"- Debris captured: `{self.captured_count()}`",
            f"- Remaining fleet fuel: `{self.remaining_fuel_kg():.2f} kg`",
            f"- Collision-avoidance maneuvers: `{sum(sat.maneuvers for sat in self.satellites)}`",
            f"- Fuel return-to-station constraint: `{'enabled' if self.station_return_enforced() else 'disabled'}`",
            f"- Stations: `{', '.join(station['station_id'] for station in self.stations()) or '-'}`",
            "",
            "## Fleet",
            "",
        ]
        for satellite in self.satellites:
            lines.append(
                f"- `{satellite.sat_id}` fuel=`{satellite.fuel_kg:.2f}` status=`{satellite.status}` collected=`{', '.join(satellite.collected_debris) or '-'}`"
            )

        lines.extend(["", "## Event Feed", ""])
        for event in self.events:
            lines.append(f"- `T+{int(event.time_s):>4}s` {event.message}")

        lines.append("")
        return "\n".join(lines)
