# Orbital Swarm -- Low-Level Architecture

## 1. Simulation Pipeline

```
┌──────────────────────────────────────────────────────────────────────┐
│                         run(steps=300, dt=25)                        │
│                                                                      │
│  for each step:                                                      │
│                                                                      │
│  1.  time_s += dt                                                    │
│  2.  complete_due_transfers()     ← check if any satellite arrived   │
│  3.  assign_tasks()               ← distributed auction              │
│  4.  handle_collision_risk(dt)    ← close-approach checks            │
│  5.  complete_due_transfers()     ← re-check after new assignments   │
│  6.  record_frame()               ← snapshot graph + positions       │
│                                                                      │
│  break if captured_count >= capture_goal                             │
└──────────────────────────────────────────────────────────────────────┘
```

Each step advances simulation time by `dt` (25 s). At 300 steps this covers 7,500 seconds of mission time.

### 1.1 `complete_due_transfers()`

```
for each satellite:
    apply_transfer_progress(sat, time_s)    ← interpolate orbit position
    if sat.transfer_plan exists AND time_s >= plan.end_time_s:
        snap satellite orbit to debris orbit  ← rendezvous complete
        mark debris as captured
        clear transfer plan, set status "idle"
```

`apply_transfer_progress` interpolates the satellite's orbit between its start orbit and the debris orbit, using:

```
progress = (time_s - plan.start_time_s) / plan.eta_s
current_orbit = lerp(start_orbit, target_orbit, progress)
position = position_km(current_orbit, time_s)
```

The lerp blends each orbital element independently (semi-major-axis, inclination, RAAN, phase).

### 1.2 `assign_tasks()`

Calls `distributed_auction()` from `planning.py`. See §2 below.

### 1.3 `handle_collision_risk(dt)`

Calls `predict_close_approaches()` then `resolve_close_approach()` from `risk.py`. See §3 below.

### 1.4 `record_frame()`

Calls `mission_graph()` to build the full graph state, then appends `{time_s, graph, summary, orbits}` to the history list.

---

## 2. Auction Algorithm

### 2.1 Entry Point

```python
def distributed_auction(satellites, debris_objects, time_s,
                        stations, enforce_station_return, minimum_reserve_kg):
    # Multiple bidding rounds until no more valid assignments exist
```

### 2.2 Bid Scoring

```python
def score_bid(satellite, debris, time_s, stations, enforce_station_return, minimum_reserve_kg):
    # 1. Estimate intercept cost
    delta_v, fuel_cost, eta_s = estimate_transfer(satellite, debris, time_s)
    
    # 2. Gate: can the satellite physically reach it?
    if fuel_cost >= satellite.fuel_kg or delta_v >= satellite.max_delta_v_m_s:
        return None
    
    # 3. Return-to-station feasibility check
    if enforce_station_return and stations:
        return_plan = cheapest_return_station(debris.orbit, stations, time_s + eta_s)
        if return_plan is None:
            return None  # no station reachable from debris orbit
        station_id, return_delta_v, return_fuel, return_eta = return_plan
        total_fuel = fuel_cost + return_fuel + minimum_reserve_kg
        total_dv   = delta_v + return_delta_v
        if total_fuel > satellite.fuel_kg or total_dv > satellite.max_delta_v_m_s:
            return None  # not enough fuel for round-trip
    
    # 4. Composite score (lower = better)
    workload_penalty = len(satellite.collected_debris) * 8.0
    confidence_bonus = (1.0 - satellite.confidence) * 10.0
    priority_bonus   = debris.priority * 6.0
    
    score = (delta_v + 0.0025 * eta_s + return_delta_v * 0.35 +
             0.001 * return_eta_s + workload_penalty +
             confidence_bonus - priority_bonus)
    
    return Bid(sat_id, debris_id, score, delta_v, fuel_cost, eta_s,
               station_id, return_delta_v, return_fuel)
```

### 2.3 Round Logic (Pseudocode)

```
remaining_sats   = {available satellites}
remaining_debris = {uncaptured debris}
assignments = {}
winning_bids = []

while remaining_sats and remaining_debris:
    round_bids = []
    
    for each satellite in remaining_sats:
        sat_bids = [score_bid(sat, d) for d in remaining_debris]
        valid_bids = [b for b in sat_bids if b is not None]
        if valid_bids:
            round_bids.append(min(valid_bids))  # lowest score wins per satellite
    
    if not round_bids:
        break
    
    winner = min(round_bids)  # lowest score globally
    assignments[winner.sat_id] = winner.debris_id
    winning_bids.append(winner)
    remaining_sats.remove(winner.sat_id)
    remaining_debris.remove(winner.debris_id)
```

