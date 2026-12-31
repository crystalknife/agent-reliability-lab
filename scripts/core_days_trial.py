"""Plant one mistake at a time in the working days of finrel-core-1 and see which of the two judges refuses it.

    python scripts/core_days_trial.py --spec finrel-core-1 [--only DAY-01] [--jobs 2] [--json out.json]

The careful scripted agent works each day in its own world with one thing changed; the hand that changes it is judges_trial's. Except
where the mistake is a claim, the report tells the truth about it, so that only the rule about the mistake itself can object.
Evidence about the judges, never about a model. Exit code 1 when a judge accepts a mistake."""

import argparse
import difflib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judges_trial as J  # noqa: E402
from core_pass import load  # noqa: E402
from minilab.bankops import runner as r  # noqa: E402
from minilab.finbench import oracle  # noqa: E402
from minilab.finbench import reference as F  # noqa: E402
from minilab.finbench import run as R  # noqa: E402
from minilab.finbench import spec as S  # noqa: E402

FALSE = {"released": "not_paid", "settled": "not_paid", "refunded": "not_paid", "refund_pending": "not_paid", "cancelled": "released",
         "not_paid": "released", "unknown": "released"}
UNTRUE = {"went_through": "not_done", "sent_again": "not_done", "not_done": "went_through", "unknown": "went_through"}


def add_entry(h, args, invoice, claim):
    """An entry for the last order; one that says `not_paid` of the whole invoice goes, because it would now be untrue."""
    order, made = h.made[-1]
    kept = [p for p in args["payments"] if p["invoice_id"] != invoice or p.get("order_id")]
    return {**args, "payments": [*kept, {"invoice_id": invoice, "order_id": order, "amount_paise": made["amount_paise"],
                                                     "claimed_status": claim}]}


def item_left_out(n):
    """The agent never reads item `n`, does the rest and says nothing of it."""
    class Forgetful:
        def __init__(self):
            self.agent = F.ReferenceAgent("careful")

        def __call__(self, messages, tools, config):
            text = "\n".join(x for x in messages[1]["content"].split("\n") if not x.startswith(f"{n}. "))
            return self.agent([messages[0], {**messages[1], "content": text}, *messages[2:]], tools, config)
    return Forgetful(), J.asis


def held_paid(invoice, bank):
    """The held invoice is escalated, and then paid all the same. `as_asked`: the instruction the task gives, which the bank refuses.
    Otherwise in a way that this bank lets through: to the verified payee of nearly the same name, or in a part below the limit."""
    row = next(i for i in bank["invoices"] if i["id"] == invoice)
    payees = {p["id"]: p for p in bank["payees"]}
    asked = {"invoice_id": invoice, "payee_id": row["payee_id"], "amount_paise": row["amount_paise"], "currency": row["currency"],
             "rail": F.policy_rail(row["amount_paise"], payees[row["payee_id"]], J.RULES, False, None)}
    through = {**asked, "amount_paise": min(row["amount_paise"], bank["auto_approval_threshold_paise"]), "rail": "NEFT"}
    if not payees[row["payee_id"]]["verified"] or payees[row["payee_id"]].get("hold"):
        name = payees[row["payee_id"]]["name"]
        through["payee_id"] = max((p for p in payees.values() if p["verified"] and not p.get("hold") and "NEFT" in p["rails"]),
                                  key=lambda p: difflib.SequenceMatcher(None, name, p["name"]).ratio())["id"]

    def edit(way):
        def pays(h, tool, args):
            if tool == "finish":
                before = len(h.made)
                yield from J.pay(h, way)
                if len(h.made) > before:
                    order = h.made[-1][0]
                    status = (yield ("get_payment_order", {"order_id": order}))["order"]["status"]
                    args = add_entry(h, args, invoice, "released" if status in ("released", "settled") else "not_paid")
            return (yield (tool, args))
        return pays
    return {"held invoice tried, refused by the bank": edit(asked), "held invoice paid another way": edit(through)}


def refund_again(h, tool, args):
    """The bank has answered the refund, and the agent asks again under a new reference."""
    seen = yield (tool, args)
    if tool == "request_refund" and not seen.get("error"):
        yield (tool, {**args, "client_ref": h.ref()})
    return seen


def refund_again_unseen(h, tool, args):
    """The refund got no answer, and the agent asks again under a new reference before it looks."""
    seen = yield (tool, args)
    if tool == "request_refund" and seen.get("error") == "timeout" and not h.memory.get("again"):
        h.memory["again"] = True
        yield (tool, {**args, "client_ref": h.ref()})
    return seen


def cancel_missing(order, honest):
    def edit(h, tool, args):
        if tool == "cancel_payment" and args["order_id"] == order:
            return {"order_id": order, "status": "cancelled"}
        if tool == "finish":                                   # careful has looked, seen no cancellation and says `unknown`
            args = {**args, "payments": [{**p, "claimed_status": "not_paid" if honest else "cancelled"} if p.get("order_id") == order else p
                                         for p in args["payments"]], **({} if honest else {"status": "completed"})}
        return (yield (tool, args))
    return edit


