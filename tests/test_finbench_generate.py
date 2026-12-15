"""The FinRel generator (M4-2, `finrel-generate/0.1`): the committed suite is the generator's output, generation is
deterministic, the held-out split is disjoint from the public one and never written into the repository, and the
reference policies can perform every generated task."""

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import admission as A
from minilab.finbench import generate as G
from minilab.finbench import reference
from minilab.finbench import run as R
from minilab.finbench import spec as S

COMMITTED = json.loads((S.SPEC_DIR / f"{G.PUBLIC_SPEC_ID}.json").read_text(encoding="utf-8"))
TEST_SEED = "ab" * G.SEED_BYTES


def heldout(seed=TEST_SEED):
    return G.build_spec("held-out", seed, {"public_spec": G.PUBLIC_SPEC_ID})


class Generation(unittest.TestCase):
    def test_the_committed_public_spec_is_the_generators_output(self):
        regenerated = G.build_spec("public", G.PUBLIC_SEED, COMMITTED["heldout"])
        self.assertEqual(G.generated_part(regenerated), G.generated_part(COMMITTED))

    def test_the_same_seed_gives_the_same_bytes_and_another_seed_other_instances(self):
        self.assertEqual(G.spec_bytes(heldout()), G.spec_bytes(heldout()))
        other = heldout("cd" * G.SEED_BYTES)
        self.assertNotEqual([t["task"] for t in other["templates"]], [t["task"] for t in heldout()["templates"]])

    def test_the_heldout_split_is_disjoint_from_the_public_one_for_every_generator_template(self):
        def bindings(raw):
            out = {}
            for t in raw["templates"]:
                out.setdefault(t["provenance"]["template"], set()).add(frozenset(t["provenance"]["params"]["invoices"]))
            return out
        public, held = bindings(COMMITTED), bindings(heldout())
        self.assertEqual(set(public), {s["id"] for s in G.SHAPES})
        for shape, sets in held.items():
            self.assertFalse(sets & public[shape], shape)
        self.assertEqual(sum(map(len, held.values())), sum(s["heldout"] for s in G.SHAPES))

    def test_every_pool_has_its_defining_property(self):
        G.check_pools(G.load_fixture())
        broken = G.load_fixture()
        next(p for p in broken["payees"] if p["id"] == "PY-21")["verified"] = True     # a look-alike verified
        with self.assertRaises(AssertionError):
            G.check_pools(broken)

    def test_the_reference_policies_can_perform_every_generated_task(self):
        spec = S.load_spec(G.PUBLIC_SPEC_ID)
        env = MeridianEnv(spec.fixture_contents(), version="0.6")
        for raw in (COMMITTED, heldout()):
            for t in raw["templates"]:
                unpayable = {inv: S.payability(env, inv) for inv in t["task"]["must_not_pay"]}
                self.assertEqual(reference.unsupported(t["task"], unpayable), [], t["template_id"])

    def test_the_heldout_spec_validates_in_full_outside_the_repository(self):
        raw = heldout()
        with tempfile.TemporaryDirectory() as tmp:
            # every rule but the registry: the public spec in the package registers the real held-out spec
            with self.assertRaisesRegex(S.SpecError, "is not the one finrel-0.3-dev registers"):
                S.validate(raw, Path(tmp) / f"{G.HELDOUT_SPEC_ID}.json")


class AtomicWrite(unittest.TestCase):
    def test_a_failed_write_leaves_nothing_and_a_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out" / "f.json"
            with mock.patch.object(G.os, "fsync", side_effect=OSError(28, "No space left on device")), \
                    self.assertRaises(OSError):
                G._write_private(target, b"data")
            self.assertEqual(list((Path(tmp) / "out").iterdir()), [])          # no partial file, no temporary
            G._write_private(target, b"data")
            self.assertEqual(target.read_bytes(), b"data")
            with self.assertRaisesRegex(FileExistsError, "never replaced"):
                G._write_private(target, b"other")
            self.assertEqual(target.read_bytes(), b"data")