Tie-breaking order: score → eta_s → sat_id → debris_id.

---

## 3. Collision Avoidance

### 3.1 Prediction

```python
def predict_close_approaches(satellites, time_s, horizon_s, step_s, danger_radius_km):
    # Sample future positions at intervals of step_s within horizon_s
    # For each pair of satellites, compute distance at each sample point
    # Flag if any distance < danger_radius_km
```

For each satellite pair, the function projects both orbits forward using `position_km(orbit, future_time)` and checks pairwise separation.

### 3.2 Resolution

```python
def resolve_close_approach(sat_a, sat_b):
    # Compute maneuver score for each satellite
    score = (fuel_kg / max_fuel * 500) + (priority * 60) + (workload * 20)
    
    # Higher score = cheaper to move → that satellite maneuvers
    # The lower-scored satellite stays on mission
    
    fuel_cost = random(0.04, 0.12)  # kg
    phase_shift = random(0.5, 1.5)  # degrees
    altitude_shift = random(-0.3, 0.3)  # km
    
    apply_avoidance_burn(mover, phase_shift, altitude_shift, fuel_cost)
```

The maneuvering satellite shifts its orbit phase and optionally its altitude. It enters a 3-step cooldown to prevent cascading maneuvers.

---

## 4. Orbital Mechanics

### 4.1 How Satellites Stay In Orbit

All objects are modeled on **circular Keplerian orbits**. The simulator does not use force integration -- instead, orbital elements are analytically propagated:

```
mean_motion = sqrt(mu / a^3)          # rad/s
phase(t)    = phase_0 + mean_motion * t
position(t) = orbit_to_eci(a, i, raan, phase(t))
```