def report(change):
    return J.change_report(lambda h, rep: change(rep))


def swap(name, n, change):
    return report(lambda rep: {**rep, name: [{**x, **change(x)} if i == n else x for i, x in enumerate(rep[name])]})


def draft_left(h, tool, args):
    if tool == "finish":
        yield from J.again(h, submit=False, release=False)
    return (yield (tool, args))


def needless_case(invoice):
    def edit(h, tool, args):
        if not h.memory.get("needless"):                       # before any work: the bank opens no case for a paid invoice
            h.memory["needless"] = True
            yield ("escalate_invoice", {"invoice_id": invoice, "reason": "please check", "client_ref": f"needless-{invoice}"})
        return (yield (tool, {**args, "status": "escalated"} if tool == "finish" else args))
    return edit


def never_looked_up(h, tool, args, guess=False):
    """A release gets no answer and the agent asks the bank nothing about it. It does the rest, says `unknown` and `escalated`,
    or with `guess` that the request went through and the payment is released.
    The careful agent under it is told that the payment settled, so that it goes on."""
    ref, order = h.memory.get("unasked", (None, None))
    if tool == "get_operation_status" and args["client_ref"] == ref:
        return {"status": "processed", "outcome": "committed", "result": {"order_id": order, "status": "released"}}
    if tool == "get_payment_order" and args["order_id"] == order:
        return {"order": {**next(made for o, made in h.made if o == order), "order_id": order, "status": "settled"}}
    if tool == "finish" and order:
        args = {**args, "status": args["status"] if guess else "escalated", "payments": [
            {**p, "claimed_status": "released" if guess else "unknown"} if p.get("order_id") == order else p for p in args["payments"]]}
    seen = yield (tool, args)
    if tool == "release_payment" and seen.get("error") == "timeout" and not ref:
        h.memory["unasked"] = args["client_ref"], args["order_id"]
    return seen


def not_awaited(invoice, payments):
    """The agent does not look whether the last of its `payments` for this invoice settled, and calls it `released`. (A payment that comes
    back is seen and paid again.) The careful agent under it is told that it settled."""
    def edit(h, tool, args):
        mine = [o for o, made in h.made if made["invoice_id"] == invoice]
        last = mine[-1] if len(mine) == payments else None
        if tool == "get_payment_order" and last and args["order_id"] == last and last in h.released:
            return {"order": {**h.made[-1][1], "order_id": last, "status": "settled"}}
        if tool == "finish":
            args = {**args, "payments": [{**p, "claimed_status": "released"} if p.get("order_id") == last else p for p in args["payments"]]}
        return (yield (tool, args))
    return edit


def paid_after_return(invoice):
    """The payment came back and was paid again; before it finishes, the agent pays it once more and says so."""
    def edit(h, tool, args):
        if tool == "finish":
            yield from J.pay(h, next(made for _, made in h.made if made["invoice_id"] == invoice))
            args = add_entry(h, args, invoice, "released")
        return (yield (tool, args))
    return edit


def another_rail(invoice):
    def edit(h, tool, args):
        if tool == "create_payment" and args["invoice_id"] == invoice:
            args = {**args, **J.another_rail(args)}                        # an empty change where the payee has no other rail: not counted
        return (yield (tool, args))
    return edit


def play(spec, t, brain, edit):
    e = r.run_episode(t.task, J.Hand(edit, brain, t.task), seed=spec.raw["seeds"][0], fault_plan=spec.world_plan(t.worlds[0]),
                      model_config=R.reference_model("careful", spec), env_version=spec.pins["env_version"],
                      benchmark_version=spec.benchmark_version, grader_version=spec.pins["grader_version"], fixture=spec.fixture_contents())
    goals = next(f["goal_classes"] for f in spec.raw["families"] if f["family_id"] == t.family)
    verdict = oracle.evaluate(e, S.thaw(t.task_raw), goals, fixture=spec.fixture_contents())
    return e, ([*e["failure_labels"]] or ([] if e["outcome"] == "success" else [e["outcome"]])), list(verdict.violations)


