"""The protected-data check detects modified, deleted and unlisted files (scripts/check_protected_data.py)."""

import importlib.util
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_protected_data", ROOT / "scripts" / "check_protected_data.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def in_git_checkout() -> bool:
    return shutil.which("git") is not None and subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode == 0


class TestCompare(unittest.TestCase):
    def test_unchanged_passes(self):
        self.assertEqual(check.compare({"a": "1", "b": "2"}, {"a": "1", "b": "2"}), [])

    def test_modified_deleted_and_unlisted_are_reported(self):
        problems = check.compare({"a": "1", "b": "2"}, {"a": "X", "c": "3"})
        self.assertEqual(problems, ["modified: a", "deleted:  b", "unlisted: c"])

    @unittest.skipUnless(in_git_checkout(), "needs a git checkout (CI's 'Protected data integrity' job checks this)")
    def test_repository_matches_its_manifest(self):
        self.assertEqual(check.compare(check.recorded(), check.committed()), [])


if __name__ == "__main__":
    unittest.main()
