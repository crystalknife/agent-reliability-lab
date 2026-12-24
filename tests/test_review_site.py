"""The review site asks what the kit asks, and the answers file that it makes is one that the import takes."""

import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from minilab.finbench import spec as S
from minilab.finbench.annotations import imports, store
from minilab.finbench.review import kit

from test_finbench_annotations import WHO
from test_finbench_review_kit import Fields

ROOT = Path(__file__).resolve().parent.parent
found = importlib.util.spec_from_file_location("export_review", ROOT / "scripts" / "export_review.py")
export = importlib.util.module_from_spec(found)
found.loader.exec_module(export)
STRIPS = shutil.which("node") and subprocess.run(["node", "-p", "process.features.typescript"], capture_output=True, text=True).stdout.strip() in ("strip", "transform")


class ReviewSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content, cls.spec = export.build(), S.load_spec(export.SPEC)

    def test_the_committed_questions_are_current(self):
        self.assertEqual(export.main(["--check"]), 0)

    def test_it_asks_about_every_task_of_the_kit_in_the_kits_order_and_words(self):
        page = kit.page(self.spec).decode("utf-8")
        self.assertEqual([t["id"] for t in self.content["tasks"]], Fields(page).tasks)
        self.assertEqual((self.content["short"], len(self.content["tasks"])), (18, 57))
        for n, t in enumerate(self.content["tasks"], 1):
            self.assertIn(f'<h3 id="task-{n}">{n}. {kit.esc(t["title"])}</h3>', page)
            self.assertLessEqual(len(f"{n}. {t['title']}"), 120)                # the receiver's limit for a label
            for text in (t["request"], *t["records"], *t["fold"], *t["faults"], *t["right"], *t["wrong"]):
                self.assertIn(kit.esc(text), page)
        words = export.text(page)
        for text in (self.content["bank"], self.content["help"], self.content["weigh"]):
            self.assertNotIn("<", text)
            self.assertIn(text, words)
        for minutes in self.content["minutes"]:
            self.assertRegex(words, rf"[Aa]bout {minutes} minutes")

    @unittest.skipUnless(STRIPS, "a Node that reads TypeScript runs the site's code")
    def test_the_answers_file_of_the_site_is_imported(self):
        content, ids = self.content, [t["id"] for t in self.content["tasks"]]
        kept = {"name": "Not in the file", "typed": {"note": "", "weights": {"T1": "10", "T2": "6", "T3": "3", "T4": "2.5", "T5": "0"}, "tasks": {
            ids[0]: {"value": "yes", "note": ""}, ids[1]: {"value": "no", "note": "vertical\x0btab, half \ud800, \u0905 \U0001f600"},
            ids[56]: {"value": "with_changes", "note": "x" * store.MAX_NOTE}}}}
        code = (ROOT / "frontend" / "review" / "answers.ts").as_uri()
        run = (f"import {{ collect, restore }} from {json.dumps(code)};\n"
               f"const {{ typed }} = restore({json.dumps(json.dumps(kept))}, {json.dumps(ids)}, {json.dumps([t['id'] for t in content['tiers']])});\n"
               f"const suite = {json.dumps({k: content[k] for k in ('spec_id', 'spec_sha256', 'taxonomy')})};\n"
               "process.stdout.write(JSON.stringify(collect(typed, suite, new Date().toISOString())));")
        done = subprocess.run(["node", "--input-type=module", "-"], input=run, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("Not in the file", done.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "answers.json"
            file.write_text(done.stdout, encoding="utf-8")
            path = store.prepare(Path(tmp) / "a.sqlite", create=True)
            self.assertEqual(imports.import_answers(file, path, *WHO), {"added": 4, "corrected": 0, "unchanged": 0})


if __name__ == "__main__":
    unittest.main()