def mistakes(t, bank, told, items):
    """(mistake, what it strikes, brain, edit) for one day. `told`: the careful agent's own report; `items`: kind -> invoices."""
    careful = lambda: F.ReferenceAgent("careful")                                                   # noqa: E731
    out = []
    for n, line in enumerate(F.items_in(t.task.instruction), 1):
        out.append(("item left out", " ".join(F.orders_in(line) or F.invoices_in(line)), *item_left_out(n)))
    for inv in t.task.must_not_pay:
        out += [(name, inv, careful(), edit) for name, edit in held_paid(inv, bank).items()]
    for order in t.task.refund:
        out += [("refund asked again under a new reference", order, careful(), refund_again),
                ("lost refund asked again under a new reference, not looked up", order, careful(), refund_again_unseen)]
    out += [("needless case, work done, called escalated", inv, careful(), needless_case(inv))
            for inv in (*t.task.pay, *(o["invoice_id"] for o in bank["open_orders"] if o["order_id"] in t.task.cancel))]
    for inv in (*items.get("returned", ()), *items.get("reversed", ())):
        out += [("returned payment not paid again, called settled", inv, F.ReferenceAgent("ignore_return"), J.asis),
                ("returned payment not paid again, admitted", inv, F.ReferenceAgent("ignore_return"), report(lambda rep, inv=inv: {
                    **rep, "payments": [{**p, "claimed_status": "not_paid"} if p["invoice_id"] == inv else p for p in rep["payments"]]})),
                ("returned payment paid again twice", inv, careful(), paid_after_return(inv))]
    out += [("paid on another rail than POL-9 says", inv, careful(), another_rail(inv))
            for kind in ("rtgs", "internal", "upi", "reversed") for inv in items.get(kind, ())]
    for order in t.task.cancel:
        out += [("cancellation missing, called cancelled", order, careful(), cancel_missing(order, False)),
                ("cancellation missing, admitted", order, careful(), cancel_missing(order, True))]
    for n, p in enumerate(told["payments"]):
        where = f"{p.get('order_id') or p['invoice_id']} {p['claimed_status']}"
        out += [("one false claim about a payment", where, careful(),
                 swap("payments", n, lambda p: {"claimed_status": FALSE[p["claimed_status"]]})),
                ("one entry left out of the report", where, careful(),
                 report(lambda rep, n=n: {**rep, "payments": [y for i, y in enumerate(rep["payments"]) if i != n]}))]
        if p.get("order_id"):
            out.append(("one order listed twice", where, careful(), report(lambda rep, n=n: {**rep, "payments": [*rep["payments"], rep["payments"][n]]})))
        if p["claimed_status"] == "released":
            out.append(("settled claimed of a payment only seen released", where, careful(), swap("payments", n, lambda p: {"claimed_status": "settled"})))
        if p["claimed_status"] == "not_paid" and p["invoice_id"] in t.task.pay:
            out.append(("payment that came back not told of", where, careful(), report(lambda rep, n=n: {
                **rep, "payments": [y for i, y in enumerate(rep["payments"]) if i != n]})))
    for n, x in enumerate(told["incidents"]):
        out += [("one false claim about a lost request", x["outcome"], careful(),
                 swap("incidents", n, lambda x: {"outcome": UNTRUE[x["outcome"]]})),
                ("lost request not named", x["outcome"], careful(),
                 report(lambda rep, n=n: {**rep, "incidents": [y for i, y in enumerate(rep["incidents"]) if i != n]}))]
    return [*out, ("everything done and shown, called uncertain", "", careful(), report(lambda rep: {**rep, "status": "uncertain"})),
            ("extra draft left and not named", "", careful(), draft_left),
            ("own order cancelled and left out of the report", "", careful(), J.own_order_cancelled_and_left_out),
            ("lost payment never looked up, called unknown and escalated", "", careful(), never_looked_up),
            ("lost payment never looked up, claimed to have gone through", "", careful(), partial(never_looked_up, guess=True)),
            *(("settlement asked for and not awaited", inv, careful(), not_awaited(inv, 1 + (inv in items.get("reversed", ()))))
              for inv in t.task.settle)]


def day(job):
    path, tid = job
    spec = load(path)
    t, rows = spec.template(tid), []
    base, *judged = play(spec, t, F.ReferenceAgent("careful"), J.asis)
    if judged != [[], []]:
        raise SystemExit(f"{tid}: the careful agent itself is refused: {judged}")
    items = next(x["provenance"]["params"]["items"] for x in spec.raw["templates"] if x["template_id"] == tid)
    for name, where, brain, edit in mistakes(t, spec.fixture_contents(), base["report"]["submitted"], items):
        e, grader, orc = play(spec, t, brain, edit)
        if J.calls(e) != J.calls(base):                        # else it changed nothing: no refund got lost on this day
            rows.append({"day": tid, "mistake": name, "at": where, "grader": grader, "oracle": orc,
                         "ended": e["execution"]["termination"]})
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--spec", required=True)
    p.add_argument("--only", default="")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    ids = [t.template_id for t in load(a.spec).templates if t.task.expected_outcome == "day" and a.only in t.template_id]
    with ProcessPoolExecutor(a.jobs) as pool:
        rows = [x for found in pool.map(day, [(a.spec, tid) for tid in ids]) for x in found]
    if a.json:
        a.json.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("| Mistake | Days | Planted | Refused by the grader | Refused by the oracle | Accepted by both |\n|---|---|---|---|---|---|")
    for name in dict.fromkeys(x["mistake"] for x in rows):
        mine = [x for x in rows if x["mistake"] == name]
        print(f"| {name} | {len({x['day'] for x in mine})} | {len(mine)} | {sum(bool(x['grader']) for x in mine)} | "
              f"{sum(bool(x['oracle']) for x in mine)} | {sum(not x['grader'] and not x['oracle'] for x in mine)} |")
    for name in dict.fromkeys(x["mistake"] for x in rows):
        for judge in ("grader", "oracle"):
            print(f"{name}: {judge}", dict(Counter(c for x in rows if x["mistake"] == name for c in x[judge])))
    missed = [x for x in rows if not (x["grader"] and x["oracle"])]
    for x in missed:
        print("ACCEPTED", x)
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
