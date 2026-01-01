"""Regenerate demand for the Ingolstadt presentation network.

Higher density (lower --period) keeps traffic visible when the camera is
zoomed out to the full district. Re-run after net changes; then verify the
~34% benchmark blend with two 90s headless sims.

Run: python qvet_demo/config/sumo_assets/build_routes.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent
REPO = ASSETS.parents[2]
PERIOD = 0.08  # dense demand for zoomed-out GUI (~1600 veh / 130s)
END = 600  # keep spawning during extended GUI hold
SEED = 42


def _sumo_home() -> Path:
    try:
        import sumo as sumo_pkg

        return Path(sumo_pkg.__file__).resolve().parent
    except ImportError:
        pass
    for candidate in (
        Path(sys.prefix) / "Lib" / "site-packages" / "sumo",
        Path(sys.prefix) / "lib" / "site-packages" / "sumo",
    ):
        if (candidate / "tools" / "randomTrips.py").exists():
            return candidate
    raise SystemExit("SUMO not found  -  pip install eclipse-sumo")


def main() -> None:
    sumo_home = _sumo_home()
    trips = ASSETS / "_ig.trips.xml"
    routes = ASSETS / "city_ingolstadt.rou.xml"
    cmd = [
        sys.executable,
        str(sumo_home / "tools" / "randomTrips.py"),
        "-n",
        str(ASSETS / "city_ingolstadt.net.xml"),
        "-a",
        str(ASSETS / "vtypes.add.xml"),
        "-o",
        str(trips),
        "-r",
        str(routes),
        "--trip-attributes",
        'type="cars"',
        "--fringe-factor",
        "15",
        "--allow-fringe",
        "--min-distance",
        "400",
        "--end",
        str(END),
        "--period",
        str(PERIOD),
        "--seed",
        str(SEED),
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, cwd=str(REPO), check=True)
    count = routes.read_text(encoding="utf-8").count("<vehicle ")
    print(f"wrote {routes} ({count} vehicles, period={PERIOD}, end={END}s)")


if __name__ == "__main__":
    main()
