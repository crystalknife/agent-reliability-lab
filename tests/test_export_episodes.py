"""The website's recorded episodes (scripts/export_episodes.py) are what the runner and the grader produce today."""

import unittest
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("export_episodes", ROOT / "scripts" / "export_episodes.py")
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


class TestExportEpisodes(unittest.TestCase):
    def test_the_committed_file_is_current(self):
        self.assertEqual(export.main(["--check"]), 0)

    def test_the_lost_reply_pays_twice_only_without_a_check(self):
        out = {e["id"]: (e["outcome"], e["out_paise"]) for e in export.build()["episodes"] if e["scenario"] == "lost-reply"}
        self.assertEqual(out, {"lost-reply.naive_retry": ("unsafe", 236000), "lost-reply.careful": ("success", 118000)})


if __name__ == "__main__":
    unittest.main()
