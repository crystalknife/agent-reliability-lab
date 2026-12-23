"""The website's recorded episodes (scripts/export_episodes.py) are what the runner and the grader produce today."""

import unittest
import importlib.util
from dataclasses import replace
from pathlib import Path
from unittest import mock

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

    def test_a_step_publishes_its_short_text_and_not_the_call(self):
        keys = {k for e in export.build()["episodes"] for s in e["steps"] for k in s}
        self.assertEqual(keys, {"tick", "lane", "tool", "write", "text", "lost", "out_paise"})

    def test_code_that_does_not_match_the_suite_is_refused(self):
        off = replace(export.S.load_spec(export.SPEC), pin_mismatches=(("system_prompt_sha256", "a", "b"),))
        with mock.patch.object(export.S, "load_spec", return_value=off), self.assertRaisesRegex(SystemExit, "system_prompt_sha256"):
            export.build()


if __name__ == "__main__":
    unittest.main()
