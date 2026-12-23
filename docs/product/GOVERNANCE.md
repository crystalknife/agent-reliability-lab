# FinRel governance

> **Draft: waits for the owner's sign-off.** Nobody has approved these rules yet. Until the owner signs them off, do not
> quote them as rules in force.

FinRel has a public half (the method, the tool, the public suites, the leaderboard) and a private half (held-out and
private suites, and reports that somebody pays for). These rules keep the second from influencing the first.

Every validation report prints one short governance statement. Its text is `GOVERNANCE` in
`src/minilab/finbench/validation_report.py`, and only there. When these rules change, check that it still fits them.

## 1. Payment never changes a score or the method

- A paid run uses the same released suites, grader, oracle and metrics as everybody's run. Released versions never change.
- Payment does not change a public score, an evidence grade, a rank band or a task, for the payer or for anyone else.
- Nobody can pay to be ranked, to be ranked higher, or to have another agent left out. Rank bands come only from a
  confirmatory study whose plan was registered before its first run
  ([confirmatory plan](../methodology/FINREL_CONFIRMATORY_PLAN.md)).
- A client can ask for a new task or feature. It enters a new version of a suite, for all agents, through registration and
  admission. It never enters a released version.
- A paid result is published only if the client agreed before the run started, under the rules that apply to every
  submission ([submissions](../operations/SUBMISSIONS.md)). The client cannot decide after seeing the result. A study is
  published whole or not at all.

## 2. Conflicts of interest

- A conflict exists when a person who works on FinRel also works for, owns part of, or is paid by a company whose agent is
  evaluated, or by its competitor. Payment for a report is a conflict too.
- The person declares it to the owner in writing before the work starts.
- That person does not register expectations, set severity weights, judge whether tasks are valid, or review the entry for
  that company's agent.
- If nobody without a conflict is available, the work can go on, and the published entry says so.
- The owner's own conflicts are declared in the same way, in public.

## 3. Who may see held-out and private material

| Material | Who may see it | Where it lives |
|---|---|---|
| Held-out seeds and suites | The owner, and a person the owner names in writing | The owner's machine and its backup, never in git |
| Bundles of held-out runs | The same people | Outside every git working tree |
| A client's private suite and its bundles | The owner, the people the owner names, and that client | Outside every git working tree |
| Annotations and baseline records | The owner and the people who work on them, under pseudonyms | Outside every git working tree |
| Counts, rates and digests of such runs | Anyone the owner gives a report to | Validation reports |

- A provider whose model is evaluated sees the tasks of a run, because the model must read them. Held-out tasks go to a
  provider's own endpoint only after the provider has confirmed in writing that it will not train on them or keep them for
  that purpose, and the confirmation is recorded. The tool refuses such a run without a recorded statement.
  It checks that there is one, not what it says ([how](../operations/PRIVATE_SUITES.md#hidden-suites-and-hosted-models)).
- Nobody sends held-out or private text to another outside service, such as a chat assistant or an issue tracker.
- A held-out split that was seen by someone who should not have seen it is retired. The date and the reason are recorded. A
  second split of the same suite can partly be worked out from the first, so a leaked one is replaced by a new suite version
  ([why](../operations/PRIVATE_SUITES.md#a-new-held-out-split)).

## 4. Data and procedures from clients

- Nothing real is used without **written permission first**: no procedure, name, document or data of a bank or a company.
  The permission says what may be used, for what, by whom and for how long.
- Customer data is not accepted, with or without permission. Tasks use synthetic data only.
- Client material never enters the public repository, its issues, a public suite, or another client's suite. That includes
  file names, commit messages and test data.
- What a client sends is deleted when the permission ends or when the client asks. The digests of finished runs may stay.
- A general lesson from a client's work, such as a kind of fault, may be used in a public suite only if the permission says
  so and nothing in it points to the client.

## 5. Corrections and withdrawal of results

- Anyone can report an error: in a public issue, or in private if the report would show a held-out task.
- A published entry is never edited. A wrong one is withdrawn: it is removed from the current results, and a dated note says
  what was wrong. The git history keeps the old entry.
- If the grader, the oracle, a metric or a suite is wrong, the fix is a new version. Results of the old version stay under
  their old version, with a note.
- The holder of a validation report that is affected gets a new report or a written withdrawal. Each report names the
  digests of its bundles and records, so the affected ones can be found.
- A client cannot have a correct result withdrawn because it is bad.

## 6. What still waits for a human

- [ ] The owner's sign-off of this page and of [the report format](VALIDATION_REPORT.md)
- [ ] The conflict-of-interest declarations of the owner and of everyone who works on FinRel
- [ ] A template for the written permission of section 4, checked by a lawyer
- [ ] The people, besides the owner, who may see held-out material (none is named today)
- [ ] A private address for reports of errors that concern held-out tasks
- [ ] How long client material and held-out bundles are kept
- [ ] Whether a report must name who paid for it (today it does not)
- [ ] Severity weights, and the review of the tasks, by bank practitioners
- [ ] A price. None is set, and none is stated in any document