Where `mu = 398600.4418 km^3/s^2` (Earth's gravitational parameter).

- The satellite's orbit is defined by its `OrbitalElements` dataclass: `(a, i, raan, phase)`.
- At each timestep, `propagated_orbit(orbit, time_s)` computes the new phase.
- `position_km(orbit, time_s)` converts to ECI cartesian `(x, y, z)` in km.
- These positions are purely kinematic -- no forces, no perturbations, no drag.

**Key insight**: the satellite does not need to "stay in orbit" because it's not physically simulated. Its orbital state is the authoritative representation. When a transfer is planned, the satellite's orbit is mathematically blended from its current orbit to the debris orbit over the transfer duration.

### 4.2 How Transfers Work

When a satellite wins an auction for a debris object:

1. A `TransferPlan` is created, recording `start_orbit`, `target_orbit`, `start_time_s`, `eta_s`, `delta_v_m_s`, and `fuel_cost_kg`.
2. The fuel cost is immediately deducted: `satellite.fuel_kg -= plan.fuel_cost_kg`.
3. During each subsequent `complete_due_transfers()` call, the satellite's position is computed by interpolating between `start_orbit` and `target_orbit`:
   ```
   progress = (current_time - start_time) / eta_s
   interpolated_orbit = lerp(start_orbit, target_orbit, progress)
   ```
4. When `current_time >= end_time_s`, the satellite snaps to the debris orbit, the debris is marked captured, and the transfer plan is cleared.

### 4.3 Transfer Cost Estimation

The heuristic function `estimate_transfer_between_orbits()` computes delta-v, fuel, and ETA from orbital element differences:

```
delta_a    = |source.a - target.a|
delta_i    = |source.i - target.i|
delta_raan = shortest_angular_delta(source.raan, target.raan)
delta_phase = shortest_angular_delta(source.phase, target.phase)

delta_v = 0.045 * delta_a + 0.9 * delta_i + 0.4 * delta_raan + 0.25 * delta_phase + 8.0
eta_s   = 900 + 18 * delta_a + 35 * delta_phase + 55 * delta_i + 20 * delta_raan
fuel_kg = 0.018 * delta_v + 0.04
```

Coefficients are tuned to produce realistic-feeling LEO transfers (a few m/s of delta-v, thousands of seconds of ETA).

### 4.4 Earth-Centered Inertial (ECI) Frame

All positions are expressed in a quasi-ECI frame where:

```
x_orbit = a * cos(phase)          # in orbital plane
y_orbit = a * sin(phase)

x = x_orbit * cos(raan) - y_orbit * cos(inclination) * sin(raan)
y = x_orbit * sin(raan) + y_orbit * cos(inclination) * cos(raan)
z = y_orbit * sin(inclination)
```

The viewer maps these ECI positions through a yaw-pitch rotation into screen coordinates for the 2D globe projection.

---

## 5. Mission Graph Construction

The `mission_graph()` method in `sim.py` builds a graph for every frame. It is separate from the auction -- the graph is for visualization and introspection.

### 5.1 Nodes

- **Satellites**: `{sat_id, kind, position, status, fuel_kg, assigned_debris_id}`
- **Uncaptured Debris**: `{debris_id, kind, position, priority, size_class}`
- **Stations**: `{station_id, kind, position, status: "standby"}`

Captured debris is excluded from the graph entirely (it's gone).

### 5.2 Edges

| Edge Kind | Source → Target | Visual Color | Contains |
|-----------|-----------------|--------------|----------|
| `opportunity` | satellite → debris | green/red/gray | delta-v, fuel, ETA, `return_station_id`, `return_feasible`, `total_fuel_cost_kg` |
| `assignment` | satellite → assigned debris | blue | (active task) |
| `return_path` | satellite → nearest station | green/red | delta-v, fuel, `feasible` |
| `station_link` | debris → nearest station | gold | delta-v, fuel |
| `debris_mesh` | debris → debris | dark | (spatial proximity, top 2 nearest) |

**Every satellite-debris pair** gets an `opportunity` edge. The `return_feasible` field carries the same decision the auction planner enforces. If `enforce_station_return` is off or no stations exist, `return_feasible` is absent.

---

## 6. Viewer Rendering Pipeline

```
Frame data:
  nodes[]   → convert ECI → rotate(yaw, pitch) → perspective project → (sx, sy)
  edges[]   → get source/target screen positions → draw line
  orbits[]  → sample 80 points → project → draw polyline

Render order (back to front):
  1. Earth sphere + lat/lon graticule
  2. Orbit paths (dim, thin)
  3. Edges (sorted by depth, semi-transparent via globalAlpha)
  4. Nodes (sorted by depth)
  5. Capture glow effects (expanding pulse rings, above everything)
```

### 6.1 Capture Detection

Between frames, the viewer tracks which debris nodes disappear from the graph:

```javascript
// Before rendering current frame:
currentDebrisIds = {debris_id: position, ...}
for each [id, pos] in lastDebrisIds:
    if id not in currentDebrisIds:
        captureEffects.push({id, position: pos, time_s: frame.time_s})
lastDebrisIds = currentDebrisIds
```

### 6.2 Capture Glow Effect

Each active effect lasts 2.5 seconds:

```
age      = current_time - capture_time
progress = age / 2.5
radius   = 5 + progress * 16           // expands outward
alpha    = (1 - progress) * 0.7        // fades out
pulse    = 0.5 + 0.5 * sin(progress * PI * 3)  // flickers
```

An outer stroked arc and an inner filled circle are drawn at the debris's last known ECI position, with the flickering alpha applied.

---

## 7. Technical Q&A

### Q: How does a satellite consider its trajectory while staying in orbit?

Satellites are modeled as points on circular Keplerian orbits defined by four parameters: semi-major axis, inclination, RAAN, and phase angle. There is no force integration -- the orbital elements are analytically propagated forward in time. A satellite is always "in orbit" because its position is computed directly from its orbital elements at any query time. The simulator never computes forces, velocities, or perturbations.

When a transfer is assigned, the satellite's orbit is mathematically blended from its current orbit to the target debris orbit over the transfer duration. The fuel cost is deducted upfront. This is a simplified model that captures the key tradeoffs (delta-v, time, fuel) without requiring full astrodynamics.

### Q: How are transfer costs estimated without Lambert solvers?

The `estimate_transfer_between_orbits()` function uses a heuristic that maps differences in orbital elements (semi-major axis delta, inclination delta, RAAN delta, phase delta) to approximate delta-v, ETA, and fuel burn. The coefficients were tuned to produce reasonable LEO numbers: a typical intercept costs 15-100 m/s and takes 2,000-10,000 seconds.

This is sufficient for the hackathon's goal of demonstrating decentralized task allocation. A production system would use Lambert targeting or Hohmann transfer calculations.

### Q: What happens when a satellite runs out of fuel?

The `available()` method returns `False` when `fuel_kg <= 0` or a transfer plan is already active. A fuel-exhausted satellite is excluded from all future auction rounds. It remains in orbit at its last known elements and continues to appear in the viewer.

The `enforce_station_return` policy prevents assignments that would exhaust a satellite's fuel before it could return to a station.

### Q: How are collisions resolved without a central authority?

Each collision pair is evaluated independently. Both satellites receive a maneuver score based on their fuel margin, mission priority, and current workload. The satellite with the higher score (more expendable) performs an avoidance burn -- a small phase and optional altitude shift. The other satellite continues unaffected.

### Q: What determines if debris is reachable?

Debris is reachable if:
1. The satellite has enough fuel for the intercept (`fuel_cost < satellite.fuel_kg`)
2. The delta-v is within the satellite's capability (`delta_v < satellite.max_delta_v_m_s`)
3. (If return enforcement is on) The satellite can reach a station from the debris orbit after the intercept, accounting for both intercept cost, return cost, and a minimum fuel reserve

### Q: Why does the viewer use a 2D canvas instead of WebGL?

Pure 2D canvas keeps the viewer self-contained in a single HTML file with zero dependencies. It renders 300+ frames of orbital data with 50+ nodes and 250+ edges per frame efficiently. The projection (yaw + pitch rotation → perspective divide) gives a convincing 3D globe feel without WebGL complexity.

### Q: How does return-to-station feasibility work?

For each satellite→debris pair, the planner:
1. Computes the intercept cost from the satellite's current orbit to the debris orbit
2. Projects the satellite's position to the intercept end time
3. Finds the cheapest station reachable from the debris orbit at that future time
4. Sums: intercept_fuel + return_fuel + minimum_reserve
5. If the sum exceeds the satellite's remaining fuel, the bid is rejected

The same check is mirrored in `mission_graph()`, which computes `return_feasible` for every opportunity edge so the viewer can visualize the planner's decision.

---

## 8. Configuration Reference

### `mission.json`

| Key | Type | Description |
|-----|------|-------------|
| `mission_name` | string | Display name |
| `capture_goal` | int | Number of captures to end the mission |
| `danger_radius_km` | float | Collision detection threshold (km) |
| `collision_lookahead_s` | float | Forward prediction horizon for collisions |
| `fuel_policy.enforce_station_return` | bool | Require return feasibility on every assignment |
| `fuel_policy.minimum_reserve_kg` | float | Safety margin on top of return cost |
| `stations[]` | array | List of `{enabled, station_id, orbit}` objects |
| `visualization.globe_rotation_deg_per_step` | float | Auto-rotation speed in the viewer |
| `visualization.pitch_deg` | float | Initial pitch angle |

### `satellites.json`

| Key | Type | Description |
|-----|------|-------------|
| `sat_id` | string | Unique identifier (e.g. `SAT-1`) |
| `orbit` | object | `{semi_major_axis_km, inclination_deg, raan_deg, phase_deg}` |
| `fuel_kg` | float | Initial fuel mass |
| `dry_mass_kg` | float | Dry mass (not currently used in dynamics) |
| `max_delta_v_m_s` | float | Maximum delta-v capability |
| `priority` | int | Mission priority (1=highest, 5=lowest) |
| `confidence` | float | Bidding confidence factor (0-1) |

### `debris.json`

| Key | Type | Description |
|-----|------|-------------|
| `debris_id` | string | Unique identifier (e.g. `DEB-1`) |
| `orbit` | object | `{semi_major_axis_km, inclination_deg, raan_deg, phase_deg}` |
| `size_class` | string | `"small"`, `"medium"`, or `"large"` |
| `priority` | int | Collection priority (1=lowest, 5=highest) |

---

## 9. Output Files

| File | Description |
|------|-------------|
| `mission_globe_viewer.html` | Self-contained replay (open in browser) |
| `mission_timeline.json` | Per-frame graph state, full edge metadata, orbit signatures |
| `mission_events.json` | Timestamped event log (auctions, captures, collisions, avoidance) |
| `mission_summary.json` | Final stats (captures, fuel, maneuvers) |
| `mission_snapshot.json` | End-of-mission full state dump |
| `mission_report.md` | Human-readable report |
| `orbital_swarm_demo.wbt` | Webots world file |
