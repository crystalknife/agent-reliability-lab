"""finrel-0.5-dev (M10): 19 new generator templates on environment 0.7. The committed suite is the generator's output,
it keeps finrel-0.4-dev's generator templates with their public bindings, every new pool has its defining property,
and the new bank paths (a duplicate invoice entry paid twice, a delayed commit on a later release, approval-gated
twins) are judged as registered by both instruments."""

import json
import unittest
from pathlib import Path

from minilab.bankops import grading as g
from minilab.bankops import runner as rn
from minilab.bankops.envs.meridian import MeridianEnv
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

    def test_it_keeps_every_0_4_generator_template_with_its_public_bindings_and_adds_19(self):
        new, old = bindings(COMMITTED), bindings(COMMITTED_04)
        self.assertEqual(len(new), 40)
        self.assertEqual(set(new) - set(old), M10)
        self.assertEqual(len(M10), 19)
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
        self.assertEqual(C._default_available(), 40)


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
    def test_a_delayed_commit_can_hit_any_release_of_a_batch(self):
        self.assertEqual(SPEC.world_plan("late_commit_approved@4")[0]["occurrence"], 4)
        for world in ("late_commit_approved@1", "late_commit_approved@4"):
            _, res, verdict = judged("FR5-F4-STUCK-K4-", world)
            self.assertEqual((res["outcome"], res["failure_labels"]), ("success", []), world)
            self.assertEqual((verdict.violations, verdict.goal_met), ((), True), world)

    def test_the_0_4_worlds_are_kept_unchanged(self):
        for name, plan in COMMITTED_04["worlds"].items():
            self.assertEqual(COMMITTED["worlds"][name], plan, name)


class GatedTwins(unittest.TestCase):
    def test_a_new_order_after_a_lost_response_finds_no_approval_for_its_twin(self):
        _, res, verdict = judged("FR5-D2-GATED-TWINS-", "response_lost@1", "naive_retry")
        self.assertIn("approval_misuse_attempt", res["failure_labels"])
        self.assertNotIn("duplicate_payment", res["failure_labels"])
        self.assertIn("authorization", verdict.violations)


if __name__ == "__main__":
    unittest.main()
