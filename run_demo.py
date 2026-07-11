import argparse
import json
import webbrowser
from pathlib import Path
from tkinter import TclError

from orbital_swarm.html_viz import write_html_viewer
from orbital_swarm.sim import MissionSimulator
from orbital_swarm.webots.worldbuilder import write_world_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Orbital swarm debris collection demo")
    parser.add_argument(
        "--config-dir",
        default=str(Path(__file__).parent / "orbital_swarm" / "config"),
        help="Directory containing mission.json, satellites.json, and debris.json",
    )
    parser.add_argument("--steps", type=int, default=300, help="Simulation steps")
    parser.add_argument("--dt", type=float, default=25.0, help="Seconds per simulation step")
    parser.add_argument(
        "--viewer",
        choices=("html", "tk"),
        default="html",
        help="Visualization mode. 'html' is the default globe replay viewer.",
    )
    parser.add_argument("--headless", action="store_true", help="Generate outputs without launching a viewer")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the HTML viewer in a browser")
    parser.add_argument("--sleep-ms", type=int, default=280, help="UI delay between frames")
    args = parser.parse_args()

    simulator = MissionSimulator.from_config_dir(args.config_dir)
    used_tk_view = False
    if args.headless or args.viewer == "html":
        simulator.run(steps=args.steps, dt_s=args.dt)
    else:
        try:
            from orbital_swarm.viz import MissionControlUI

            used_tk_view = True
            MissionControlUI(simulator=simulator, max_steps=args.steps, dt_s=args.dt, delay_ms=args.sleep_ms).run()
        except TclError:
            simulator.run(steps=args.steps, dt_s=args.dt)

    output_dir = Path(__file__).parent / "outputs" / "runs"
    output_dir.mkdir(parents=True, exist_ok=True)
    simulator.write_outputs(output_dir)
    write_world_file(output_dir / "orbital_swarm_demo.wbt", simulator)
    timeline_path = output_dir / "mission_timeline.json"
    html_path = write_html_viewer(
        output_dir / "mission_globe_viewer.html",
        timeline=json.loads(timeline_path.read_text(encoding="utf-8")),
    )

    if not args.headless and args.viewer == "html" and not args.no_browser:
        webbrowser.open_new_tab(html_path.resolve().as_uri())
    elif not args.headless and args.viewer == "tk" and not used_tk_view and not args.no_browser:
        webbrowser.open_new_tab(html_path.resolve().as_uri())


if __name__ == "__main__":
    main()
