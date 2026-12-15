"""Admission decision digest (B1): a digest of what admission decided, free of run ids, paths and template states."""

import copy
import unittest

from minilab.finbench import admission as A
from minilab.finbench import spec as S
from minilab.finbench.spec import canonical_sha256, thaw


def record_for(raw, run_id="20261213T053230Z-13a965", bundle="/tmp/a"):
    templates = {t["template_id"]: {"decision": "admitted", "cells_checked": 3, "reasons": [], "failing_cells": [],
                                    "oracle_headroom": []} for t in raw["templates"]}
    return {"schema": A.ADMISSION_SCHEMA, "oracle_version": "finrel-oracle/0.2",
            "spec": {"spec_id": raw["spec_id"], "sha256": canonical_sha256(raw),
                     "expectations_sha256": A.expectations_sha256(raw["templates"])},
            "runs": {"careful": {"run_id": run_id, "bundle": bundle, "episodes_sha256": run_id * 2}},
            "templates": templates, "admitted": sorted(templates), "rejected": [],
            "minimum_slice": {"met": True, "unmet": []}, "interrupted": False, "claims_notice": "notice"}


class DecisionDigest(unittest.TestCase):
    def setUp(self):
        self.raw = thaw(S.load_spec("finrel-0.5-dev").raw)
        self.digest = A.decision_digest(record_for(self.raw), self.raw)

    def test_runs_and_paths_do_not_count(self):
        other = record_for(self.raw, run_id="20261214T160933Z-10989e", bundle="C:\\elsewhere")
        other["claims_notice"] = "a reworded notice"
        self.assertEqual(A.decision_digest(other, self.raw), self.digest)

    def test_two_assembled_records_differ_only_in_their_runs(self):
        spec = S.load_spec("finrel-0.5-dev")
        a = A._assemble(spec, {}, {"careful": {"run_id": "a", "bundle": "/x"}}, False)
        b = A._assemble(spec, {}, {"careful": {"run_id": "b", "bundle": "C:\\y"}}, False)
        self.assertNotEqual(A.record_digest(a), A.record_digest(b))
        self.assertEqual(a["decision_digest"], b["decision_digest"])
        self.assertEqual(a["decision_digest"], A.decision_digest(a, self.raw))

    def test_a_refused_runs_output_path_does_not_count(self):
        # #57 review 3: a refused policy's run problem (which can name the output directory) reaches `failing_cells`
        spec = S.load_spec("finrel-0.1-dev")
        raw = thaw(spec.raw)

        def admitted_with_refusal(out):
            problem = f"not run: refused (cannot create the run directory under {out}: Permission denied)"
            return A.judge(spec, {}, {"naive_retry": {"problem": problem}})
        a, b = admitted_with_refusal("/tmp/out-a"), admitted_with_refusal("C:\\Users\\x\\elsewhere")
        details = {f["detail"] for t in a["templates"].values() for c in t["failing_cells"] for f in c["failures"]}
        self.assertTrue(any("/tmp/out-a" in str(d) for d in details))                  # the record keeps the text
        self.assertNotEqual(A.record_digest(a), A.record_digest(b))
        self.assertEqual(a["decision_digest"], b["decision_digest"])
        self.assertEqual(A.decision_digest(a, raw), A.decision_digest(b, raw))
        other = A.judge(spec, {}, {"naive_retry": {"problem": "run stopped: interrupted"}})
        self.assertNotEqual(A.decision_digest(other, raw), A.decision_digest(a, raw))   # other problems still count

    def test_template_states_and_the_heldout_digest_do_not_count(self):
        registered = copy.deepcopy(self.raw)
        for t in registered["templates"]:
            t["state"] = "candidate"
        registered["heldout"]["spec_sha256"] = "0" * 64
        self.assertNotEqual(canonical_sha256(registered), canonical_sha256(self.raw))
        self.assertEqual(A.stateless_spec_sha256(registered), A.stateless_spec_sha256(self.raw))
        self.assertEqual(A.decision_digest(record_for(registered), registered), self.digest)

    def test_decisions_and_the_spec_content_count(self):
        rec = record_for(self.raw)
        tid = rec["admitted"].pop()
        rec["templates"][tid]["decision"] = "rejected"
        rec["rejected"] = [tid]
        self.assertNotEqual(A.decision_digest(rec, self.raw), self.digest)
        rec = record_for(self.raw)
        rec["minimum_slice"] = {"met": False, "unmet": ["x"]}
        self.assertNotEqual(A.decision_digest(rec, self.raw), self.digest)
        changed = copy.deepcopy(self.raw)
        changed["templates"][0]["budget"] = changed["templates"][0].get("budget", 0) + 1
        self.assertNotEqual(A.decision_digest(record_for(changed), changed), self.digest)

    def test_the_spec_must_be_the_one_the_record_judged(self):
        other = copy.deepcopy(self.raw)
        other["templates"][0]["state"] = "candidate"
        with self.assertRaises(ValueError):
            A.decision_digest(record_for(self.raw), other)

    def test_new_records_carry_it_and_the_record_digest_is_unchanged(self):
        self.assertEqual(A.ADMISSION_SCHEMA, "finbench-admission/0.2")
        rec = record_for(self.raw)
        self.assertEqual(A.record_digest(rec), canonical_sha256(rec))


if __name__ == "__main__":
    unittest.main()
