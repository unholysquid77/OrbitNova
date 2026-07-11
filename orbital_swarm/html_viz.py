from __future__ import annotations

import json
from pathlib import Path


def write_html_viewer(output_path: str | Path, timeline: dict) -> Path:
    path = Path(output_path)
    data_json = json.dumps(timeline)
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Orbital Swarm Globe Viewer</title>
  <style>
    :root {{
      --bg: #06111a;
      --panel: #0c1a25;
      --line: #1c3344;
      --text: #dbf2ff;
      --muted: #7eb6d6;
      --accent: #45b7ff;
      --good: #4ee29a;
      --warn: #ffd166;
      --bad: #ff6b57;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", sans-serif;
      background:
        radial-gradient(circle at top left, #12324a 0%, transparent 28%),
        radial-gradient(circle at bottom right, #0f2438 0%, transparent 25%),
        var(--bg);
      color: var(--text);
    }}
    .layout {{
      display: grid;
      grid-template-columns: 1.3fr 0.9fr;
      gap: 18px;
      padding: 18px;
      min-height: 100vh;
    }}
    .panel {{
      background: rgba(12, 26, 37, 0.92);
      border: 1px solid rgba(126, 182, 214, 0.14);
      border-radius: 18px;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.25);
    }}
    .viewer {{
      padding: 14px;
    }}
    .title {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      padding: 6px 6px 14px;
    }}
    .title h1 {{
      margin: 0;
      font-size: 28px;
      letter-spacing: 0.02em;
    }}
    .title .meta {{
      color: var(--muted);
      font-family: Consolas, monospace;
      font-size: 13px;
    }}
    canvas {{
      width: 100%;
      height: auto;
      display: block;
      border-radius: 14px;
      background:
        radial-gradient(circle at 50% 45%, rgba(54, 104, 144, 0.22), transparent 35%),
        linear-gradient(180deg, #07131d 0%, #08131b 100%);
      border: 1px solid rgba(126, 182, 214, 0.1);
    }}
    .controls {{
      display: grid;
      grid-template-columns: auto auto 1fr auto;
      gap: 12px;
      align-items: center;
      margin-top: 14px;
      color: var(--muted);
      font-family: Consolas, monospace;
      font-size: 13px;
    }}
    button, input[type="range"] {{
      accent-color: var(--accent);
    }}
    button {{
      background: #112636;
      color: var(--text);
      border: 1px solid rgba(126, 182, 214, 0.16);
      border-radius: 999px;
      padding: 8px 14px;
      cursor: pointer;
    }}
    .sidebar {{
      display: grid;
      grid-template-rows: auto auto auto 1fr;
      gap: 16px;
      padding: 18px;
    }}
    .section h2 {{
      margin: 0 0 10px;
      font-size: 16px;
      color: var(--text);
    }}
    .metrics {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }}
    .metric {{
      background: rgba(8, 18, 26, 0.72);
      border: 1px solid rgba(126, 182, 214, 0.1);
      border-radius: 14px;
      padding: 12px;
    }}
    .metric .label {{
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .metric .value {{
      margin-top: 6px;
      font: 600 22px Consolas, monospace;
    }}
    .fleet, .feed {{
      display: grid;
      gap: 8px;
    }}
    .row {{
      padding: 10px 12px;
      border-radius: 12px;
      background: rgba(8, 18, 26, 0.72);
      border: 1px solid rgba(126, 182, 214, 0.08);
      font-family: Consolas, monospace;
      font-size: 13px;
    }}
    .legend-list {{
      display: grid;
      gap: 8px;
    }}
    .legend-item {{
      display: flex;
      align-items: center;
      gap: 10px;
      color: var(--muted);
      font-size: 13px;
    }}
    .legend-swatch {{
      width: 18px;
      height: 18px;
      border-radius: 999px;
      flex: 0 0 auto;
      border: 1px solid rgba(255,255,255,0.14);
    }}
    .legend-line {{
      width: 22px;
      height: 0;
      border-top: 3px solid var(--accent);
      flex: 0 0 auto;
    }}
    .hover-card {{
      min-height: 108px;
      white-space: pre-line;
    }}
    .caption {{
      color: var(--muted);
      font-size: 12px;
      margin-top: 10px;
    }}
  </style>
</head>
<body>
  <div class="layout">
    <div class="panel viewer">
      <div class="title">
        <h1>Orbital Swarm Mission Globe</h1>
        <div class="meta" id="meta"></div>
      </div>
      <canvas id="scene" width="920" height="760"></canvas>
      <div class="controls">
        <button id="toggle">Pause</button>
        <label>Speed <input id="speed" type="range" min="60" max="900" step="20" value="680"></label>
        <input id="scrub" type="range" min="0" max="0" step="1" value="0">
        <span id="frameLabel">Frame 0</span>
      </div>
      <div class="caption">Drag on the canvas to rotate the globe. Blue edges are live assignments. Green edges are return-feasible, red are return-infeasible, gray are station-agnostic. Yellow edges link debris to their nearest station.</div>
    </div>
    <div class="panel sidebar">
      <div class="section">
        <h2>Mission Metrics</h2>
        <div class="metrics" id="metrics"></div>
      </div>
      <div class="section">
        <h2>Fleet</h2>
        <div class="fleet" id="fleet"></div>
      </div>
      <div class="section">
        <h2>Legend / Hover</h2>
        <div class="legend-list">
          <div class="legend-item"><span class="legend-swatch" style="background:#4ee29a"></span><span>Satellite</span></div>
          <div class="legend-item"><span class="legend-swatch" style="background:#ff6b57"></span><span>Debris</span></div>
          <div class="legend-item"><span class="legend-swatch" style="background:#ffd166"></span><span>Station / Avoidance state</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#42b3ff"></span><span>Active assignment edge</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#3ecf8e"></span><span>Opportunity (return-feasible)</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#ff6b57"></span><span>Opportunity (return-infeasible)</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#4d6b8a"></span><span>Opportunity (station-agnostic)</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#3ecf8e"></span><span>Return path to station</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#ffd166"></span><span>Debris to station link</span></div>
          <div class="legend-item"><span class="legend-line" style="border-top-color:#2f4660"></span><span>Debris mesh edge</span></div>
        </div>
        <div class="row hover-card" id="hoverCard">Hover a node or edge to inspect it.</div>
      </div>
      <div class="section">
        <h2>Event Feed</h2>
        <div class="feed" id="feed"></div>
      </div>
    </div>
  </div>
  <script>
    const DATA = __DATA_JSON__;
    const canvas = document.getElementById("scene");
    const ctx = canvas.getContext("2d");
    const toggle = document.getElementById("toggle");
    const speed = document.getElementById("speed");
    const scrub = document.getElementById("scrub");
    const frameLabel = document.getElementById("frameLabel");
    const meta = document.getElementById("meta");
    const metricsEl = document.getElementById("metrics");
    const fleetEl = document.getElementById("fleet");
    const feedEl = document.getElementById("feed");
    const hoverCard = document.getElementById("hoverCard");

    let frameIndex = 0;
    let playing = true;
    let yaw = 25;
    let pitch = DATA.pitch_deg;
    let dragging = false;
    let lastPointer = null;
    let hoverState = null;
    let projectedNodes = [];
    let projectedEdges = [];
    let captureEffects = [];
    let lastDebrisIds = {{}};
    scrub.max = Math.max(0, DATA.frames.length - 1);

    function rotate(point, yawDeg, pitchDeg) {{
      const yawRad = yawDeg * Math.PI / 180;
      const pitchRad = pitchDeg * Math.PI / 180;
      const [x, y, z] = point;
      const x1 = x * Math.cos(yawRad) - y * Math.sin(yawRad);
      const y1 = x * Math.sin(yawRad) + y * Math.cos(yawRad);
      const z1 = z;
      const x2 = x1;
      const y2 = y1 * Math.cos(pitchRad) - z1 * Math.sin(pitchRad);
      const z2 = y1 * Math.sin(pitchRad) + z1 * Math.cos(pitchRad);
      return [x2, y2, z2];
    }}

    function project(point, scale) {{
      const [x, y, z] = rotate(point, yaw, pitch);
      const cam = 18000;
      const perspective = cam / Math.max(1000, cam - z);
      return [420 + x * scale * perspective, 380 - y * scale * perspective, z];
    }}

    function drawEarth() {{
      ctx.beginPath();
      ctx.fillStyle = "#123b66";
      ctx.strokeStyle = "#88d7ff";
      ctx.lineWidth = 2;
      ctx.arc(420, 380, 120, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      const earthScale = 120 / 6371;
      ctx.lineWidth = 1;
      for (let latDeg = -60; latDeg <= 60; latDeg += 30) {{
        ctx.beginPath();
        let started = false;
        const lat = latDeg * Math.PI / 180;
        for (let lonDeg = 0; lonDeg <= 360; lonDeg += 10) {{
          const lon = lonDeg * Math.PI / 180;
          const x = 6371 * Math.cos(lat) * Math.cos(lon);
          const y = 6371 * Math.cos(lat) * Math.sin(lon);
          const z = 6371 * Math.sin(lat);
          const [sx, sy, depth] = project([x, y, z], earthScale);
          if (depth >= -2500) {{
            if (!started) {{ ctx.moveTo(sx, sy); started = true; }}
            else {{ ctx.lineTo(sx, sy); }}
          }}
        }}
        ctx.strokeStyle = "#295987";
        ctx.stroke();
      }}

      for (let lonDeg = 0; lonDeg < 360; lonDeg += 30) {{
        ctx.beginPath();
        let started = false;
        const lon = lonDeg * Math.PI / 180;
        for (let latDeg = -90; latDeg <= 90; latDeg += 8) {{
          const lat = latDeg * Math.PI / 180;
          const x = 6371 * Math.cos(lat) * Math.cos(lon);
          const y = 6371 * Math.cos(lat) * Math.sin(lon);
          const z = 6371 * Math.sin(lat);
          const [sx, sy, depth] = project([x, y, z], earthScale);
          if (depth >= -2500) {{
            if (!started) {{ ctx.moveTo(sx, sy); started = true; }}
            else {{ ctx.lineTo(sx, sy); }}
          }}
        }}
        ctx.strokeStyle = "#214d78";
        ctx.stroke();
      }}
    }}

    function drawOrbitPath(orbit, scale) {{
      const points = [];
      for (let i = 0; i <= 80; i++) {{
        const phase = (orbit.phase_deg + (360 * i / 80)) % 360;
        const phaseRad = phase * Math.PI / 180;
        const inc = orbit.inclination_deg * Math.PI / 180;
        const raan = orbit.raan_deg * Math.PI / 180;
        const r = orbit.semi_major_axis_km;
        const xOrb = r * Math.cos(phaseRad);
        const yOrb = r * Math.sin(phaseRad);
        const x = xOrb * Math.cos(raan) - yOrb * Math.cos(inc) * Math.sin(raan);
        const y = xOrb * Math.sin(raan) + yOrb * Math.cos(inc) * Math.cos(raan);
        const z = yOrb * Math.sin(inc);
        points.push([x, y, z]);
      }}
      for (let i = 0; i < points.length - 1; i++) {{
        const a = project(points[i], scale);
        const b = project(points[i + 1], scale);
        ctx.strokeStyle = ((a[2] + b[2]) / 2) < 0 ? "#1a2d3d" : "#253d4f";
        ctx.lineWidth = 0.7;
        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(b[0], b[1]);
        ctx.stroke();
      }}
    }}

    function formatNodeDetails(node) {{
      const lines = [
        `${node.id}`,
        `type=${node.kind}`,
      ];
      if (node.kind === "satellite") {{
        lines.push(`status=${node.status}`);
        lines.push(`fuel=${Number(node.fuel_kg).toFixed(2)} kg`);
        lines.push(`task=${node.assigned_debris_id || "-"}`);
      }} else if (node.kind === "debris") {{
        lines.push(`priority=${node.priority}`);
        lines.push(`size=${node.size_class}`);
      }} else if (node.kind === "station") {{
        lines.push(`status=${node.status}`);
      }}
      return lines.join("\\n");
    }}

    function formatEdgeDetails(edge) {{
      const lines = [
        `${edge.source} -> ${edge.target}`,
        `type=${edge.kind}`,
      ];
      if (edge.delta_v_m_s !== undefined) lines.push(`delta-v=${Number(edge.delta_v_m_s).toFixed(2)} m/s`);
      if (edge.fuel_cost_kg !== undefined) lines.push(`fuel=${Number(edge.fuel_cost_kg).toFixed(3)} kg`);
      if (edge.eta_s !== undefined) lines.push(`eta=${Math.round(edge.eta_s)} s`);
      if (edge.kind === "opportunity") {{
        if (edge.return_feasible !== undefined) {{
          lines.push(`return_feasible=${edge.return_feasible}`);
          if (edge.return_station_id) lines.push(`return_station=${edge.return_station_id}`);
          if (edge.return_fuel_cost_kg !== undefined) lines.push(`return_fuel=${Number(edge.return_fuel_cost_kg).toFixed(3)} kg`);
          if (edge.return_delta_v_m_s !== undefined) lines.push(`return_delta-v=${Number(edge.return_delta_v_m_s).toFixed(2)} m/s`);
          if (edge.return_eta_s !== undefined) lines.push(`return_eta=${Math.round(edge.return_eta_s)} s`);
          if (edge.total_fuel_cost_kg !== undefined) lines.push(`total_fuel=${Number(edge.total_fuel_cost_kg).toFixed(3)} kg`);
        }} else {{
          lines.push(`return_feasible=unknown (no station configured)`);
        }}
      }}
      return lines.join("\\n");
    }}

    function distancePointToSegment(px, py, ax, ay, bx, by) {{
      const dx = bx - ax;
      const dy = by - ay;
      const lenSq = dx * dx + dy * dy;
      if (lenSq === 0) return Math.hypot(px - ax, py - ay);
      let t = ((px - ax) * dx + (py - ay) * dy) / lenSq;
      t = Math.max(0, Math.min(1, t));
      const cx = ax + t * dx;
      const cy = ay + t * dy;
      return Math.hypot(px - cx, py - cy);
    }}

    function render(frame) {{
      const scale = 290 / DATA.max_radius_km;

      try {{
        if (!frame || !frame.graph || !frame.graph.nodes || frame.graph.nodes.length === 0) {{
          throw new Error('frame has no nodes');
        }}
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        drawEarth();
      frame.orbits.forEach(orbit => drawOrbitPath(orbit, scale));

      const positions = Object.fromEntries(frame.graph.nodes.map(node => [node.id, node.position]));
      // --- capture detection ---
      const currentDebrisIds = {{}};
      for (const node of frame.graph.nodes) {{
        if (node.kind === "debris") currentDebrisIds[node.id] = node.position;
      }}
      for (const [id, pos] of Object.entries(lastDebrisIds)) {{
        if (!currentDebrisIds[id]) {{
          captureEffects.push({{ id, position: pos, time_s: frame.time_s }});
        }}
      }}
      lastDebrisIds = currentDebrisIds;
      const edges = frame.graph.edges
        .filter(edge => positions[edge.source] && positions[edge.target])
        .map(edge => {{
          const a = project(positions[edge.source], scale);
          const b = project(positions[edge.target], scale);
          const avgDepth = (a[2] + b[2]) / 2;
          return {{ edge, a, b, avgDepth }};
        }}).sort((l, r) => l.avgDepth - r.avgDepth);
      projectedEdges = edges;

      edges.forEach(({{ edge, a, b }}) => {{
        let edgeColor, edgeWidth, opacity;
        if (edge.kind === "opportunity") {{
          if (edge.return_feasible === true) {{
            edgeColor = "#3ecf8e"; edgeWidth = 1.2; opacity = 0.55;
          }} else if (edge.return_feasible === false) {{
            edgeColor = "#ff6b57"; edgeWidth = 1.2; opacity = 0.55;
          }} else {{
            edgeColor = "#4d6b8a"; edgeWidth = 0.8; opacity = 0.35;
          }}
        }} else if (edge.kind === "assignment") {{
          edgeColor = "#42b3ff"; edgeWidth = 1.8; opacity = 0.6;
        }} else if (edge.kind === "return_path") {{
          edgeColor = edge.feasible === false ? "#ff6b57" : "#3ecf8e"; edgeWidth = 1.0; opacity = 0.4;
        }} else if (edge.kind === "station_link") {{
          edgeColor = "#c09030"; edgeWidth = 0.7; opacity = 0.3;
        }} else if (edge.kind === "debris_mesh") {{
          edgeColor = "#2f4660"; edgeWidth = 0.6; opacity = 0.25;
        }} else {{
          edgeColor = "#4d6b8a"; edgeWidth = 0.8; opacity = 0.35;
        }}

        const isHovered = hoverState && hoverState.kind === "edge" && hoverState.ref === edge;

        ctx.globalAlpha = isHovered ? 1.0 : opacity;
        ctx.strokeStyle = isHovered ? "#ffffff" : edgeColor;
        ctx.lineWidth = isHovered ? edgeWidth + 1.5 : edgeWidth;
        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(b[0], b[1]);
        ctx.stroke();
        ctx.globalAlpha = 1.0;

        if (edge.kind === "assignment") {{
          const mx = (a[0] + b[0]) / 2;
          const my = (a[1] + b[1]) / 2;
          ctx.fillStyle = "#8bd9ff";
          ctx.beginPath();
          ctx.arc(mx, my, 2.5, 0, Math.PI * 2);
          ctx.fill();
        }}
      }});

      const nodes = frame.graph.nodes.map(node => {{
        const projected = project(node.position, scale);
        return {{ node, projected, radius: node.kind === "debris" ? 3.5 : 5 }};
      }}).sort((l, r) => l.projected[2] - r.projected[2]);
      projectedNodes = nodes;

      ctx.font = "11px Consolas";
      ctx.textBaseline = "middle";
      nodes.forEach(({{ node, projected, radius }}) => {{
        const [x, y] = projected;
        let color = "#4ee29a";
        if (node.kind === "debris") color = "#ff6b57";
        if (node.kind === "station") color = "#ffd166";
        if (node.kind === "satellite" && node.status === "avoiding") color = "#ffd166";
        const isHovered = hoverState && hoverState.kind === "node" && hoverState.ref === node;
        if (isHovered) {{
          ctx.save();
          ctx.fillStyle = "rgba(255,255,255,0.10)";
          ctx.beginPath();
          ctx.arc(x, y, radius + 7, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }}
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, isHovered ? radius + 1 : radius, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#d9eef9";
        ctx.fillText(node.id, x + 9, y - 2);
      }});

      // --- capture glow effects ---
      captureEffects = captureEffects.filter(eff => {{
        const age = frame.time_s - eff.time_s;
        if (age > 2.5) return false;
        const progress = age / 2.5;
        const r = 5 + progress * 16;
        const alpha = (1 - progress) * 0.7;
        const pulse = 0.5 + 0.5 * Math.sin(progress * Math.PI * 3);
        const [gx, gy] = project(eff.position, scale);
        ctx.globalAlpha = alpha * pulse;
        ctx.strokeStyle = "#4ee29a";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(gx, gy, r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = "rgba(78,226,154,0.35)";
        ctx.beginPath();
        ctx.arc(gx, gy, r * 0.4, 0, Math.PI * 2);
        ctx.fill();
        return true;
      }});
      ctx.globalAlpha = 1.0;

      meta.textContent = `T+ ${Math.round(frame.time_s)} s | Captured ${frame.summary.captured}/${frame.summary.capture_goal} | Fuel ${frame.summary.remaining_fuel_kg.toFixed(2)} kg`;
      frameLabel.textContent = `Frame ${frameIndex + 1}/${DATA.frames.length}`;
      scrub.value = String(frameIndex);

      metricsEl.innerHTML = [
        ["Captured", frame.summary.captured],
        ["Fuel (kg)", frame.summary.remaining_fuel_kg.toFixed(2)],
        ["Maneuvers", frame.summary.maneuvers],
        ["Nodes", frame.graph.nodes.length],
      ].map(([label, value]) => `<div class="metric"><div class="label">${{label}}</div><div class="value">${{value}}</div></div>`).join("");

      fleetEl.innerHTML = frame.summary.satellites.map(sat =>
        `<div class="row">${{sat.sat_id}} fuel=${{sat.fuel_kg.toFixed(2)}} task=${{sat.assigned_debris_id || "-"}} status=${{sat.status}}</div>`
      ).join("");

      const feedEvents = DATA.events.filter(event => event.time_s <= frame.time_s).slice(-12);
      feedEl.innerHTML = feedEvents.map(event =>
        `<div class="row">[${{Math.round(event.time_s)}}s] ${{event.message}}</div>`
      ).join("");

      if (hoverState?.kind === "node") {{
        hoverCard.textContent = formatNodeDetails(hoverState.ref);
      }} else if (hoverState?.kind === "edge") {{
        hoverCard.textContent = formatEdgeDetails(hoverState.ref);
      }} else {{
        hoverCard.textContent = "Hover a node or edge to inspect it.";
      }}

      }} catch(e) {{
        hoverCard.textContent = 'RENDER ERROR at frame ' + frameIndex + ': ' + (e && e.message || e);
      }}
    }}

    function tick() {{
      const frame = DATA.frames[frameIndex];
      if (frame && frame.graph && frame.graph.nodes && frame.graph.nodes.length > 0) {{
        render(frame);
      }}
      if (playing) {{
        frameIndex = (frameIndex + 1) % DATA.frames.length;
      }}
      lastTick = window.setTimeout(tick, Math.max(30, 960 - Number(speed.value)));
    }}
    let lastTick = null;

    toggle.addEventListener("click", () => {{
      playing = !playing;
      toggle.textContent = playing ? "Pause" : "Play";
    }});

    scrub.addEventListener("input", () => {{
      frameIndex = Number(scrub.value);
      render(DATA.frames[frameIndex]);
    }});

    canvas.addEventListener("mousedown", event => {{
      dragging = true;
      lastPointer = [event.clientX, event.clientY];
      canvas.style.cursor = "grabbing";
    }});

    window.addEventListener("mouseup", () => {{
      dragging = false;
      lastPointer = null;
      canvas.style.cursor = "grab";
    }});

    canvas.addEventListener("mousemove", event => {{
      if (!dragging || !lastPointer) return;
      const dx = event.clientX - lastPointer[0];
      const dy = event.clientY - lastPointer[1];
      yaw = (yaw + dx * 0.35) % 360;
      pitch = Math.max(-75, Math.min(75, pitch - dy * 0.2));
      lastPointer = [event.clientX, event.clientY];
      render(DATA.frames[frameIndex]);
    }});

    canvas.addEventListener("mousemove", event => {{
      if (dragging) return;
      const rect = canvas.getBoundingClientRect();
      const scaleX = canvas.width / rect.width;
      const scaleY = canvas.height / rect.height;
      const mx = (event.clientX - rect.left) * scaleX;
      const my = (event.clientY - rect.top) * scaleY;

      let hovered = null;
      for (let i = projectedNodes.length - 1; i >= 0; i -= 1) {{
        const entry = projectedNodes[i];
        const [x, y] = entry.projected;
        if (Math.hypot(mx - x, my - y) <= entry.radius + 8) {{
          hovered = {{ kind: "node", ref: entry.node }};
          break;
        }}
      }}

      if (!hovered) {{
        let bestEdge = null;
        let bestDist = Infinity;
        for (const entry of projectedEdges) {{
          const dist = distancePointToSegment(mx, my, entry.a[0], entry.a[1], entry.b[0], entry.b[1]);
          if (dist < bestDist) {{
            bestDist = dist;
            bestEdge = entry.edge;
          }}
        }}
        if (bestEdge && bestDist <= 8) hovered = {{ kind: "edge", ref: bestEdge }};
      }}

      const changed =
        (!hoverState && hovered) ||
        (hoverState && !hovered) ||
        (hoverState && hovered && (hoverState.kind !== hovered.kind || hoverState.ref !== hovered.ref));
      hoverState = hovered;
      if (changed) render(DATA.frames[frameIndex]);
    }});

    canvas.addEventListener("mouseleave", () => {{
      if (!dragging) canvas.style.cursor = "grab";
      hoverState = null;
      render(DATA.frames[frameIndex]);
    }});

    canvas.style.cursor = "grab";

    render(DATA.frames[0]);
    tick();
  </script>
</body>
</html>
"""
    normalized = html.replace("{{", "{").replace("}}", "}")
    path.write_text(normalized.replace("__DATA_JSON__", data_json), encoding="utf-8")
    return path
