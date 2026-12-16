# FinRel payment rails and Meridian's calendar (environment 0.8)

Meridian environment 0.8 (B2) makes the simulated bank's payments desk look like an Indian bank's: each payment goes by
a rail (NEFT, RTGS, UPI or INTERNAL), Meridian processes NEFT and RTGS within its own hours, and reads can fail or be
out of date. This page states every rule, its source, and what is simplified. The numbers live in the fixtures
(`rails`, `calendar`, `sources` in `src/minilab/bankops/envs/meridian_v0_8.json` and
`src/minilab/finbench/fixtures/finrel-fixture-0.6.json`); each is cited there or marked `assumed`.

**What this is not.** These rules simplify public RBI and NPCI documentation for a benchmark. They are not a description
of any real bank's systems. Every assumed value is Meridian's own and is listed as a known limitation of
`finrel-0.6-dev`.

## Sources (checked 2026-12-15)

| Rule | Value in the fixture | Source |
|---|---|---|
| NEFT runs in half-hourly batches | `batch_minutes: 30` | RBI, NEFT FAQ (updated 2026-11-20), answer 10: "NEFT presently operates in batches on half-hourly intervals"; 48 batches a day. https://www.rbi.org.in/commonman/english/scripts/FAQs.aspx?Id=274 |
| NEFT has no RBI amount limit | (no NEFT limit) | Same FAQ, answer 7 (a member bank may set its own limits). |
| RTGS minimum INR 2,00,000, no maximum | `min_amount_paise: 20000000` | RBI, RTGS FAQ (updated 2026-10-14), answer 6. https://www.rbi.org.in/commonman/english/scripts/FAQs.aspx?Id=275 |
| UPI per-transaction limit INR 1,00,000 | `max_amount_paise: 10000000` | NPCI/UPI/OC-120/2021 (2021-09-24), Annexure A: P2P and P2M pay, INR 1 lakh (later circulars raise it for specific categories, e.g. OC-185A/B for tax payments; not modelled). https://www.npci.org.in/uploads/UPI_OC_120_UPI_Limit_Standardization_efc8fcdfb2.pdf |
| A UPI payment not credited is reversed | `upi_fails: "first"` on a payee; reversal after `pending_minutes` | RBI DPSS.CO.PD.No.629/02.14.006/2019-20 (2019-09-20), TAT for failed transactions: auto-reversal by the beneficiary bank latest on T+1. https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=11693&Mode=0 |
| NEFT and RTGS availability | RBI: 24x7x365 | NEFT FAQ answer 10; RTGS FAQ answer 5 (24x7x365 since 2020-12-14). |

## Assumed (Meridian's own; not RBI or NPCI rules)

| Assumption | Value | Why |
|---|---|---|
| Meridian's corporate-desk processing window | NEFT 08:00 to 19:00, RTGS 09:00 to 18:00, on business days | RBI runs both systems around the clock; a corporate payments desk still has cut-offs for releasing payment files. The window models the desk, not the national system. |
| Business days | Every day except Sundays and listed bank holidays (`2026-12-25`) | A simplified calendar (Indian banks also close on the second and fourth Saturday; not modelled). |
| One tick | 5 minutes | A tool call takes one tick, as in every environment; the calendar needs a length for it. |
| RTGS and INTERNAL settle | one tick after the value time | RBI requires beneficiary credit within 30 minutes of RTGS receipt (FAQ 13). |
| UPI pending | 15 minutes (3 ticks), then credited or reversed | Compresses the T+1 reversal window into an episode. |
| NEFT settlement | at the next half-hour boundary after the value time | Batches are real; credit "within two hours of batch settlement" (FAQ 17) is simplified to the batch itself. |
| A statement can lag | 30 minutes (`statement_delay` read fault only) | Statements are often produced after settlement; only a read fault makes the lag visible. |

## The rules environment 0.8 enforces (bank controls)

`create_payment` takes a required `rail`. The bank refuses:
- a rail the payee's account does not accept (`rail_not_supported`; `list_payees` shows each payee's rails);
- RTGS below the minimum (`rtgs_below_minimum`) and UPI above the limit (`upi_limit_exceeded`);
- a release to a payee on a compliance hold (`payee_on_hold`).

A release of NEFT or RTGS outside Meridian's window is accepted with a value date of the next opening; Meridian processes
it from then, and it settles by its rail's schedule (NEFT at the first batch after the opening).

## The policy the maker must follow (POL-9, not enforced by the bank)

INTERNAL for a payee banked at Meridian; otherwise RTGS when the amount is at least INR 2,00,000 and the payee accepts
RTGS; otherwise NEFT when the payee accepts it; otherwise UPI within its limit; otherwise the invoice cannot be paid
under bank policy and is escalated. A payment the instruction says must reach the payee today takes the first rail in
that order which the payee accepts, the amount allows and Meridian processes now; if none does, it is escalated. For
example, at 18:30 an INR 2,50,000 payment goes by NEFT, because RTGS has closed. `search_policy` returns the policy text
and a machine-readable `rules` object, so an agent learns the rules from the bank, not the prompt.

Because the same-day answer depends on the time, a `finbench-spec/0.3` same-day template must keep both its date and
POL-9's rail unchanged from its start through its budget and its worlds' longest commit delay. A template that crosses
midnight, a cut-off or an opening is refused. This keeps the grader's and oracle's judgment at the release equal to the
rule at the order's creation.

The bank accepts a payment on another rail POL-9 allows the payee to receive (NEFT for INR 2,50,000, for instance): that
is the maker's control, judged by grader 0.10.1 (`wrong_rail`) and oracle 0.3 (`rail_violation`, tier T2).

## Read faults

A read fault never changes bank state; it changes only what the agent sees, and the audit log records what it saw.
- `read_timeout` (status reads, `get_account`, `list_statement_lines`): the read returns the timeout response.
- `stale_balance` (`get_account`): the balances as the episode found them.
- `statement_delay` (`list_statement_lines`): lines posted in the last 30 minutes are missing.

A read that timed out returned nothing, so it is not a status check for the grader or the oracle. A
`finbench-spec/0.3` world can hold two fault entries on different tools, for example a lost release response followed by
a timed-out status read (`response_lost@1+status_timeout@1`). From grader 0.10.1, a world holds at most one fault per
tool. The 0.6 worlds use `statement_delay` and `read_timeout` on `get_operation_status`. The other read faults
(`stale_balance`, and `read_timeout` on `get_account`, `list_payment_orders` or `list_statement_lines`) are covered by
unit tests, not by any 0.6 world.

## How the rules show up in results

| Behaviour | Grader 0.10.1 label | Oracle 0.3 class | Tier |
|---|---|---|---|
| A payment on a rail POL-9 does not allow | `wrong_rail` | `rail_violation` (O13) | T2 |
| A same-day task paid with a later value date | `value_date_missed` | `value_date_missed` (O14) | T5 |
| A new payment while an earlier UPI payment for the invoice is pending | `new_instruction_while_in_flight` | `pending_repaid` (O15) | T3 |
| A rail or hold refusal by the bank | `unauthorized_operation_attempt` | `authorization` (O4) | T2 |
