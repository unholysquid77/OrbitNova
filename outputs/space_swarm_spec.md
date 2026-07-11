# Orbital Swarm Debris Collector -- Spec & Architecture

## 1. Problem Framing

We combine two prompts into one system:

1. A fuel-aware debris collection mission.
2. A peer-to-peer autonomous collision-avoidance swarm.

A swarm of debris-collector satellites, each an autonomous agent that:

- propagates its own orbit and estimates nearby objects,
- bids for debris pickup opportunities,
- negotiates task ownership with peers,
- predicts close approaches,
- decides locally which satellite should maneuver,
- replans after collection or conflict resolution.

## 2. Thesis

> "We built a decentralized orbital debris-collection fleet where satellites negotiate both task ownership and collision avoidance in real time."

This is strong because it is:

- technically believable,
- visually demo-friendly,
- architecture-heavy in a good way.

## 3. Scope

- **4** garbage satellites, **8** debris objects, **2** stations
- **3** target debris captures as the scored objective
- Collision avoidance with a **5 km** danger radius
- Distributed bidding and reassignment
- Return-to-station fuel feasibility enforced per assignment
- In-browser 2D globe replay viewer with scrubber

## 4. Simplifying Assumptions

1. Simplified two-body propagation (circular LEO).
2. Approximate delta-v costs instead of full Lambert targeting.
3. Capture = rendezvous within a configurable threshold.
4. Discrete timesteps for planning and collision checks.
5. Broadcast-style peer messaging inside the simulator, modeled as decentralized communication.
6. Simulated orbital data; no live TLE ingestion.

## 5. Architecture

### Package Layout

```text
orbital_swarm/
  models.py      -- dataclasses: SatelliteState, DebrisState, Bid, CloseApproach, MissionEvent
  orbital.py     -- circular orbit propagation, transfer-cost estimation
  planning.py    -- distributed auction with return-to-station enforcement
  risk.py        -- collision prediction and avoidance negotiation
  sim.py         -- main simulation loop, mission graph builder, output writer
  html_viz.py    -- in-browser globe replay viewer generator
  viz.py         -- legacy Tk-based mission-control UI
  config/        -- mission.json, satellites.json, debris.json
  webots/        -- Webots world builder bridge (partial)
```

### Data Flow

```mermaid
flowchart TD
    ORCH["Simulation Orchestrator"] --> ORBIT["Orbital Engine"]
    ORCH --> SWARM["Swarm Engine (Auction)"]
    ORCH --> RISK["Risk Engine (Collisions)"]
    ORCH --> GRAPH["Mission Graph"]
    ORBIT --> STATE["Satellite / Debris State"]
    SWARM --> STATE
    RISK --> STATE
    GRAPH --> PLAN["Planner (distributed_auction)"]
    PLAN --> SWARM
    GRAPH --> HTML["HTML Globe Replay"]
```

### Core Modules

#### Orbital Engine (`orbital.py`)

- Propagate satellite and debris positions via simplified Keplerian propagation.
- Estimate transfer delta-v, fuel cost, and ETA between any two orbits.
- Compute ECI-like positions at arbitrary time queries.

#### Planner (`planning.py`)

- `score_bid()` -- assign a scalar bid to a satellite→debris pair, factoring in delta-v, ETA, workload, priority, and **return-to-station cost**.
- `cheapest_return_station()` -- find the minimum-fuel station reachable from a given orbit.
- `distributed_auction()` -- multi-round broadcast auction with return-feasibility gating.

#### Mission Graph (`sim.py` — `mission_graph()`)

Dynamic graph rebuilt per frame. Nodes: satellites, uncaptured debris, stations. Edges:

| Edge kind | Connects | Contains |
|-----------|----------|----------|
| `opportunity` | satellite → debris | delta-v, fuel, ETA, `return_station_id`, `return_feasible` |
| `assignment` | satellite → assigned debris | (active task) |
| `return_path` | satellite → nearest station | cost, `feasible` flag |
| `station_link` | debris → nearest station | cost |
| `debris_mesh` | debris → debris | (spatial proximity) |

Every `opportunity` edge is **station-aware** -- the graph exposes the same return-feasibility decision the planner enforces.

#### Risk Engine (`risk.py`)

- Short-horizon closest-approach prediction.
- Maneuver scoring: better-fueled, lower-priority satellite yields.
- Avoidance burns shift phase and altitude, deduct fuel.

## 6. Data Model

### `SatelliteState`

```python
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
    collected_debris: list[str] = []
    comms_log: list[dict] = []
    maneuvers: int = 0
    avoidance_cooldown_steps: int = 0
```

### `DebrisState`

