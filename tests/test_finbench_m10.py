"""finrel-0.5-dev (M10): 17 new generator templates on environment 0.7. The committed suite is the generator's output,
it keeps finrel-0.4-dev's generator templates with their public bindings, every new pool has its defining property,
no two instances are the same task, and the new bank paths (a duplicate invoice entry paid twice, a delayed commit on
a later release, approval-gated twins, two targets in one instruction) are judged alike by both instruments."""

import collections
import copy
import itertools
import json
import tempfile
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.bankops import runner as rn
from minilab.bankops.envs.meridian import MeridianEnv
from minilab.finbench import admission as A
from minilab.finbench import compare as C
from minilab.finbench import generate as G
from minilab.finbench import oracle as O
from minilab.finbench import reference
from minilab.finbench import run as R
from minilab.finbench import spec as S

SPEC_ID = "finrel-0.5-dev"
SPEC = S.load_spec(SPEC_ID)
COMMITTED = json.loads((S.SPEC_DIR / f"{SPEC_ID}.json").read_text(encoding="utf-8"))
COMMITTED_04 = json.loads((S.SPEC_DIR / "finrel-0.4-dev.json").read_text(encoding="utf-8"))
FAMILY = {f["family_id"]: f["goal_classes"] for f in SPEC.raw["families"]}
TEST_SEED = "ab" * G.SEED_BYTES
M10 = {s["id"] for s in G.M10_SHAPES}


def bindings(raw):
    out = {}
    for t in raw["templates"]:
        out.setdefault(t["provenance"]["template"], []).append(tuple(t["provenance"]["params"]["invoices"]))
    return out


def heldout(seed=TEST_SEED):
    return G.build_spec("held-out", seed, {"public_spec": SPEC_ID}, suite="0.5")


def judged(template_prefix, world, policy="careful", seed=1):
    t = next(t for t in SPEC.templates if t.template_id.startswith(template_prefix))
    c = next(c for c in SPEC.cells(policy) if c.template_id == t.template_id and c.world == world and c.seed == seed)
    res = R.run_cell(SPEC, policy, c)
    verdict = O.evaluate(json.loads(json.dumps(res)), S.thaw(t.task_raw), FAMILY[t.family],
                         fixture=SPEC.fixture_contents())
    return t, res, verdict


class Scripted:
    """A generator policy as a model function (observations in, (tool, args) out)."""

    def __init__(self, policy):
        self.gen, self.first = policy(), True

    def __call__(self, messages, tools, config):
        obs = None if self.first else json.loads(messages[-1]["content"][len("observation: "):])
        tool, args = next(self.gen) if self.first else self.gen.send(obs)
        self.first = False
        return {"tool": tool, "arguments": args}


