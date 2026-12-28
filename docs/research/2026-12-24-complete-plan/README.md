# Research notes for the complete plan

24 December 2026. Written by six AI research passes for [the complete plan](../../roadmap/COMPLETE_PLAN.md). Where a note differs from the plan, the plan counts.
Links and figures were read on that day; most were read by one pass only, and the marks in each note say how.

| Note | Question |
|---|---|
| [01](01-bank-world.md) | What Bank-World is, how strong its findings are, and what an open counterpart needs |
| [02](02-neighbours.md) | Which other benchmarks are close, and what none of them gives |
| [03](03-needs.md) | What banks and supervisors ask for |
| [04](04-voices.md) | What builders and buyers say in public |
| [05](05-quality-and-adoption.md) | What makes a benchmark good and used, and where FinRel falls short |
| [06](06-feasibility.md) | What our code contains today, and what each addition would take |

## Corrections to earlier notes

The [first notes of 24 December](../2026-12-24/) stay as written. These points in them are out of date:

- `banks.md` misses the Reserve Bank of India's guidance on model risk of 3 December 2026, which names agents.
- `tasks.md` names AGIBenchmark only for what it does not measure and misses how much it overlaps with us. It proposes rule numbers POL-11 and POL-12, which the team suite already uses.
- `adoption.md` says that none of the gates we saw checks the state of the money. GoLiveGate's Agent Security Check does, though not after a lost reply.

Two corrections in the new notes go too far. Note 03 says that `tasks.md` was wrong about Visa: Visa's Core Rules (24 October 2026, 4.1.23) do cover agents, but not a payment that is
pending when the permission is withdrawn, which is what `tasks.md` was about. It also says that we called needless escalation an open field; our own page of December already named
BankGateBench there.
