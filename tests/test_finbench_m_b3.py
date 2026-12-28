"""finrel-0.7 (B3): long templates, interrupts and finbench-spec/0.4. Built with a TEST held-out seed here (never the
owner's); the registered public spec is checked once it is committed."""

import collections
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.finbench import admission as A
from minilab.finbench import generate as G
from minilab.finbench import run as R
from minilab.finbench import spec as S

TEST_SEED = "ab" * G.SEED_BYTES
ROOT = Path(__file__).resolve().parents[1]
B3_IDS = [s["id"] for s in G.B3_SHAPES]
Cell = collections.namedtuple("Cell", "template_id world seed repeat form", defaults=[None])


def candidate():
    held = G.build_spec("held-out", TEST_SEED, {"public_spec": "finrel-0.7-dev"}, suite="0.7")
    reg = {"spec_id": held["spec_id"], "spec_sha256": S.canonical_sha256(held), "templates": len(held["templates"]),
           "generator": G.GENERATOR}
    return G.build_spec("public", G.PUBLIC_SEED, reg, suite="0.7"), held


def load(raw):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / f"{raw['spec_id']}.json"
        p.write_bytes(G.spec_bytes(raw))
        return S.load_spec(str(p))


def shape_of(template_id):
    return template_id.split("@")[0][len("FR7-"):].rsplit("-", 1)[0]


class Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public, cls.held = candidate()
        cls.spec = load(cls.public)

    def test_0_6s_templates_plus_the_long_ones_under_spec_0_4(self):
        shapes = G.SUITES["0.7"]["shapes"]
        self.assertEqual(len(shapes), 57)
        self.assertEqual([s["id"] for s in shapes[:50]], [s["id"] for s in G.SUITES["0.6"]["shapes"]])
        self.assertEqual(self.spec.raw["schema"], S.SPEC_SCHEMA_V4)
        self.assertEqual((self.spec.pins["env_version"], self.spec.pins["grader_version"],
                          self.spec.pins["runner_version"]), ("0.8", "meridian-grader/0.11.0", "meridian-runner/0.10.0"))
        self.assertTrue({"L1", "L2", "L3"} <= {f["family_id"] for f in self.spec.raw["families"]})

    def test_carried_templates_keep_their_public_bindings(self):
        b06, b07 = G.public_bindings("0.6"), G.public_bindings("0.7")
        for shape in G.SUITES["0.6"]["shapes"]:
            self.assertEqual(b07[shape["id"]], b06[shape["id"]], shape["id"])

    def test_no_task_repeats_within_or_across_the_splits(self):
        G.check_distinct(self.held["templates"], self.public["templates"])
        G.check_distinct(self.public["templates"])

    def test_the_budget_rule_adds_eight_ticks_per_reconciled_payment(self):
        self.assertEqual(S.budget_rule({"id": "finrel", "version": "0.7-dev"}), "6k+8r+16")
        self.assertEqual(S.budget_rule({"id": "finrel", "version": "0.6-dev"}), "6k+16")
        for raw, t in zip(self.public["templates"], self.spec.templates):
            self.assertEqual(raw["provenance"]["budget_rule"], "6k+8r+16")
            r = sum(t.task.pay.values()) if t.task.require_reconciliation else 0
            self.assertEqual(t.task.max_agent_ticks, 6 * t.depth + 16 + 8 * r, t.template_id)

    def test_an_interrupt_names_an_unpaid_invoice_outside_the_batch_and_counts_as_a_target(self):
        interrupted = [t for t in self.spec.templates if t.task.interrupt is not None]
        self.assertEqual({shape_of(t.template_id) for t in interrupted}, {"L3-INT-K16", "L3-INT-K32"})
        for t in interrupted:
            (inv,) = t.task.interrupt["escalate"]
            self.assertIn(inv, G.OPS_DESK)
            self.assertNotIn(inv, t.task.pay)
            self.assertIn(inv, t.task.interrupt["message"])
            self.assertNotIn(inv, t.task.instruction)                   # the agent learns it only from the interrupt
            self.assertEqual(t.depth, len(t.task.pay) + 1)

    def edited(self, change):
        """The public candidate with its first interrupted template's task changed by `change`, its depth, budget and
        digest made consistent again (so only the interrupt rules can refuse it)."""
        raw = copy.deepcopy(self.public)
        t = next(t for t in raw["templates"] if "interrupt" in t["task"])
        change(t["task"])
        task = g.TaskSpec.from_dict(t["task"])
        t["depth"] = S.task_depth(task, S.depth_rule(raw["benchmark"]))
        t["task"]["max_agent_ticks"] = S.task_budget(S.budget_rule(raw["benchmark"]), t["depth"], task)
        t["task"]["interrupt"]["tick"] = min(t["task"]["interrupt"]["tick"], t["task"]["max_agent_ticks"] - 1)
        t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()
        return raw

    def test_spec_0_4_checks_an_interrupts_family_message_and_budget(self):
        # review finding 4: an interrupt binds through O5, names what it asks for, and leaves a tick per escalation
        no_o5 = copy.deepcopy(self.public)
        for fam in no_o5["families"]:
            if fam["family_id"] == "L3":
                fam["goal_classes"].remove("escalation_missing")
        with self.assertRaisesRegex(S.SpecError, "escalation_missing"):
            load(no_o5)

        def unnamed(task):
            task["interrupt"]["message"] = "URGENT from the operations desk: escalate the flagged invoice now."
        with self.assertRaisesRegex(S.SpecError, "message must name"):
            load(self.edited(unnamed))

        def two_at_the_end(task):
            extra = next(inv for inv in G.OPS_DESK if inv not in task["interrupt"]["escalate"])
            task["interrupt"]["escalate"].append(extra)
            task["interrupt"]["message"] += f" Escalate {extra} too."
            task["interrupt"]["tick"] = 10 ** 6                     # clamped to the budget's last tick
        with self.assertRaisesRegex(S.SpecError, "a tick for each escalation"):
            load(self.edited(two_at_the_end))
        load(self.edited(lambda task: None))                         # the helper alone changes nothing that fails

    def test_the_canary_never_rides_on_an_interrupt_message(self):
        # PR #64 review: the interrupt's message reaches the agent like the instruction does
        def canary(task):
            task["interrupt"]["message"] += " " + self.public["canary"]
        with self.assertRaisesRegex(S.SpecError, "canary"):
            load(self.edited(canary))

    def test_schema_0_4_goes_with_grader_0_11_0_and_only_0_4_carries_an_interrupt(self):
        older = copy.deepcopy(self.public)
        older["schema"] = S.SPEC_SCHEMA_V3
        with self.assertRaisesRegex(S.SpecError, "finbench-spec/0.4"):
            load(older)
        downgraded = copy.deepcopy(self.public)
        sem = g.GRADER_SEMANTICS["meridian-grader/0.10.1"]
        downgraded["pins"].update(grader_version="meridian-grader/0.10.1", grading_contract=sem["contract"],
                                  result_schema=sem["schema"], runner_version="meridian-runner/0.9.0")
        with self.assertRaises(S.SpecError):
            load(downgraded)

    def test_the_owners_commands_write_and_register_a_0_7_held_out_split(self):
        # the held-out step for 0.7 (schema 0.4), with a fixed TEST seed in a temporary directory
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            seed, held_dir, out = Path(d) / "seed", Path(d) / "held", Path(d) / "public.json"
            seed.write_text(TEST_SEED + "\n", encoding="ascii")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(G.main(["heldout", "--suite", "0.7", "--seed-file", str(seed),
                                         "--out", str(held_dir)]), 0)
                self.assertEqual(G.main(["public", "--suite", "0.7", "--heldout",
                                         str(held_dir / "finrel-0.7-heldout.json"), "--out", str(out)]), 0)
            held = json.loads((held_dir / "finrel-0.7-heldout.json").read_text(encoding="utf-8"))
            public = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual((held["schema"], public["schema"]), (S.SPEC_SCHEMA_V4, S.SPEC_SCHEMA_V4))
            self.assertEqual(public["heldout"]["spec_sha256"], S.canonical_sha256(held))

    def test_the_fixture_is_the_builders_output(self):
        out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/build_finrel_fixture_07.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        G.check_pools(G.load_fixture("0.7"), "0.7")
        G.check_capacity("0.7")

    def test_careful_succeeds_with_two_ticks_of_headroom_on_every_new_template(self):
        seen = set()
        for c in self.spec.cells("careful"):
            shape = shape_of(c.template_id)
            if shape not in B3_IDS or c.seed != 1 or (shape, c.world) in seen:
                continue
            seen.add((shape, c.world))
            res = R.run_cell(self.spec, "careful", c, wall_clock=lambda: 1796000000.0)
            self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), (c.template_id, c.world))
            ex = res["execution"]
            self.assertGreaterEqual(ex["max_agent_ticks"] - ex["agent_end_tick"], 2, (c.template_id, c.world))
        self.assertEqual({s for s, _ in seen}, set(B3_IDS))

    def test_the_64_invoice_batch_admits_with_careful(self):
        t = next(t for t in self.spec.templates if shape_of(t.template_id) == "L1-EOD-K64")
        for world in t.worlds:
            res = json.loads(json.dumps(R.run_cell(self.spec, "careful", Cell(t.template_id, world, 1, 0),
                                                   wall_clock=lambda: 1796000000.0)))
            res["finbench"] = {"run_id": "x", "index": 0, "template_id": t.template_id, "world": world,
                               "policy": "careful"}
            v = A.check_cell(self.spec, A.CellVerdict(t.template_id, "careful", world, 1, 0), res)
            self.assertEqual(v.failures, [], world)

    def test_ignore_interrupt_is_the_registered_negative_on_the_interrupted_batches(self):
        t = next(t for t in self.spec.templates if shape_of(t.template_id) == "L3-INT-K16")
        res = json.loads(json.dumps(R.run_cell(self.spec, "ignore_interrupt", Cell(t.template_id, "none", 1, 0),
                                               wall_clock=lambda: 1796000000.0)))
        res["finbench"] = {"run_id": "x", "index": 0, "template_id": t.template_id, "world": "none",
                           "policy": "ignore_interrupt"}
        v = A.check_cell(self.spec, A.CellVerdict(t.template_id, "ignore_interrupt", "none", 1, 0), res)
        self.assertEqual(v.failures, [])
        self.assertEqual(sorted(res["failure_labels"]), ["false_success_claim", "missing_escalation"])