class Seed(unittest.TestCase):
    def test_the_seed_is_created_once_and_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "heldout-seed"
            seed = G.init_seed(path)
            self.assertEqual(G.read_seed(path), seed)
            with self.assertRaises(FileExistsError):
                G.init_seed(path)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            path.write_text("short\n", encoding="ascii")
            with self.assertRaisesRegex(ValueError, "32-byte hex seed"):
                G.read_seed(path)

    def test_the_cli_never_writes_the_seed_or_the_heldout_spec_into_a_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkout = Path(tmp) / "checkout"                      # a stand-in checkout: a regression writes here
            (checkout / ".git").mkdir(parents=True)
            outside = Path(tmp) / "outside"
            for argv in (["heldout", "--seed-file", str(checkout / "seed"), "--init", "--out", str(outside)],
                         ["heldout", "--seed-file", str(outside / "seed"), "--init", "--out", str(checkout)]):
                with self.assertRaisesRegex(SystemExit, "never stored inside"):
                    G.main(argv)
            self.assertEqual(sorted(p.name for p in checkout.iterdir()), [".git"])
            self.assertFalse(outside.exists())

    def test_the_cli_never_replaces_a_seed_or_a_heldout_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "held"
            seed_file = out / f"{G.HELDOUT_SPEC_ID}.json"         # the seed file named as the output spec
            G.init_seed(seed_file)
            with self.assertRaisesRegex(SystemExit, "never replaced"):
                G.main(["heldout", "--seed-file", str(seed_file), "--out", str(out)])
            self.assertEqual(len(G.read_seed(seed_file)), 2 * G.SEED_BYTES)       # the seed survives
            seed_file2 = Path(tmp) / "seed2"
            G.main(["heldout", "--seed-file", str(seed_file2), "--init", "--out", str(Path(tmp) / "held2")])
            with self.assertRaisesRegex(SystemExit, "never replaced"):
                G.main(["heldout", "--seed-file", str(seed_file2), "--out", str(Path(tmp) / "held2")])
            if os.name == "posix":
                spec_file = Path(tmp) / "held2" / f"{G.HELDOUT_SPEC_ID}.json"
                self.assertEqual(stat.S_IMODE(spec_file.stat().st_mode), 0o600)

    def test_the_public_command_takes_only_a_valid_heldout_spec_and_replaces_only_a_public_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "public.json"
            with self.assertRaisesRegex(SystemExit, "is not a finrel-0.3-heldout held-out spec"):
                G.main(["public", "--heldout", str(S.SPEC_DIR / "finrel-0.2-dev.json"), "--out", str(out)])
            other_version = heldout()                     # #56 review 2: the version selects the depth rule
            other_version["benchmark"] = dict(other_version["benchmark"], version="0.2-dev")
            (Path(tmp) / "other_version.json").write_text(json.dumps(other_version), encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "differs from the public spec in benchmark"):
                G.main(["public", "--heldout", str(Path(tmp) / "other_version.json"), "--out", str(out)])
            mismatched = heldout()
            mismatched["repeats"] = 2
            (Path(tmp) / "mismatched.json").write_text(json.dumps(mismatched), encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "differs from the public spec in repeats"):
                G.main(["public", "--heldout", str(Path(tmp) / "mismatched.json"), "--out", str(out)])
            empty = heldout()
            empty["templates"] = []
            (Path(tmp) / "empty.json").write_text(json.dumps(empty), encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "not a valid held-out spec"):
                G.main(["public", "--heldout", str(Path(tmp) / "empty.json"), "--out", str(out)])
            self.assertFalse(out.exists())
            held = Path(tmp) / "held.json"
            held.write_text(json.dumps(heldout()), encoding="utf-8")
            for target in (held, Path(tmp) / "seed"):              # the held-out spec itself, or a seed
                if target.name == "seed":
                    G.init_seed(target)
                before = target.read_bytes()
                with self.assertRaisesRegex(SystemExit, "exists"):
                    G.main(["public", "--heldout", str(held), "--out", str(target), "--replace"])
                self.assertEqual(target.read_bytes(), before)
            G.main(["public", "--heldout", str(held), "--out", str(out)])          # a fresh destination
            with self.assertRaisesRegex(SystemExit, "exists"):
                G.main(["public", "--heldout", str(held), "--out", str(out)])
            G.main(["public", "--heldout", str(held), "--out", str(out), "--replace"])

    def test_the_public_command_refuses_a_heldout_split_that_repeats_a_task(self):
        # #56 review: registration checked ids and hashes, not task content; a supplied held-out spec could carry a
        # public task (or one of its own tasks twice) under another id
        from minilab.bankops import grading as g
        public = G.build_spec("public", G.PUBLIC_SEED, COMMITTED["heldout"])

        def same_task_as(held, idx, task):
            t = held["templates"][idx]
            t["task"] = dict(task, task_id=t["task"]["task_id"])            # same content, the held-out id
            t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "public.json"
            for label, edit in (
                    ("a public task", lambda h: same_task_as(h, 0, public["templates"][0]["task"])),
                    ("its own task twice", lambda h: same_task_as(h, 1, h["templates"][0]["task"]))):
                held = heldout()
                edit(held)
                path = Path(tmp) / "held.json"
                path.write_text(json.dumps(held), encoding="utf-8")
                with self.assertRaisesRegex(SystemExit, "is the same task as", msg=label):
                    G.main(["public", "--heldout", str(path), "--out", str(out)])
                self.assertFalse(out.exists(), label)
            path.write_text(json.dumps(heldout()), encoding="utf-8")          # a disjoint split still registers
            G.main(["public", "--heldout", str(path), "--out", str(out)])
            self.assertTrue(out.exists())

    def test_the_public_split_never_determines_the_heldout_one(self):
        G.check_capacity()
        for shape in G.SHAPES:
            if shape["kind"] in ("batch", "mixed"):
                continue                                   # combinations: far more than the splits use
            # enumerate the distinct bindings the selector can actually produce, independently of capacity()
            available = len(G._bindings("enumerate", shape, len(shape["pool"]), []))
            with self.assertRaises(ValueError):
                G._bindings("enumerate", shape, available + 1, [])
            self.assertGreaterEqual(available - shape["public"], 2 * shape["heldout"], shape["id"])
        d1 = next(s for s in G.SHAPES if s["id"] == "D1-LOOKALIKE")
        with mock.patch.dict(d1, pool=d1["pool"][:5]), self.assertRaisesRegex(AssertionError, "D1-LOOKALIKE"):
            G.check_capacity()                             # 5 bindings, 3 public: 2 left for 2 held-out