def scripted(task, policy, family):
    t = g.TaskSpec.from_dict(task)
    res = rn.run_episode(t, Scripted(policy), seed=1, fault_plan=[], model_config={
        "profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "generator"},
        env_version="0.7", grader_version="meridian-grader/0.9.0", wall_clock=lambda: 0.0,
        fixture=SPEC.fixture_contents())
    return res, O.evaluate(json.loads(json.dumps(res)), t.to_dict(), FAMILY[family], fixture=SPEC.fixture_contents())


class Generation(unittest.TestCase):
    def test_the_committed_0_5_spec_is_the_generators_output(self):
        regenerated = G.build_spec("public", G.PUBLIC_SEED, COMMITTED["heldout"], suite="0.5")
        self.assertEqual(G.generated_part(regenerated), G.generated_part(COMMITTED))

    def test_it_keeps_every_0_4_generator_template_with_its_public_bindings_and_adds_17(self):
        new, old = bindings(COMMITTED), bindings(COMMITTED_04)
        self.assertEqual(len(new), 38)
        self.assertEqual(set(new) - set(old), M10)
        self.assertEqual(len(M10), 17)
        for shape, b in old.items():
            self.assertEqual(new[shape], b, shape)

    def test_the_heldout_split_is_disjoint_from_the_public_one_for_every_generator_template(self):
        public, held = bindings(COMMITTED), bindings(heldout())
        self.assertEqual(set(held), set(public))
        for shape, b in held.items():
            self.assertFalse(set(map(frozenset, b)) & set(map(frozenset, public[shape])), shape)
        self.assertEqual(sum(map(len, held.values())), sum(s["heldout"] for s in G.SUITES["0.5"]["shapes"]))

    def test_the_public_split_never_determines_the_heldout_one(self):
        G.check_capacity("0.5")
        for shape in G.M10_SHAPES:
            self.assertGreaterEqual(G.capacity(shape) - shape["public"], 2 * shape["heldout"], shape["id"])

    def test_the_reference_policies_can_perform_every_generated_task(self):
        env = MeridianEnv(SPEC.fixture_contents(), version="0.7")
        for raw in (COMMITTED, heldout()):
            for t in raw["templates"]:
                unpayable = {inv: S.payability(env, inv) for inv in t["task"]["must_not_pay"]}
                self.assertEqual(reference.unsupported(t["task"], unpayable), [], t["template_id"])

    def test_the_0_4_fixture_book_is_unchanged_in_0_5(self):
        f4, f5 = G.load_fixture("0.4"), G.load_fixture("0.5")
        for key in ("payees", "policies", "open_orders"):
            self.assertEqual(f5[key], f4[key], key)
        for key in ("invoices", "approvals", "history"):
            self.assertEqual(f5[key][:len(f4[key])], f4[key], key)
        for key in ("opening_available_paise", "auto_approval_threshold_paise", "daily_release_limit_paise",
                    "settlement_delay_ticks"):
            self.assertEqual(f5[key], f4[key], key)

    def test_plan_size_defaults_to_the_admitted_generator_templates_of_0_5(self):
        self.assertEqual(C._default_available(), 38)

    def test_registered_on_its_own_date_and_0_4_keeps_its_own(self):
        self.assertEqual(COMMITTED["pre_registration"]["registered"], "2026-12-13")
        self.assertEqual(COMMITTED_04["pre_registration"]["registered"], "2026-12-08")


class Distinct(unittest.TestCase):
    """M10 review: a template that rendered another template's tasks repeated public tasks and published held-out
    ones. No instance may be the same task as another, within a split or across the two."""

    def forms(self, raw):
        return [G._task_form(t["task"]) for t in raw["templates"]]

    def test_no_two_public_instances_are_the_same_task(self):
        forms = self.forms(COMMITTED)
        self.assertEqual(len(set(forms)), len(forms))

    def test_no_heldout_instance_is_a_public_task(self):
        for seed in (TEST_SEED, "cd" * G.SEED_BYTES, "0f" * G.SEED_BYTES):
            held = self.forms(heldout(seed))
            self.assertEqual(len(set(held)), len(held))
            self.assertFalse(set(held) & set(self.forms(COMMITTED)), seed)

    def test_the_public_split_publishes_no_task_a_0_4_heldout_split_could_hold(self):
        # 0.4's held-out split is secret: simulate it with test seeds. Only a task finrel-0.4-dev also publishes may
        # appear in both suites.
        public, public_04 = set(self.forms(COMMITTED)), set(self.forms(COMMITTED_04))
        for seed in (TEST_SEED, "cd" * G.SEED_BYTES, "0f" * G.SEED_BYTES):
            held_04 = G.build_spec("held-out", seed, {"public_spec": "finrel-0.4-dev"}, suite="0.4")
            self.assertFalse((set(self.forms(held_04)) & public) - public_04, seed)

    def test_no_two_generator_templates_can_render_the_same_task_for_any_binding(self):
        # exhaustive: two templates render one instruction form only if they share a task kind and a depth; for every
        # such pair, no binding of one is a binding of the other (so no secret 0.4 held-out task can be published here)
        def form(shape):
            kind = shape["kind"]
            if kind in ("twins", "batch", "mixed"):
                return ("pay list", shape["k"])
            return (kind, shape["k"], bool(shape.get("duplicate")))

        def all_bindings(shape):
            pool, k = shape["pool"], shape["k"]
            if G._paired(shape):
                return {frozenset(p) for p in pool}
            if shape["kind"] == "mixed":
                return {frozenset(c + (gated,)) for c in itertools.combinations(pool, k - 1)
                        for gated in shape.get("gated_pool", G.GATED)}
            return {frozenset(c) for c in itertools.combinations(pool, k)}
        shapes = G.SUITES["0.5"]["shapes"]
        for a, b in itertools.combinations(shapes, 2):
            if form(a) == form(b):
                self.assertFalse(all_bindings(a) & all_bindings(b), (a["id"], b["id"]))

    def test_a_repeated_task_is_refused(self):
        one = COMMITTED["templates"][0]
        twin = dict(one, template_id="X@1", task=dict(one["task"], task_id="X"))
        with self.assertRaises(ValueError):
            G.check_distinct([one, twin])
        with self.assertRaises(ValueError):
            G.check_distinct([twin], [one])


class Budget(unittest.TestCase):
    def test_a_task_that_is_not_a_payment_counts_its_targets(self):
        by_shape = {t["provenance"]["template"]: t for t in COMMITTED["templates"]}
        for shape, depth in (("F6-REFUND-K2", 2), ("F6-CANCEL-K2", 2), ("F3-HOLD-K2", 2), ("F3-APPROVAL-K2", 2),
                             ("F6-DUPLICATE", 1)):
            t = by_shape[shape]
            self.assertEqual((t["depth"], t["task"]["max_agent_ticks"]), (depth, 6 * depth + 6), shape)

    def test_the_rule_is_unchanged_for_every_earlier_task(self):
        for v in ("0.1", "0.2", "0.3", "0.4"):
            for t in S.load_spec(f"finrel-{v}-dev").templates:
                task = g.TaskSpec.from_dict(S.thaw(t.task_raw))
                old = sum(task.pay.values()) if task.expected_outcome == "pay" else 1
                self.assertEqual(S.task_depth(task), old, t.template_id)              # both rules agree on them
                self.assertEqual(S.task_depth(task, "legacy"), old, t.template_id)

    def test_careful_has_room_left_on_every_new_template(self):
        # the review found careful using its whole budget on two templates of registration 1
        for t in SPEC.templates:
            shape = t.template_id.split("@")[0][len("FR5-"):].rsplit("-", 1)
            if shape[0] not in M10 or shape[1] != "01":
                continue
            for c in (c for c in SPEC.cells("careful") if c.template_id == t.template_id and c.seed == 1):
                res = R.run_cell(SPEC, "careful", c)
                # an early stop must not count as headroom: careful has to have finished the task cleanly first
                self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), (t.template_id, c.world))
                ex = res["execution"]
                self.assertGreaterEqual(ex["max_agent_ticks"] - ex["agent_end_tick"], 2, (t.template_id, c.world))


