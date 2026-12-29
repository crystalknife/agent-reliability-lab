"""scripts/core_admission.py: the parts played at the same time make the same decision as one admission after another."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from minilab.finbench import admission as A
from minilab.finbench import spec as S

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "core_admission.py"


class CoreAdmission(unittest.TestCase):
    def test_the_parts_decide_as_the_whole_does(self):
        with tempfile.TemporaryDirectory() as tmp:
            said = subprocess.run([sys.executable, str(SCRIPT), "--spec", "finrel-0.1-dev", "--out", tmp, "--jobs", "2"],
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
            whole = A.admit(S.load_spec("finrel-0.1-dev"), Path(tmp) / "whole")
            self.assertEqual(re.search(r"decision digest ([0-9a-f]{64})", said.stdout).group(1), whole["decision_digest"])


if __name__ == "__main__":
    unittest.main()
