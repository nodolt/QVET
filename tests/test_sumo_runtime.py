from __future__ import annotations

import os
import unittest

from qvet_demo.simulation.sumo_runtime import ensure_sumo_home


class SumoRuntimeTests(unittest.TestCase):
    def test_sumo_home_resolves_package_root_not_scripts_launcher(self) -> None:
        previous = os.environ.pop("SUMO_HOME", None)
        try:
            home = ensure_sumo_home()
            self.assertTrue((home / "bin").is_dir())
            self.assertTrue((home / "tools").is_dir())
        finally:
            if previous is None:
                os.environ.pop("SUMO_HOME", None)
            else:
                os.environ["SUMO_HOME"] = previous


if __name__ == "__main__":
    unittest.main()