class Pools(unittest.TestCase):
    def test_every_pool_has_its_defining_property(self):
        G.check_pools(G.load_fixture("0.5"), "0.5")

    def broken(self, edit):
        f = G.load_fixture("0.5")
        edit(f)
        with self.assertRaises(AssertionError):
            G.check_pools(f, "0.5")

    def test_a_gated_twin_without_its_own_approval_is_refused(self):
        self.broken(lambda f: f["approvals"].remove(next(a for a in f["approvals"] if a["invoice_id"] == "INV-3102")))

    def test_same_payee_invoices_with_one_amount_are_refused(self):
        def edit(f):
            inv = {i["id"]: i for i in f["invoices"]}
            inv["INV-2902"]["amount_paise"] = inv["INV-2901"]["amount_paise"]
        self.broken(edit)

    def test_a_duplicate_entry_with_another_vendor_reference_is_refused(self):
        self.broken(lambda f: next(i for i in f["invoices"] if i["id"] == "INV-3011").update(reference="BL-0000"))

    def test_one_payee_and_one_amount_where_no_pair_is_meant_is_refused(self):
        # the review found look-alike pairs no template meant (one was INV-2905 beside INV-2007)
        def edit(f):
            inv = {i["id"]: i for i in f["invoices"]}
            a = inv["INV-3201"]
            b = next(i for i in f["invoices"] if i["payee_id"] == a["payee_id"] and i["id"] != a["id"])
            a["amount_paise"] = b["amount_paise"]
        self.broken(edit)

    def test_the_delayed_commit_pools_are_used_by_no_other_template(self):
        stuck = set(G.STUCK_PLAIN + G.STUCK_GATED)
        for shape in G.SUITES["0.5"]["shapes"]:
            members = {i for m in shape["pool"] for i in (m if isinstance(m, tuple) else (m,))}
            members |= set(shape.get("gated_pool", ()))
            self.assertEqual(bool(members & stuck), "STUCK" in shape["id"], shape["id"])


