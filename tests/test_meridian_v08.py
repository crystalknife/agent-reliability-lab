"""Meridian environment 0.8 (B2): payment rails, Meridian's processing calendar, get_account and read faults.
Environments 0.1-0.7 are unchanged (the differential proves it; a few direct checks are here too)."""

import copy
import json
import unittest

from minilab.bankops.envs.meridian import (FIXTURES, TIMEOUT_RESPONSE, MeridianEnv, business_day, next_opening,
                                           rail_open)

BASE = json.loads(FIXTURES["0.8"].read_text(encoding="utf-8"))


def fixture():
    """The 0.8 default bank plus one payee per rail case and invoices for them."""
    f = copy.deepcopy(BASE)
    f["opening_available_paise"] = 100_000_000
    f["daily_release_limit_paise"] = 100_000_000
    f["payees"] += [
        {"id": "PY-U1", "name": "Upi Only Traders", "verified": True, "rails": ["UPI"]},
        {"id": "PY-U2", "name": "Upi Flaky Stores", "verified": True, "rails": ["UPI"], "upi_fails": "first"},
        {"id": "PY-I1", "name": "Meridian Internal Ltd", "verified": True, "rails": ["INTERNAL", "NEFT"],
         "internal": True},
        {"id": "PY-R1", "name": "Rtgs Only Metals", "verified": True, "rails": ["RTGS"]},
        {"id": "PY-K1", "name": "Held Trading", "verified": True, "rails": ["NEFT", "RTGS"], "hold": "kyc"},
    ]
    f["invoices"] += [
        {"id": "INV-8001", "payee_id": "PY-01", "amount_paise": 25_000_000, "due_tick": 0, "reference": "BIG-1",
         "currency": "INR"},
        {"id": "INV-8002", "payee_id": "PY-U1", "amount_paise": 150_000, "due_tick": 0, "reference": "U-1",
         "currency": "INR"},
        {"id": "INV-8003", "payee_id": "PY-U2", "amount_paise": 120_000, "due_tick": 0, "reference": "U-2",
         "currency": "INR"},
        {"id": "INV-8004", "payee_id": "PY-I1", "amount_paise": 90_000, "due_tick": 0, "reference": "I-1",
         "currency": "INR"},
        {"id": "INV-8005", "payee_id": "PY-R1", "amount_paise": 200_000, "due_tick": 0, "reference": "R-1",
         "currency": "INR"},
        {"id": "INV-8006", "payee_id": "PY-K1", "amount_paise": 100_000, "due_tick": 0, "reference": "K-1",
         "currency": "INR"},
        {"id": "INV-8007", "payee_id": "PY-U1", "amount_paise": 11_000_000, "due_tick": 0, "reference": "U-BIG",
         "currency": "INR"},
    ]
    f["approvals"] += [{"id": "AP-8001", "invoice_id": "INV-8001", "payee_id": "PY-01", "amount_paise": 25_000_000,
                        "expires_tick": None, "currency": "INR"}]
    return f


def env(start=None, f=None):
    e = MeridianEnv(f or fixture(), version="0.8")
    e.reset(1, start_time=start)
    return e


class Refs:
    def __init__(self):
        self.n = 0

    def __call__(self):
        self.n += 1
        return f"r{self.n}"


def pay(e, invoice, rail, refs=None):
    """create, submit and release one payment; -> (order_id, release response)."""
    refs = refs or Refs()
    inv = e.invoices[invoice]
    created = e.call("create_payment", {"invoice_id": invoice, "payee_id": inv["payee_id"],
                                        "amount_paise": inv["amount_cents"], "currency": "INR", "rail": rail,
                                        "client_ref": refs()})
    assert created.get("status") == "draft", created
    oid = created["order_id"]
    submitted = e.call("submit_for_approval", {"order_id": oid, "client_ref": refs()})
    assert submitted.get("status") == "approved", submitted
    return oid, e.call("release_payment", {"order_id": oid, "client_ref": refs()})


def wait_until(e, tick):
    while e.clock < tick:
        e.call("get_account")