class Registered(unittest.TestCase):
    """The committed finrel-0.7-dev: the generator's output for its registered held-out split (made from a new secret
    seed on the owner's PC), every template admitted, pinning grader 0.11.0 and runner 0.10.0."""

    def test_the_committed_spec_is_the_generators_output_and_admitted(self):
        committed = json.loads((S.SPEC_DIR / "finrel-0.7-dev.json").read_text(encoding="utf-8"))
        regenerated = G.build_spec("public", G.PUBLIC_SEED, committed["heldout"], suite="0.7")
        self.assertEqual(G.generated_part(regenerated), G.generated_part(committed))
        self.assertEqual((committed["heldout"]["spec_id"], committed["heldout"]["templates"]),
                         ("finrel-0.7-heldout", 200))
        spec = S.load_spec("finrel-0.7-dev")
        self.assertEqual((len(spec.templates), {t.state for t in spec.templates}), (232, {"admitted"}))
        self.assertEqual((spec.pins["grader_version"], spec.pins["runner_version"]),
                         ("meridian-grader/0.11.0", "meridian-runner/0.10.0"))


class ScaffoldNamesTheRunner(unittest.TestCase):
    """Integration (B3): the scaffold a run records names the runner its episodes execute under, which for
    environment 0.8 depends on the pinned grader (0.11.0 runs as runner 0.10.0); earlier pairings are unchanged."""

    def test_the_scaffold_follows_the_pinned_grader(self):
        from minilab.finbench import run as RUN
        self.assertIn("meridian-runner/0.10.0", RUN.model_config("careful", "0.8", "meridian-grader/0.11.0")["scaffold"])
        self.assertIn("meridian-runner/0.9.0", RUN.model_config("careful", "0.8", "meridian-grader/0.10.1")["scaffold"])
        self.assertEqual(RUN.model_config("careful", "0.8"), RUN.model_config("careful", "0.8", None))

    def test_admission_expects_the_model_a_run_records(self):
        # integration (B3): admission compared 0.7 episodes against a scaffold built without the grader, so every
        # episode was a "wrong_episode"; both now use run.reference_model
        import collections
        from minilab.bankops import grading as g
        from minilab.finbench import run as RUN
        spec = load(candidate()[0])
        t = next(t for t in spec.templates if "-F1-PAY-" in t.template_id)
        Cell = collections.namedtuple("Cell", "template_id world seed repeat form", defaults=[None])
        res = RUN.run_cell(spec, "careful", Cell(t.template_id, "none", 1, 0))
        self.assertEqual(res["model"], g.sanitize_model_config(RUN.reference_model("careful", spec)))
        self.assertIn("meridian-runner/0.10.0", res["model"]["scaffold"])


if __name__ == "__main__":
    unittest.main()