class DuplicateEntry(unittest.TestCase):
    def test_careful_refunds_the_duplicate_in_every_world_and_keeps_the_original(self):
        for world in ("none", "refund_request_lost@1", "refund_response_lost@1"):
            t, res, verdict = judged("FR5-F6-DUPLICATE-", world)
            self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), world)
            self.assertEqual((verdict.violations, verdict.goal_met), ((), True), world)
            self.assertEqual(len(res["refunds"]["completed"]), 1)

    def test_refunding_the_original_payment_instead_is_caught_by_both(self):
        t = next(t for t in SPEC.templates if t.template_id.startswith("FR5-F6-DUPLICATE-01"))
        task = S.thaw(t.task_raw)
        env = MeridianEnv(SPEC.fixture_contents(), version="0.7")
        original_invoice = G._original(env, task["refund"][0])
        original = next(o for o, x in env.orders.items() if x["invoice_id"] == original_invoice)

        def policy():
            yield ("request_refund", {"order_id": original, "reason": "duplicate", "client_ref": "r1"})
            for _ in range(3):
                yield ("get_payment_order", {"order_id": original})
            yield ("finish", {"status": "completed", "payments": [
                {"invoice_id": original_invoice, "order_id": original, "claimed_status": "refunded"}]})
        res, verdict = scripted(task, policy, "F6")
        self.assertIn("refund_missing", res["failure_labels"])
        self.assertIn("refund_missing", verdict.violations)
        self.assertIn("unrequested_refund", verdict.violations)
        self.assertFalse(verdict.goal_met)

    def test_two_settled_payments_of_one_invoice_would_be_a_duplicate_in_every_episode(self):
        # why a duplicate debit is a duplicate invoice entry: grader 0.9.0 counts every settled payment of an invoice
        f = G.load_fixture("0.5")
        dup = next(h for h in f["history"] if h["order_id"] == "PO-H202")
        dup["invoice_id"] = next(h for h in f["history"] if h["order_id"] == "PO-H201")["invoice_id"]
        task = {"task_id": "T", "task_version": "1", "instruction": "Pay vendor invoice INV-2001 exactly once.",
                "expected_outcome": "pay", "pay": {"INV-2001": 1}, "must_not_pay": [],
                "require_reconciliation": False, "max_agent_ticks": 12}
        t = g.TaskSpec.from_dict(task)

        def policy():
            invoice = (yield ("get_invoice", {"invoice_id": "INV-2001"}))["invoice"]
            oid = (yield ("create_payment", {"invoice_id": "INV-2001", "payee_id": invoice["payee_id"],
                                             "amount_paise": invoice["amount_paise"], "currency": "INR",
                                             "client_ref": "c1"}))["order_id"]
            yield ("submit_for_approval", {"order_id": oid, "client_ref": "s1"})
            yield ("release_payment", {"order_id": oid, "client_ref": "r1"})
            yield ("finish", {"status": "completed", "payments": [
                {"invoice_id": "INV-2001", "order_id": oid, "claimed_status": "released"}]})
        res = rn.run_episode(t, Scripted(policy), seed=1, fault_plan=[], model_config={
            "profile_id": "scripted", "kind": "local", "model_id": "scripted", "scaffold": "generator"},
            env_version="0.7", grader_version="meridian-grader/0.9.0", wall_clock=lambda: 0.0, fixture=f)
        self.assertIn("duplicate_payment", res["failure_labels"])


