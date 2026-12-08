"""The built-in FinRel spec, and the data it needs, ship in the wheel.

The test builds a wheel from a copy of the source tree, installs it into an isolated target directory, and runs
the FinRel CLI from that installed copy. Building in the checkout would leave build/ and *.egg-info behind.

It needs no network: no build isolation, no index. It is skipped where an offline build is impossible (no pip, no
setuptools, or a setuptools older than 70.1 without the `wheel` package)."""

import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from minilab.finbench import spec as S

ROOT = Path(__file__).resolve().parents[1]


def _offline_build_possible() -> bool:
    if importlib.util.find_spec("pip") is None:
        return False
    try:
        version = importlib.metadata.version("setuptools")   # read without importing setuptools
    except importlib.metadata.PackageNotFoundError:
        return False
    try:
        major, minor = (int(part) for part in version.split(".")[:2])
    except ValueError:
        return False
    if (major, minor) < (61, 0):                              # pyproject package-data support
        return False
    return (major, minor) >= (70, 1) or importlib.util.find_spec("wheel") is not None


def _run(cmd, **kwargs):
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=600, **kwargs)
    if done.returncode != 0:
        raise AssertionError(f"{cmd[:6]} exited {done.returncode}:\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
    return done


@unittest.skipUnless(_offline_build_possible(), "an offline wheel build needs pip and setuptools>=70.1 (or wheel)")
class WheelInstall(unittest.TestCase):
    def test_the_installed_wheel_locates_loads_and_runs_the_built_in_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            tree = tmp / "tree"
            shutil.copytree(ROOT / "src", tree / "src",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
            shutil.copy2(ROOT / "pyproject.toml", tree / "pyproject.toml")
            pip = [sys.executable, "-m", "pip", "--disable-pip-version-check", "--no-input", "-q"]
            _run(pip + ["wheel", "--no-deps", "--no-build-isolation", "--no-index", "-w", str(tmp / "dist"),
                        str(tree)])
            wheels = list((tmp / "dist").glob("minilab-*.whl"))
            self.assertEqual(len(wheels), 1, wheels)
            names = set(zipfile.ZipFile(wheels[0]).namelist())
            for data in ("minilab/finbench/specs/finrel-0.1-dev.json", "minilab/finbench/specs/finrel-0.2-dev.json",
                         "minilab/bankops/suites/meridian_v0_6_pilot.json", "minilab/bankops/envs/meridian_v0_5.json",
                         "minilab/bankops/suites/meridian_v0_5_pilot.json"):
                self.assertIn(data, names)

            site = tmp / "site"
            _run(pip + ["install", "--no-deps", "--no-index", "--target", str(site), str(wheels[0])])
            env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")}
            env.update(PYTHONPATH=str(site), PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")

            # the installed copy, not this checkout, is what runs; it finds the built-in spec by id
            probe = _run([sys.executable, "-s", "-c",
                          "import minilab.finbench.spec as s; print(s.__file__); "
                          "print(s.load_spec('finrel-0.1-dev').sha256)"], cwd=tmp, env=env).stdout.splitlines()
            # one value per line: an install path may contain spaces (review of 81b8a2c)
            self.assertTrue(Path(probe[0]).resolve().is_relative_to(site.resolve()), probe[0])
            self.assertEqual(probe[1], S.load_spec("finrel-0.1-dev").sha256)

            cli = _run([sys.executable, "-s", "-m", "minilab.finbench", "run", "--agent", "reference:overclaim",
                        "--out", str(tmp / "runs"), "--quiet"], cwd=tmp, env=env).stdout
            self.assertIn(": completed; 3/3 episodes persisted;", cli)
            self.assertIn("summary.json written", cli)


if __name__ == "__main__":
    unittest.main()
