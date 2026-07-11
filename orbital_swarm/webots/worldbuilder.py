from __future__ import annotations

from pathlib import Path

from orbital_swarm.sim import MissionSimulator


def generate_world(simulator: MissionSimulator) -> str:
    lines = [
        "#VRML_SIM R2025a utf8",
        'EXTERNPROTO "https://raw.githubusercontent.com/cyberbotics/webots/R2025a/projects/objects/backgrounds/protos/TexturedBackground.proto"',
        'EXTERNPROTO "https://raw.githubusercontent.com/cyberbotics/webots/R2025a/projects/objects/backgrounds/protos/TexturedBackgroundLight.proto"',
        "WorldInfo { basicTimeStep 32 }",
        "Viewpoint { orientation 0.25 0.95 0.18 1.2 position 0 220 480 }",
        "TexturedBackground {}",
        "TexturedBackgroundLight {}",
        "Shape { geometry Sphere { radius 24 } appearance PBRAppearance { baseColor 0.1 0.36 0.75 metalness 0 roughness 0.35 } }",
    ]

    for index, satellite in enumerate(simulator.satellites):
        lines.extend(
            [
                f'DEF {satellite.sat_id} Transform {{',
                f"  translation {index * 18 - 30} {60 + index * 4} 0",
                "  children [",
                "    Shape {",
                "      geometry Sphere { radius 3 }",
                "      appearance PBRAppearance { baseColor 0.3 0.9 0.6 roughness 0.4 }",
                "    }",
                "  ]",
                "}",
            ]
        )

    for index, debris in enumerate(simulator.debris_objects):
        lines.extend(
            [
                f'DEF {debris.debris_id} Transform {{',
                f"  translation {index * 14 - 50} {100 + (index % 4) * 5} {40 + index * 8}",
                "  children [",
                "    Shape {",
                "      geometry Sphere { radius 1.5 }",
                "      appearance PBRAppearance { baseColor 0.95 0.4 0.3 roughness 0.7 }",
                "    }",
                "  ]",
                "}",
            ]
        )

    return "\n".join(lines) + "\n"


def write_world_file(output_path: str | Path, simulator: MissionSimulator) -> Path:
    path = Path(output_path)
    path.write_text(generate_world(simulator), encoding="utf-8")
    return path
