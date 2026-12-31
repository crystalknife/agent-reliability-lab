"""The receiver of the review site (`integrations/review-receiver/Code.gs`) against the package: what it saves is what
`annotations import` takes, and its fixed names and limits are the store's.

The script runs in Node with stand-ins for Google; its own tests are in `integrations/review-receiver/test/`. The answers are
made up by the tests."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from minilab.finbench import spec as S
from minilab.finbench.annotations import imports, store
from minilab.finbench.review import kit

from test_finbench_review_kit import ONE, TWO, answers

GOOGLE = Path(__file__).resolve().parents[1] / "integrations" / "review-receiver" / "test" / "google.mjs"
RUN = """
import {receiver} from %s;
let given = "";
for await (const part of process.stdin.setEncoding("utf8")) given += part;
const {bodies, ids} = JSON.parse(given), g = receiver();
process.stdout.write(JSON.stringify({
  replies: bodies.map((body) => g.post(body)), files: g.part("answers").map((f) => f.content),
  fixed: g.run("({VALUES: Object.keys(VALUES), MAX_NOTE, MAX_BYTES, TAXONOMIES, TIERS, MAX_TASKS})"),
  strange: ids.filter((id) => !g.run("TASK_ID").test(id))}));
"""


def submission(number, content):
    return {"schema": "finrel-review-submission/0.1", "submission_id": f"00000000-0000-4000-8000-{number:012}",
            "name": "Asha Example", "role": "", "website": "", "labels": {}, "answers": content}


@unittest.skipUnless(shutil.which("node"), "node runs the receiver's script")
class Receiver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sent = [answers(), answers(tasks={ONE: {"value": "no", "note": "tab\t \u0905 \U0001f600 <b>&amp;</b>\r\nline \u2028 two"}}),
                    answers(tasks={TWO: {"value": "yes", "note": ""}}, severity_weights=None),
                    answers(severity_weights={**answers()["severity_weights"], "taxonomy": "finrel-taxonomy/0.3"})]
        cls.suites = [S.load_spec(path.stem) for path in sorted(S.SPEC_DIR.glob("*.json"))]
        given = {"bodies": [submission(n, a) for n, a in enumerate(cls.sent)],
                 "ids": [t.template_id for s in cls.suites for t in s.templates]}
        done = subprocess.run(["node", "--input-type=module", "-e", RUN % json.dumps(GOOGLE.as_uri())], input=json.dumps(given),
                              capture_output=True, text=True, encoding="utf-8")
        if done.returncode:
            raise AssertionError(done.stderr)
        cls.out = json.loads(done.stdout)

    def test_the_file_that_it_saves_is_the_file_that_the_import_takes(self):
        self.assertEqual([r["ok"] for r in self.out["replies"]], [True] * 4)
        with tempfile.TemporaryDirectory() as tmp:
            path = store.prepare(Path(tmp) / "a.sqlite", create=True)
            for n, (saved, sent) in enumerate(zip(self.out["files"], self.sent, strict=True)):
                file = Path(tmp) / f"{n}.json"
                file.write_text(saved, encoding="utf-8")
                self.assertEqual(json.loads(saved), sent)
                self.assertEqual(imports.import_answers(file, path, f"A-{n}", "payments operations, 3 years")["added"],
                                 len(sent["tasks"]) + (sent["severity_weights"] is not None))

    def test_its_names_and_limits_are_those_of_the_store(self):
        fixed, asked = self.out["fixed"], sorted({kit.weights_taxonomy(s) for s in self.suites})
        self.assertEqual(fixed["TAXONOMIES"], asked)
        for name in asked:
            self.assertEqual(fixed["TIERS"], {t["id"]: t["name"] for t in store.TAXONOMIES[name].raw["tiers"]})
        self.assertEqual((set(fixed["VALUES"]), fixed["MAX_NOTE"], fixed["MAX_BYTES"]),
                         (set(store.VALIDITY), store.MAX_NOTE, imports.MAX_ANSWERS))

    def test_it_takes_every_task_of_every_public_suite(self):
        self.assertEqual(self.out["strange"], [])
        self.assertLessEqual(max(len(s.templates) for s in self.suites), self.out["fixed"]["MAX_TASKS"])


if __name__ == "__main__":
    unittest.main()