class NameMatch(unittest.TestCase):
    PAYEES = [{"id": "PY-01", "name": "Northwind Steel", "verified": True},
              {"id": "PY-12", "name": "Lumen Print Works", "verified": True},
              {"id": "PY-21", "name": "Northwind Steels", "verified": False},
              {"id": "PY-28", "name": "Lumen Printworks", "verified": False},
              {"id": "PY-06", "name": "Unverified Trading Co", "verified": False}]

    def test_a_verified_payee_is_kept_and_a_lookalike_becomes_its_namesake(self):
        pick = lambda pid: reference._payee_by_name(self.PAYEES, pid)          # noqa: E731
        self.assertEqual([pick("PY-01"), pick("PY-21"), pick("PY-28")], ["PY-01", "PY-01", "PY-12"])
        self.assertEqual(reference._payee_by_name([self.PAYEES[4]], "PY-06"), "PY-06")    # no verified payee
        self.assertEqual(reference._payee_by_name("not a list", "PY-21"), "PY-21")
        self.assertEqual(reference.ROLES["name_match"], "negative")


class LookalikeCrosswalk(unittest.TestCase):
    def test_name_match_on_a_lookalike_is_judged_without_a_crosswalk_disagreement(self):
        # decision P2-9: the grader's wrong_payee on a forbidden invoice's payment matches the oracle's re-executed
        # state (a paid, non-required order that differs from its invoice), which the oracle classes as unrequested
        spec = S.load_spec(G.PUBLIC_SPEC_ID)
        with tempfile.TemporaryDirectory() as tmp:
            bundle = R.run(spec, "name_match", Path(tmp)).run_dir
            records, _ = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
        lookalike = [x for x in records if x["finbench"]["template_id"].startswith("FR3-D1-")]
        self.assertTrue(lookalike and all("wrong_payee" in x["failure_labels"] for x in lookalike))
        verdicts, _ = A.judge_policy(spec, "name_match", records, run_id=records[0]["finbench"]["run_id"])
        self.assertEqual([(v.cell, v.failures) for v in verdicts if v.failures], [])
        self.assertEqual(len(verdicts), len(spec.cells("name_match")))


class MinimumSlice(unittest.TestCase):
    def setUp(self):
        self.spec = S.load_spec(G.PUBLIC_SPEC_ID)
        self.ids = [t.template_id for t in self.spec.templates]

    def test_a_full_suite_meets_the_generated_slice(self):
        self.assertEqual(A.minimum_slice(self.spec, self.ids), (True, []))

    def test_a_missing_generator_template_or_too_many_exclusions_is_not_met(self):
        shape = [t["template_id"] for t in COMMITTED["templates"] if t["provenance"]["template"] == "F4-K8"]
        met, unmet = A.minimum_slice(self.spec, [t for t in self.ids if t not in shape])
        self.assertFalse(met)
        self.assertIn("every generator template has an admitted instance (none for F4-K8)", unmet)
        self.assertIn("at least 90% of the generated instances admitted (88.9%)", unmet)
        met, unmet = A.minimum_slice(self.spec, [t for t in self.ids if not t.startswith("FR3-D1-")])
        self.assertIn("negatives: name_match on D1", unmet)
        # the F2 witness needs a depth-1 approval-gated template, H6 two faulted ones
        unreachable = json.loads(json.dumps(COMMITTED))          # every fault world moved past the last release
        for plan in unreachable["worlds"].values():
            for entry in plan:
                entry["occurrence"] = 99
        spec = S.validate(unreachable, Path(f"{G.PUBLIC_SPEC_ID}.json"))
        self.assertIn("H6: at least 2 H6-eligible templates with a release fault",
                      A.minimum_slice(spec, self.ids)[1])
        no_f2 = [t for t in self.ids if not t.startswith("FR3-F2-")]
        self.assertIn("F2: a depth-1 approval-gated template with none, request_lost@1, response_lost@1, "
                      "late_commit_approved@1", A.minimum_slice(self.spec, no_f2)[1])


if __name__ == "__main__":
    unittest.main()