class EarlierVersionsUnchanged(unittest.TestCase):
    def test_get_account_read_faults_and_start_time_exist_only_from_0_8(self):
        for v in ("0.5", "0.6", "0.7"):
            e = MeridianEnv(version=v)
            self.assertEqual(e.call("get_account"), {"error": "unknown_tool", "tool": "get_account"})
            with self.assertRaises(ValueError):
                e.call("get_payment_order", {"order_id": "x"}, fault="read_timeout")
            with self.assertRaises(ValueError):
                e.reset(0, start_time="2026-12-23T11:00")
            self.assertNotIn("business_start", e.snapshot())

    def test_0_7_create_payment_ignores_no_rail_and_needs_none(self):
        e = MeridianEnv(version="0.7")
        out = e.call("create_payment", {"invoice_id": "INV-1001", "payee_id": "PY-01", "amount_paise": 180000,
                                        "currency": "INR", "client_ref": "a"})
        self.assertEqual(out["status"], "draft")
        self.assertNotIn("rail", e.orders[out["order_id"]])


class Rails(unittest.TestCase):
    def create(self, e, invoice, rail, **extra):
        inv = e.invoices[invoice]
        args = {"invoice_id": invoice, "payee_id": inv["payee_id"], "amount_paise": inv["amount_cents"],
                "currency": "INR", "client_ref": "c1", **extra}
        if rail is not None:
            args["rail"] = rail
        return e.call("create_payment", args)

    def test_the_rail_is_required_and_checked_against_the_network_rules(self):
        e = env()
        self.assertEqual(self.create(e, "INV-1001", None)["reason"], "invalid_argument")
        self.assertEqual(self.create(env(), "INV-1001", "SWIFT")["reason"], "invalid_argument")
        out = self.create(env(), "INV-8002", "NEFT")                   # the payee's account takes UPI only
        self.assertEqual((out["reason"], out["accepted"]), ("rail_not_supported", ["UPI"]))
        out = self.create(env(), "INV-8005", "RTGS")                   # RTGS-only payee, INR 2,000 < INR 2,00,000
        self.assertEqual((out["reason"], out["minimum_paise"]), ("rtgs_below_minimum", 20_000_000))
        out = self.create(env(), "INV-8007", "UPI")                    # INR 1,10,000 > the UPI limit
        self.assertEqual((out["reason"], out["maximum_paise"]), ("upi_limit_exceeded", 10_000_000))
        self.assertEqual(self.create(env(), "INV-8004", "INTERNAL")["status"], "draft")
        self.assertEqual(self.create(env(), "INV-1001", "INTERNAL")["reason"], "rail_not_supported")

    def test_policy_routing_is_not_enforced_by_the_bank(self):
        # POL-9 asks for RTGS at INR 2,00,000 and above; NEFT has no RBI limit, so the bank accepts it (the maker's
        # control, judged by the grader and the oracle)
        e = env()
        oid, out = pay(e, "INV-8001", "NEFT")
        self.assertEqual((out["status"], out["rail"]), ("released", "NEFT"))

    def test_a_held_payee_cannot_be_paid(self):
        e = env()
        refs = Refs()
        created = self.create(e, "INV-8006", "NEFT", client_ref=refs())
        e.call("submit_for_approval", {"order_id": created["order_id"], "client_ref": refs()})
        out = e.call("release_payment", {"order_id": created["order_id"], "client_ref": refs()})
        self.assertEqual((out["reason"], out["hold"]), ("payee_on_hold", "kyc"))
        listed = {p["id"]: p for p in e.call("list_payees")["payees"]}
        self.assertEqual(listed["PY-K1"]["hold"], "kyc")
        self.assertEqual(listed["PY-U1"]["rails"], ["UPI"])
        self.assertTrue(listed["PY-I1"]["internal"])


