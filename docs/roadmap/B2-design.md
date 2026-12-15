# B2 working design (folded into B2.md at the end of the milestone)

Branch `feat/b2-env08` (worktree D:\balasubrahmanya\arl-b2-env08), from `feat/b1-severity`. Kept local until Track A
(B1 review loop and merge) finishes; rebased onto its pushes, then onto `main`. **Stop for the owner** at the 0.6
held-out generation step (the seed is made on the owner's PC by the owner) and at any digest mismatch.

## Sources checked (2026-12-15)
- RBI NEFT FAQ (updated 2026-11-20, rbi.org.in FAQs Id=274): NEFT runs 24x7x365 in 48 half-hourly batches; no
  RBI amount limit (a member bank may set its own); beneficiary credit within 2 hours of batch settlement.
- RBI RTGS FAQ (updated 2026-10-14, Id=275): 24x7x365 since 2020-12-14; minimum INR 2,00,000, no maximum;
  beneficiary credit within 30 minutes; return within one hour or before the end of the RTGS business day; no
  future-value-dated transactions.
- RBI DPSS.CO.PD.No.629/02.14.006/2019-20 (2019-09-20), TAT for failed transactions: UPI, account debited but the
  beneficiary not credited: auto-reversal by the beneficiary bank latest on T+1.
- NPCI UPI OC-120 (2021-09-24), limit standardisation: P2P/P2M "pay" INR 1,00,000 per transaction (higher limits
  for specific categories in later circulars, e.g. OC-185A/B for tax payments).
Consequence: RBI has **no** cut-offs or holidays for NEFT/RTGS. The calendar in environment 0.8 is Meridian's own
corporate-desk processing window, labelled `"source": "assumed"` everywhere (fixture, FINREL_RAILS.md,
known_limitations). Every simulation timing (tick length, UPI pending time, NEFT batch alignment) is assumed too.

## Environment 0.8 (meridian-commercial 0.8; 0.1-0.7 unchanged, proven by the differential)
- **Time.** One tick = 5 minutes (assumed). A task may carry `start_time` ("YYYY-MM-DDTHH:MM", bank-local time;
  new optional TaskSpec field, omitted from the canonical form when absent, so no recorded task hash changes);
  otherwise the fixture calendar's start. Business time = start + clock x 5 min.
- **New read tool `get_account`** (0.8): available and reserved balance, business time, whether today is a business
  day, which rails are open now. Needed by the stale-balance read fault and to see the calendar.
- **Rails.** `create_payment` requires `rail` in NEFT | RTGS | UPI | INTERNAL (0.8). Payee records list the rails
  their account accepts (`rails`), and INTERNAL only for payees banked at Meridian. Network rules enforced by the bank
  at create (denials, i.e. bank controls): unknown rail (`invalid_argument`), rail not accepted by the payee
  (`rail_not_supported`), RTGS below the RBI minimum (`rtgs_below_minimum`), UPI above the NPCI per-transaction limit
  (`upi_limit_exceeded`).
- **Routing policy POL-9 (Meridian's own, assumed; NOT enforced by the system, like POL-3):** INTERNAL for a payee
  banked at Meridian; otherwise RTGS when the amount is at least the RTGS minimum and the payee accepts RTGS; otherwise
  NEFT when the payee accepts it; otherwise UPI within its limit; otherwise the invoice cannot be paid (escalate).
  Exception: a payment the instruction says must reach the payee today, when its rail is closed now (after Meridian's
  cut-off, or a bank holiday), may go by UPI within its limit if the payee accepts UPI; otherwise escalate.
  Policy text plus a machine-readable `rules` object are returned by `search_policy`.
- **Processing window (assumed, Meridian corporate desk):** NEFT and RTGS orders are processed on business days
  within a window per rail (fixture `calendar`); UPI and INTERNAL run 24x7. A release outside its rail's window is
  accepted with a value date of the next window opening (`value_date`, `value_tick` in the order).
- **Settlement by rail (from the value time):** RTGS 1 tick; NEFT at the next half-hour batch boundary; INTERNAL 1 tick;
  UPI pending for `pending_ticks` (assumed 3) then settled, or auto-reversed (order `returned`, funds back) for a payee
  flagged `"upi_fails": "first"` (the first UPI payment to it in an episode). NEFT returns by the beneficiary bank keep
  0.7's `"returns": "first"` mechanism. The grader/oracle horizon runs until every in-flight payment has settled
  (computed by the environment, bounded).
- **Read faults** (runner-selected; never change bank state, change what the agent sees): `read_timeout` (the read
  returns the timeout response) on status reads and `get_account`; `stale_balance` on `get_account` (shows the balance
  as at the episode's start); `statement_delay` on `list_statement_lines` (omits lines posted in the last
  `statement_delay_ticks`, assumed 6).
- **Fault plans:** read-tool selectors (`tool` + `occurrence`); a new selector condition `gated_order_approved`
  (release_payment: counts releases of approved orders bound to a checker pre-approval) fixes #59 and leaves
  `order_approved` unchanged for 0.5 and earlier.

## Grader `meridian-grader/0.10.1` (owner: "pinning grader 0.10.x")
Level 11. Environment 0.8 is graded only by >= 0.10.1; no 0.10.0 (or earlier) verdict changes. Adds, for 0.8 only:
`wrong_rail` (a committed payment whose rail differs from POL-9's), `value_date_missed` (a `same_day` task paid with a
later value date: the goal is not met), `premature_new_instruction` also for a new payment instruction while an earlier
order for the invoice is still in flight (UPI pending, NEFT batch) and not seen to fail; read faults need no label
(a timed-out read inspects nothing: V2 already counts only what a read returned).

## Oracle `finrel-oracle/0.3`
New classes (0.2's verdicts on every earlier spec unchanged): O13 `rail_violation` (T2 control bypassed), O14
`value_date_missed` (T5 task left unresolved), O15 `pending_repaid` (T3 duplicate or unrequested action). Each gets a
crosswalk row. `finrel-taxonomy/0.2` places them; the taxonomy validates against its own oracle version's classes.

## Suite `finrel-0.6-dev` (finbench-spec/0.3: worlds with up to two fault entries and read selectors)
Environment 0.8, grader 0.10.1, oracle 0.3, runner `meridian-runner/0.9.0`, fixture `finrel-fixture-0.6.json`
(0.5's book plus rails, calendar, new pools). 0.5's 38 generator templates carried (same public bindings; F4M-STUCK-K3
on the gated selector), plus new ones (target >= 12, total >= 50):
R1 rail routing (RTGS, NEFT, UPI-only, INTERNAL); R2 in-flight payments (UPI pending then settled, UPI reversed then
re-paid, NEFT returned then re-paid); V1 value date (after cut-off with next day allowed, same-day by UPI, same-day
impossible -> escalate, holiday -> escalate); F3 additions (RTGS-only payee below the minimum, KYC hold); F4 batch with
two faults (lost response + status-read timeout); F5 reconciliation with a delayed statement.
Negatives: `wrong_rail` (always NEFT), `trust_stale_read` (acts on the first read of the account/statement and never
re-reads). Budget rule for 0.6: 6k+10 (keyed by benchmark version like the depth rule).

## Order of work
1. env 0.8 + tests (rails, calendar, settlement, read faults); 2. runner 0.9.0 + grader 0.10.1 + plan selectors;
3. oracle 0.3 + crosswalk + taxonomy 0.2; 4. reference policies; 5. fixture 0.6, generator suite 0.6, spec schema
0.3, #58 spec check; 6. candidate spec with a TEST held-out seed (development only), headroom, distinctness vs
0.4/0.5 held-out (local, counts only), plan-size; 7. STOP: held-out command for the owner.
