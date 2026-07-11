# Orbital Swarm Debris Collector

Decentralized orbital debris-collection simulator. Satellites autonomously bid for debris targets, enforce return-to-station fuel safety, negotiate collision avoidance peer-to-peer, and render a mission replay in-browser.

## Features

- **Distributed task allocation** -- broadcast-auction bidding across 4 satellites and 8 debris objects
- **Return-to-station feasibility** -- every satellite-to-debris edge carries a `return_feasible` flag; the planner rejects assignments that would strand a satellite. Configurable stations and reserve fuel policy.
- **Collision avoidance** -- pairwise close-approach prediction with peer negotiation; the better-fueled, lower-priority satellite yields
- **Station-aware mission graph** -- all opportunity edges carry return-cost metadata and are color-coded green/red/gray in the replay
- **Capture glow** -- expanding pulse ring at the debris location when a satellite completes a collection
- **In-browser replay viewer** -- 2D canvas globe with orbit paths, mission graph edges, drag-to-rotate, scrubber, and event feed

## Quick Start

```powershell
# Headless run (generate outputs only)
python run_demo.py --headless

# Run with browser replay (default)
python run_demo.py

# Legacy Tk viewer
python run_demo.py --viewer tk

# Run without opening browser
python run_demo.py --no-browser
```

## Configuration

Edit `orbital_swarm/config/mission.json` to control:

| Key | Description |
|-----|-------------|
| `capture_goal` | Number of debris captures to end the mission |
| `danger_radius_km` | Collision detection threshold |
| `collision_lookahead_s` | Seconds of forward prediction for collisions |
| `fuel_policy.enforce_station_return` | `true` to require post-collection return feasibility |
| `fuel_policy.minimum_reserve_kg` | Safety margin kept in addition to return cost |
| `stations[]` | Array of station objects with `station_id`, `orbit`, and `enabled` |

Satellite and debris configurations live in `orbital_swarm/config/satellites.json` and `orbital_swarm/config/debris.json`.

Placing stations programmatically:

```json
{
  "stations": [
    {
      "enabled": true,
      "station_id": "STATION-1",
      "orbit": {
        "semi_major_axis_km": 7098.0,
        "inclination_deg": 97.8,
        "raan_deg": 44.0,
        "phase_deg": 188.0
      }
    },
    {
      "enabled": true,
      "station_id": "STATION-2",
      "orbit": {
        "semi_major_axis_km": 7086.0,
        "inclination_deg": 97.1,
        "raan_deg": 286.0,
        "phase_deg": 74.0
      }
    }
  ],
  "fuel_policy": {
    "enforce_station_return": true,
    "minimum_reserve_kg": 0.25
  }
}
```

## Output

All artifacts land in `outputs/runs/`:

| File | Description |
|------|-------------|
| `mission_globe_viewer.html` | Interactive mission replay (open in browser) |
| `mission_summary.json` | Final mission stats |
| `mission_timeline.json` | Per-frame graph state, edges, positions |
| `mission_events.json` | Timestamped event log |
| `mission_snapshot.json` | Full end-of-mission state snapshot |
| `mission_report.md` | Human-readable mission report |
| `orbital_swarm_demo.wbt` | Webots world file |

## Architecture

Pure-stdlib Python with no external dependencies:

```
orbital_swarm/
  models.py      -- dataclasses: SatelliteState, DebrisState, Bid, CloseApproach, MissionEvent
  orbital.py     -- circular orbit propagation, transfer-cost estimation
  planning.py    -- distributed auction with return-to-station enforcement
  risk.py        -- collision prediction and avoidance negotiation
  sim.py         -- main simulation loop, mission graph builder, output writer
  html_viz.py    -- in-browser globe replay viewer generator
  viz.py         -- legacy Tk-based mission-control UI
  config/        -- mission.json, satellites.json, debris.json
  webots/        -- Webots world builder bridge
```

- Simplified Keplerian propagation (circular LEO).
- Approximate delta-v costs for transfer estimation.
- Discrete timestep simulation with frame-by-frame history.
- 2D canvas globe with Earth gridlines, orbit paths, and drag-to-rotate.

## How It Works

Each timestep:

1. **Propagate** orbits -- advance satellite and debris positions
2. **Complete transfers** -- any satellite whose ETA has arrived captures its debris
3. **Run auction** -- unassigned satellites bid on uncaptured debris using the cheapest-return-station scoring function
4. **Check collisions** -- pairwise close-approach prediction; the better-fueled, lower-priority satellite performs an avoidance burn
5. **Record frame** -- snapshot the mission graph for the replay viewer

## Demo

<img width="1279" height="673" alt="image" src="https://github.com/user-attachments/assets/fb24a402-d1b8-485e-b72a-fa343c0c66a6" />