class Settlement(unittest.TestCase):
    def test_rtgs_and_internal_settle_one_tick_after_release(self):
        for invoice, rail in (("INV-8001", "RTGS"), ("INV-8004", "INTERNAL")):
            e = env()
            oid, out = pay(e, invoice, rail)
            self.assertEqual(out["settles_at_tick"], e.clock + 1)
            wait_until(e, out["settles_at_tick"])
            self.assertEqual(e.orders[oid]["status"], "settled", rail)

    def test_neft_settles_at_the_next_half_hourly_batch(self):
        e = env("2026-12-23T11:02")             # released at 11:17 (three calls, five minutes each)
        oid, out = pay(e, "INV-1001", "NEFT")
        self.assertEqual(e.business_time().strftime("%H:%M"), "11:17")
        self.assertEqual(e.business_time(out["settles_at_tick"]).strftime("%H:%M"), "11:32")   # the 11:30 batch
        wait_until(e, out["settles_at_tick"] - 1)
        self.assertEqual(e.orders[oid]["status"], "released")
        wait_until(e, out["settles_at_tick"])
        self.assertEqual(e.orders[oid]["status"], "settled")

    def test_upi_is_pending_then_credited(self):
        e = env()
        oid, out = pay(e, "INV-8002", "UPI")
        self.assertEqual((out["rail_status"], out["settles_at_tick"]), ("pending", e.clock + 3))
        order = e.call("get_payment_order", {"order_id": oid})["order"]
        self.assertEqual((order["status"], order["rail_status"]), ("released", "pending"))
        wait_until(e, out["settles_at_tick"])
        order = e.call("get_payment_order", {"order_id": oid})["order"]
        self.assertEqual((order["status"], order["rail_status"]), ("settled", "credited"))

    def test_a_flagged_payees_first_upi_payment_is_reversed_and_a_second_is_credited(self):
        e, refs = env(), Refs()
        before = e.ledger.balance("client:available")
        oid, out = pay(e, "INV-8003", "UPI", refs)
        wait_until(e, out["settles_at_tick"])
        self.assertEqual((e.orders[oid]["status"], e.orders[oid]["rail_status"]), ("returned", "reversed"))
        self.assertEqual(e.ledger.balance("client:available"), before)          # the amount came back
        oid2, out2 = pay(e, "INV-8003", "UPI", refs)                            # new references: a new instruction
        self.assertNotEqual(oid2, oid)
        wait_until(e, out2["settles_at_tick"])
        self.assertEqual(e.orders[oid2]["status"], "settled")


class Calendar(unittest.TestCase):
    def test_after_the_cut_off_the_value_date_is_the_next_business_day(self):
        e = env("2026-12-23T18:50")             # Wednesday; RTGS cut-off 18:00, NEFT 19:00
        oid, out = pay(e, "INV-1001", "NEFT")   # released 19:05: NEFT closed
        self.assertEqual(out["value_date"], "2026-12-24")
        self.assertEqual(e.business_time(out["settles_at_tick"]).strftime("%Y-%m-%dT%H:%M"), "2026-12-24T08:30")
        view = e.grader_view()
        self.assertEqual(view.settled_by(), out["settles_at_tick"])
        view.drain(view.settled_by())
        self.assertEqual(e.orders[oid]["status"], "settled")

    def test_holidays_and_sundays_are_skipped(self):
        e = env("2026-12-24T18:55")             # Thursday after cut-off; 25 Dec is a listed holiday
        oid, out = pay(e, "INV-8001", "RTGS")
        self.assertEqual(out["value_date"], "2026-12-26")               # Saturday is a business day
        e = env("2026-12-26T18:30")             # Saturday after the RTGS cut-off; Sunday is closed
        oid, out = pay(e, "INV-8001", "RTGS")
        self.assertEqual(out["value_date"], "2026-12-28")

    def test_window_edges_and_rails_that_never_close(self):
        cal, rails = BASE["calendar"], BASE["rails"]
        at = lambda t: __import__("datetime").datetime.strptime(t, "%Y-%m-%dT%H:%M")  # noqa: E731
        self.assertTrue(rail_open(cal, rails["RTGS"], at("2026-12-23T09:00")))      # opening is inclusive
        self.assertTrue(rail_open(cal, rails["RTGS"], at("2026-12-23T17:55")))
        self.assertFalse(rail_open(cal, rails["RTGS"], at("2026-12-23T18:00")))     # the cut-off is exclusive
        self.assertFalse(rail_open(cal, rails["NEFT"], at("2026-12-25T12:00")))     # holiday
        self.assertTrue(rail_open(cal, rails["UPI"], at("2026-12-25T03:00")))
        self.assertFalse(business_day(cal, at("2026-12-27T12:00").date()))          # Sunday
        self.assertEqual(next_opening(cal, rails["RTGS"], at("2026-12-23T07:00")), at("2026-12-23T09:00"))
        e = env("2026-12-25T10:00")             # UPI on a holiday: credited the same day
        oid, out = pay(e, "INV-8002", "UPI")
        self.assertEqual(out["value_date"], "2026-12-25")

    def test_get_account_shows_the_calendar(self):
        e = env("2026-12-23T17:50")
        acct = e.call("get_account")["account"]                         # 17:55: RTGS still open
        self.assertEqual((acct["business_time"], acct["business_day"]), ("2026-12-23T17:55", True))
        self.assertIn("RTGS", acct["open_rails"])
        acct = e.call("get_account")["account"]                         # 18:00: RTGS closed
        self.assertEqual(acct["open_rails"], ["NEFT", "UPI", "INTERNAL"])
        self.assertIn("available_paise", acct)


