from __future__ import annotations

import math
import tkinter as tk

from orbital_swarm.orbital import position_km


class MissionControlUI:
    def __init__(self, simulator, max_steps: int, dt_s: float, delay_ms: int = 120):
        self.simulator = simulator
        self.max_steps = max_steps
        self.dt_s = dt_s
        self.delay_ms = delay_ms
        self.paused = False
        self.view_yaw_deg = 25.0
        self.view_pitch_deg = float(self.simulator.mission_config.get("visualization", {}).get("pitch_deg", 24.0))

        self.root = tk.Tk()
        self.root.title("Orbital Swarm Mission Control")

        self.canvas = tk.Canvas(self.root, width=1360, height=860, bg="#07111a", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.step_index = 0

        self.root.bind("<space>", self._toggle_pause)
        self.root.bind("<Up>", self._slow_down)
        self.root.bind("<Down>", self._speed_up)

    def run(self) -> None:
        self.simulator.add_event("start", "Mission initialized", {"capture_goal": self.simulator.target_capture_count()})
        self.simulator.handle_collision_risk(dt_s=self.dt_s)
        self.simulator.assign_tasks()
        self._tick()
        self.root.mainloop()

    def _toggle_pause(self, _event=None) -> None:
        self.paused = not self.paused

    def _slow_down(self, _event=None) -> None:
        self.delay_ms = min(1000, self.delay_ms + 60)

    def _speed_up(self, _event=None) -> None:
        self.delay_ms = max(40, self.delay_ms - 40)

    def _orbit_scale(self) -> tuple[float, float]:
        radii = [sat.orbit.semi_major_axis_km for sat in self.simulator.satellites] + [
            debris.orbit.semi_major_axis_km for debris in self.simulator.debris_objects
        ]
        station = self.simulator.service_station()
        if station is not None:
            radii.append(station["orbit"]["semi_major_axis_km"])
        max_radius = max(radii) if radii else 7400.0
        return max_radius, 290.0 / max_radius

    def _rotate(self, point: tuple[float, float, float]) -> tuple[float, float, float]:
        x, y, z = point
        yaw = math.radians(self.view_yaw_deg)
        pitch = math.radians(self.view_pitch_deg)

        x1 = x * math.cos(yaw) - y * math.sin(yaw)
        y1 = x * math.sin(yaw) + y * math.cos(yaw)
        z1 = z

        x2 = x1
        y2 = y1 * math.cos(pitch) - z1 * math.sin(pitch)
        z2 = y1 * math.sin(pitch) + z1 * math.cos(pitch)
        return x2, y2, z2

    def _project(self, point: tuple[float, float, float], scale: float) -> tuple[float, float, float]:
        cx = 420.0
        cy = 430.0
        x, y, z = self._rotate(point)
        camera_distance = 18000.0
        perspective = camera_distance / max(1000.0, camera_distance - z)
        return cx + x * scale * perspective, cy - y * scale * perspective, z

    def _draw_earth(self) -> None:
        cx = 420.0
        cy = 430.0
        earth_radius_px = 120.0
        earth_scale = earth_radius_px / 6371.0
        self.canvas.create_oval(
            cx - earth_radius_px,
            cy - earth_radius_px,
            cx + earth_radius_px,
            cy + earth_radius_px,
            fill="#123b66",
            outline="#88d7ff",
            width=2,
        )

        for lat_deg in range(-60, 61, 30):
            points: list[float] = []
            lat = math.radians(lat_deg)
            for lon_deg in range(0, 361, 10):
                lon = math.radians(lon_deg)
                x = 6371.0 * math.cos(lat) * math.cos(lon)
                y = 6371.0 * math.cos(lat) * math.sin(lon)
                z = 6371.0 * math.sin(lat)
                sx, sy, depth = self._project((x, y, z), earth_scale)
                if depth >= -2500.0:
                    points.extend([sx, sy])
            if len(points) >= 4:
                self.canvas.create_line(*points, fill="#295987", smooth=True)

        for lon_deg in range(0, 360, 30):
            points: list[float] = []
            lon = math.radians(lon_deg)
            for lat_deg in range(-90, 91, 8):
                lat = math.radians(lat_deg)
                x = 6371.0 * math.cos(lat) * math.cos(lon)
                y = 6371.0 * math.cos(lat) * math.sin(lon)
                z = 6371.0 * math.sin(lat)
                sx, sy, depth = self._project((x, y, z), earth_scale)
                if depth >= -2500.0:
                    points.extend([sx, sy])
            if len(points) >= 4:
                self.canvas.create_line(*points, fill="#214d78", smooth=True)

    def _sample_orbit(self, orbit, samples: int = 80) -> list[tuple[float, float, float]]:
        points = []
        for i in range(samples + 1):
            phased = orbit.copy()
            phased.phase_deg = (orbit.phase_deg + (360.0 * i / samples)) % 360.0
            points.append(position_km(phased, 0.0))
        return points

    def _draw_orbit_paths(self, scale: float) -> None:
        seen_signatures: set[tuple[float, float, float]] = set()
        active_orbits = [sat.orbit for sat in self.simulator.satellites]
        active_orbits.extend(debris.orbit for debris in self.simulator.debris_objects if not debris.captured)

        station = self.simulator.service_station()
        if station is not None:
            active_orbits.append(type(self.simulator.satellites[0].orbit)(**station["orbit"]))

        for orbit in active_orbits:
            signature = (round(orbit.semi_major_axis_km, 1), round(orbit.inclination_deg, 1), round(orbit.raan_deg, 1))
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            orbit_points = self._sample_orbit(orbit)
            for idx in range(len(orbit_points) - 1):
                sx1, sy1, z1 = self._project(orbit_points[idx], scale)
                sx2, sy2, z2 = self._project(orbit_points[idx + 1], scale)
                color = "#1c3d52" if (z1 + z2) / 2 < 0 else "#315f79"
                self.canvas.create_line(sx1, sy1, sx2, sy2, fill=color)

    def _draw_graph_edges(self, scale: float) -> None:
        graph = self.simulator.mission_graph()
        positions = {node["id"]: tuple(node["position"]) for node in graph["nodes"]}
        style_map = {
            "debris_mesh": ("#2f4660", 1),
            "opportunity": ("#4d6b8a", 1),
            "assignment": ("#42b3ff", 2),
        }
        segments: list[tuple[float, int, str, bool, float, float, float, float]] = []
        for edge in graph["edges"]:
            source = positions.get(edge["source"])
            target = positions.get(edge["target"])
            if source is None or target is None:
                continue
            sx1, sy1, z1 = self._project(source, scale)
            sx2, sy2, z2 = self._project(target, scale)
            color, width = style_map.get(edge["kind"], ("#4d6b8a", 1))
            avg_depth = (z1 + z2) / 2
            segments.append((avg_depth, width, color, edge["kind"] == "assignment", sx1, sy1, sx2, sy2))

        for _depth, width, color, is_assignment, sx1, sy1, sx2, sy2 in sorted(segments, key=lambda item: item[0]):
            self.canvas.create_line(sx1, sy1, sx2, sy2, fill=color, width=width)
            if is_assignment:
                mx = (sx1 + sx2) / 2
                my = (sy1 + sy2) / 2
                self.canvas.create_oval(mx - 3, my - 3, mx + 3, my + 3, fill="#8bd9ff", outline="")

    def _draw_nodes(self, scale: float) -> None:
        graph = self.simulator.mission_graph()
        drawables: list[tuple[float, dict, float, float]] = []
        for node in graph["nodes"]:
            sx, sy, depth = self._project(tuple(node["position"]), scale)
            drawables.append((depth, node, sx, sy))

        for _depth, node, sx, sy in sorted(drawables, key=lambda item: item[0]):
            if node["kind"] == "debris":
                color = "#ff6b57"
                radius = 4
                label_color = "#ffc3ba"
            elif node["kind"] == "station":
                color = "#ffd166"
                radius = 6
                label_color = "#fff0b8"
            else:
                color = "#ffd166" if node.get("status") == "avoiding" else "#4ee29a"
                radius = 6
                label_color = "#baf7d9"

            self.canvas.create_oval(sx - radius, sy - radius, sx + radius, sy + radius, fill=color, outline="")
            self.canvas.create_text(sx + 10, sy - 8, anchor="w", fill=label_color, font=("Consolas", 9), text=node["id"])

    def _draw(self) -> None:
        self.canvas.delete("all")
        max_radius, scale = self._orbit_scale()

        self.canvas.create_text(30, 20, anchor="w", fill="#d8f0ff", font=("Segoe UI", 18, "bold"), text="Mission Control")
        self.canvas.create_text(
            30,
            48,
            anchor="w",
            fill="#8bc4e6",
            font=("Consolas", 11),
            text=f"T+ {int(self.simulator.time_s)} s    Captured {self.simulator.captured_count()}/{self.simulator.target_capture_count()}    Fuel {self.simulator.remaining_fuel_kg():.2f} kg    Delay {self.delay_ms} ms",
        )
        self.canvas.create_text(
            30,
            74,
            anchor="w",
            fill="#6fa7c6",
            font=("Consolas", 10),
            text="Controls: Space pause/resume, Up slower, Down faster",
        )

        self._draw_earth()
        self._draw_orbit_paths(scale)
        self._draw_graph_edges(scale)
        self._draw_nodes(scale)

        sat_panel_y = 92
        for satellite in self.simulator.satellites:
            panel_line = f"{satellite.sat_id}  fuel={satellite.fuel_kg:5.2f}  task={satellite.assigned_debris_id or '-':>8}  status={satellite.status}"
            self.canvas.create_text(860, sat_panel_y, anchor="w", fill="#d9eef9", font=("Consolas", 10), text=panel_line)
            sat_panel_y += 22

        self.canvas.create_text(860, 250, anchor="w", fill="#d8f0ff", font=("Segoe UI", 14, "bold"), text="Live Feed")
        event_y = 278
        for event in self.simulator.events[-12:]:
            line = f"[{int(event.time_s):>5}s] {event.message}"
            self.canvas.create_text(860, event_y, anchor="w", fill="#8bc4e6", font=("Consolas", 10), text=line)
            event_y += 20

        graph = self.simulator.mission_graph()
        self.canvas.create_text(
            30,
            810,
            anchor="w",
            fill="#6fa7c6",
            font=("Consolas", 10),
            text=f"Scene radius: {int(max_radius)} km    Danger radius: {self.simulator.mission_config.get('danger_radius_km', 5.0)} km    Graph nodes: {len(graph['nodes'])}    Graph edges: {len(graph['edges'])}",
        )

    def _tick(self) -> None:
        self._draw()
        if self.step_index >= self.max_steps or self.simulator.captured_count() >= self.simulator.target_capture_count():
            self.simulator.add_event("summary", "Mission loop ended", self.simulator.summary())
            self._draw()
            return

        self.view_yaw_deg = (
            self.view_yaw_deg
            + float(self.simulator.mission_config.get("visualization", {}).get("globe_rotation_deg_per_step", 1.2))
        ) % 360.0

        if not self.paused:
            self.simulator.step(self.dt_s)
            self.step_index += 1

        self.root.after(self.delay_ms, self._tick)