```python
@dataclass
class DebrisState:
    debris_id: str
    orbit: OrbitalElements
    size_class: str
    priority: int
    captured: bool = False
    captured_by: str | None = None
    captured_at_s: float | None = None
```

### `Bid`

```python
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
```

## 7. Core Algorithms

### 7.1 Orbit Propagation

Simplified Keplerian: advance phase angle by mean motion each timestep. All orbits are near-circular LEO (`7070`—`7100 km` semi-major axis).

### 7.2 Transfer-Cost Estimation

Heuristic blending orbital element deltas:

```text
delta_v = 0.045*delta_a + 0.9*delta_i + 0.4*delta_raan + 0.25*delta_phase + 8.0
eta_s   = 900 + 18*delta_a + 35*delta_phase + 55*delta_i + 20*delta_raan
fuel_kg = 0.018*delta_v + 0.04
```

### 7.3 Return-to-Station Feasibility

For each satellite→debris pair, the planner:

1. Computes the intercept cost (`fuel_cost_kg`, `delta_v_m_s`).
2. Finds the cheapest station reachable from the **debris orbit** at the intercept time.
3. Sums intercept + return + reserve. If total exceeds satellite's remaining fuel or max delta-v, the bid is rejected.

The mission graph exposes the same decision per edge via `return_feasible`.

### 7.4 Distributed Auction

Multi-round sealed-bid:

1. Each unassigned satellite computes cost to each uncaptured debris.
2. Broadcasts its best (lowest-score) bids.
3. Lowest bid wins; winner and debris removed from the round.
4. Repeat until no valid bids remain.

Tie-breaking: lower ETA, then lower satellite ID.

### 7.5 Collision Avoidance

- Lookahead horizon of `collision_lookahead_s` seconds.
- Pairwise separation checked at sub-step intervals.
- Danger threshold: `danger_radius_km` (5 km).
- Maneuver score considers fuel margin, mission priority, task load.
- Maneuvering satellite shifts phase and altitude, then enters a cooldown.

## 8. Viewer

The `mission_globe_viewer.html` is a self-contained replay:

- **2D canvas globe** with Equirectangular-projection drag-to-rotate.
- **Orbit paths** rendered as subtle rings (lineWidth 0.7).
- **All edges color-coded**: green (return-feasible opportunity), red (infeasible), blue (active assignment), gold (station link).
- **Capture glow effect**: expanding green pulse ring at the debris last-known position on capture.
- **Sidebar**: metrics (captures, fuel, maneuvers), fleet status, event feed.
- **Scrubber and speed control** for timeline navigation.
- **Legend and hover cards** showing edge metadata including return costs.

## 9. Configuration

`mission.json` controls the mission parameters:

```json
{
  "capture_goal": 3,
  "danger_radius_km": 5.0,
  "collision_lookahead_s": 2400.0,
  "fuel_policy": {
    "enforce_station_return": true,
    "minimum_reserve_kg": 0.25
  },
  "stations": [
    {
      "enabled": true,
      "station_id": "STATION-1",
      "orbit": { "semi_major_axis_km": 7098.0, "inclination_deg": 97.8, "raan_deg": 44.0, "phase_deg": 188.0 }
    },
    {
      "enabled": true,
      "station_id": "STATION-2",
      "orbit": { "semi_major_axis_km": 7086.0, "inclination_deg": 97.1, "raan_deg": 286.0, "phase_deg": 74.0 }
    }
  ]
}
```

## 10. Spec Status -- What's Built vs. What's Planned

### Already solid

- Decentralized auction-based task allocation.
- Return-to-station feasibility enforced in the planner and exposed on every mission-graph edge.
- Station-aware opportunity edges with full return-cost metadata.
- Collision prediction and peer negotiation.
- Simplified orbital propagation.
- In-browser globe replay with capture glow effects.
- Mission reporting (JSON summary, events, timeline, Markdown report).

### Future / partially built

- High-fidelity astrodynamics (SGP4, real TLE ingestion).
- Webots 3D scene (worldbuilder.py produces a `.wbt` file; not yet a full Webots sim).
- Active depot / refuel operations.
- Hard route-validity proofs for every mission branch.
- Comms latency and uncertainty modeling.

## 11. Demo Narrative

1. Initialize **4 satellites** and **8 debris** objects, **2 stations**.
2. Satellites autonomously bid for targets (lowest-cost wins).
3. One collision emerges; satellites negotiate which yields.
4. The yielding satellite performs an avoidance burn.
5. Debris gets collected -- green pulse ring marks the capture.
6. Assignments re-optimize.
7. Mission summary shows total captures, fuel remaining, maneuvers.

Run with `python run_demo.py` and open the resulting `mission_globe_viewer.html`.