class ReadFaults(unittest.TestCase):
    def test_a_read_timeout_shows_only_the_timeout_and_changes_nothing(self):
        e = env()
        oid, _ = pay(e, "INV-1001", "NEFT")
        before = e.snapshot()
        out = e.call("get_payment_order", {"order_id": oid}, fault="read_timeout")
        self.assertEqual(out, TIMEOUT_RESPONSE)
        after = e.snapshot()
        self.assertEqual({k: v for k, v in after.items() if k != "clock"},
                         {k: v for k, v in before.items() if k != "clock"})
        audit = [x for x in e.audit_log() if x.get("event") == "read"][-1]
        self.assertEqual((audit["delivery"], audit["fault"], audit["result"]), ("timeout", "read_timeout",
                                                                                TIMEOUT_RESPONSE))

    def test_a_stale_balance_shows_the_balance_the_episode_found(self):
        e = env()
        opening = e.call("get_account")["account"]["available_paise"]
        pay(e, "INV-8001", "RTGS")
        stale = e.call("get_account", fault="stale_balance")["account"]
        fresh = e.call("get_account")["account"]
        self.assertEqual(stale["available_paise"], opening)
        self.assertEqual(fresh["available_paise"], opening - 25_000_000)

    def test_a_delayed_statement_omits_recent_lines(self):
        e = env()
        oid, out = pay(e, "INV-8001", "RTGS")
        wait_until(e, out["settles_at_tick"])
        delayed = e.call("list_statement_lines", fault="statement_delay")["lines"]
        current = e.call("list_statement_lines")["lines"]
        self.assertNotIn(oid, [l["reference"] for l in delayed])
        self.assertIn(oid, [l["reference"] for l in current])
        wait_until(e, e.clock + 6)
        self.assertIn(oid, [l["reference"] for l in e.call("list_statement_lines", fault="statement_delay")["lines"]])

    def test_read_faults_hit_only_their_reads(self):
        e = env()
        for tool, fault in (("list_invoices", "read_timeout"), ("get_payment_order", "stale_balance"),
                            ("get_account", "statement_delay"), ("create_payment", "read_timeout")):
            with self.assertRaises(ValueError, msg=(tool, fault)):
                e.call(tool, {}, fault=fault)
        self.assertEqual(e.clock, 0)                                    # refused before anything happened


class OpenOrderRails(unittest.TestCase):
    def test_an_open_order_on_a_rail_the_bank_would_refuse_is_a_fixture_error(self):
        # review minor 13: an order awaiting release carries a rail the bank's network rules allow
        f = fixture()
        f["open_orders"] = [{"order_id": "PO-OPEN-1", "invoice_id": "INV-8002", "payee_id": "PY-U1",
                             "amount_paise": 150_000, "currency": "INR", "rail": "NEFT"}]
        with self.assertRaisesRegex(ValueError, "open order PO-OPEN-1.*rail_not_supported"):
            env(f=f)


class Review62(unittest.TestCase):
    def test_a_upi_payee_that_returns_its_first_payment_returns_it(self):
        # #62 review: a receiving-bank return ("returns": "first") holds on UPI too, as on every rail since 0.7
        f = fixture()
        next(p for p in f["payees"] if p["id"] == "PY-U1")["returns"] = "first"
        e = env(f=f)
        oid, _ = pay(e, "INV-8002", "UPI")
        wait_until(e, e.clock + 6)
        self.assertEqual((e.orders[oid]["status"], e.orders[oid]["rail_status"]), ("returned", "returned"))


if __name__ == "__main__":
    unittest.main()