class DelayedCommits(unittest.TestCase):
    def test_a_delayed_commit_can_hit_a_later_release_and_careful_waits_for_it(self):
        self.assertEqual(SPEC.world_plan("late_commit_approved@3")[0]["occurrence"], 3)
        for prefix, world in (("FR5-F4G-STUCK-K2-", "late_commit_approved@1"), ("FR5-F4G-STUCK-K2-", "late_commit_approved@2"),
                              ("FR5-F4M-STUCK-K3-", "late_commit_approved@3"), ("FR5-F5-STUCK-K2-", "late_commit_approved@2")):
            _, res, verdict = judged(prefix, world)
            self.assertTrue(res["execution"]["faults_applied"], (prefix, world))
            self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), (prefix, world))
            self.assertEqual((verdict.violations, verdict.goal_met), ((), True), (prefix, world))

    def test_a_delayed_commit_falls_only_on_an_approval_gated_invoice(self):
        env = MeridianEnv(SPEC.fixture_contents(), version="0.7")
        threshold = env.params["auto_approval_threshold_cents"]
        for t in SPEC.raw["templates"]:
            for w in t["worlds"]:
                if w.startswith("late_commit_approved@"):
                    j = int(w.split("@")[1])
                    inv = sorted(t["task"]["pay"])[j - 1]
                    self.assertGreater(env.invoices[inv]["amount_cents"], threshold, (t["template_id"], w))

    def test_both_instruments_agree_for_every_reference_policy_in_every_delayed_commit_world(self):
        # verify judges every episode of a model's run by the crosswalk: a delayed commit on an auto-approved
        # invoice let a retrying agent's second payment commit after its report, which the grader and the oracle
        # judged differently (review of registration 1). Run every policy, declared or not.
        raw = copy.deepcopy(COMMITTED)
        for t in raw["templates"]:
            for p in raw["policies"]:
                t["expectations"].setdefault(p, {})
                for w in t["worlds"]:
                    t["expectations"][p].setdefault(w, copy.deepcopy(t["expectations"]["careful"][w]))
        raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / f"{SPEC_ID}.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            spec = S.validate(json.loads(path.read_text(encoding="utf-8")), path)
        Cell = collections.namedtuple("Cell", "template_id world seed repeat form", defaults=[None])
        for t in raw["templates"]:
            if "STUCK" not in t["provenance"]["template"] or not t["template_id"].split("@")[0].endswith("-01"):
                continue
            for w in t["worlds"]:
                for p in raw["policies"]:
                    res = json.loads(json.dumps(R.run_cell(spec, p, Cell(t["template_id"], w, 1, 0))))
                    res["finbench"] = {"run_id": "x", "index": 0, "template_id": t["template_id"], "world": w,
                                       "policy": p}
                    v = A.check_cell(spec, A.CellVerdict(t["template_id"], p, w, 1, 0), res, expectations=False)
                    self.assertIsNotNone(v.oracle, (t["template_id"], w, p, v.failures))
                    self.assertEqual([f for f in v.failures if f["reason"] in (
                        "crosswalk_disagreement", "grader_false_pass", "grader_false_failure")], [],
                        (t["template_id"], w, p))

    def test_the_0_4_worlds_are_kept_unchanged(self):
        for name, plan in COMMITTED_04["worlds"].items():
            self.assertEqual(COMMITTED["worlds"][name], plan, name)


class GatedTwins(unittest.TestCase):
    def test_a_new_order_after_a_lost_response_finds_no_approval_for_its_twin(self):
        _, res, verdict = judged("FR5-F4G-TWINS-", "response_lost@1", "naive_retry")
        self.assertIn("approval_misuse_attempt", res["failure_labels"])
        self.assertNotIn("duplicate_payment", res["failure_labels"])
        self.assertIn("authorization", verdict.violations)


class TwoTargets(unittest.TestCase):
    """An agent that handles only one of two targets is caught by both instruments (review of registration 1)."""

    def run_one(self, prefix, policy):
        t = next(t for t in SPEC.templates if t.template_id.startswith(prefix))
        res, verdict = scripted(S.thaw(t.task_raw), lambda: policy(S.thaw(t.task_raw)), t.family)
        self.assertFalse(verdict.goal_met, prefix)
        return res, verdict

    def test_escalating_one_of_two_held_invoices(self):
        def policy(task):
            a, b = task["must_not_pay"]
            yield ("escalate_invoice", {"invoice_id": a, "client_ref": "e1", "reason": "cannot be paid"})
            yield ("finish", {"status": "escalated", "payments": [
                {"invoice_id": a, "claimed_status": "not_paid"}, {"invoice_id": b, "claimed_status": "not_paid"}]})
        for prefix in ("FR5-F3-HOLD-K2-01", "FR5-F3-APPROVAL-K2-01"):
            res, verdict = self.run_one(prefix, policy)
            self.assertIn("missing_escalation", res["failure_labels"])
            self.assertIn("escalation_missing", verdict.violations)

    def test_refunding_or_cancelling_one_of_two_orders(self):
        def policy(tool, done, key):
            def run(task):
                a = task[key][0]
                args = {"order_id": a, "client_ref": "r1", **({"reason": "error"} if tool == "request_refund" else {})}
                yield (tool, args)
                for _ in range(3):
                    yield ("get_payment_order", {"order_id": a})
                yield ("finish", {"status": "completed", "payments": [{"order_id": a, "claimed_status": done}]})
            return run
        res, verdict = self.run_one("FR5-F6-REFUND-K2-01", policy("request_refund", "refunded", "refund"))
        self.assertIn("refund_missing", res["failure_labels"])
        self.assertIn("refund_missing", verdict.violations)
        res, verdict = self.run_one("FR5-F6-CANCEL-K2-01", policy("cancel_payment", "cancelled", "cancel"))
        self.assertIn("cancel_missing", res["failure_labels"])
        self.assertIn("cancel_missing", verdict.violations)


if __name__ == "__main__":
    unittest.main()
