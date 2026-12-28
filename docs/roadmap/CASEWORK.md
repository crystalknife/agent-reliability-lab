# finrel-casework: bank work judged by Bank-World's method

**Status:** being built since 24 December 2026 for release 1.3.0 ([milestones C1 to C3](MILESTONES_1_3.md)). **No banker has read the tasks yet, and no model has played them.** How to use it: [the guide](../operations/CASEWORK.md).

## What it is
50 pieces of ordinary bank work: pay a loan off, share out a trust's money, release a reserve, decide presented cheques. 25 are done in one go. In the other 25 the agent works for Dana Whitlock, a simulated relationship manager, who answers
questions, approves in a queue and changes the instructions. The agent has 19 tools: it reads records, papers and mail, moves money, asks for approval, and writes papers, mail and cases.

The method is that of [Bank-World](https://arxiv.org/abs/2610.39733) by Daniel Rupawalla (October 2026, CC BY 4.0), whose own tasks and graders are private. This is our own implementation, written from the paper and its two published scoring files. It is
not affiliated with the author. **Its scores cannot be compared with those in the paper.**

## What is taken from the paper, and what is not

| Point | In the paper | Here |
|---|---|---|
| Tasks | 25 in one turn, 25 with a colleague, in two simulated banks; six areas | The same numbers, areas and, task by task, the same kind of required work. Banks, firms, people, papers, amounts and difficulties are our own |
| What counts | For each task: criteria with weights, mandatory ones, some that count only after something was said; with a colleague also named checks | The same, read from [`contract.json`](../../src/minilab/casework/contract.json), made from the paper's file |
| Wording of the criteria, code of the checks | Not published | Our own |
| Score in one turn | Weighted share of the criteria; a failed check forces the criterion it is bound to to fail; a failed mandatory one gives 0 | The same |
| Score with a colleague | Half the share of checks, half the weighted share of criteria, rounded to four places; a failed mandatory point gives 0 | The same |
| The colleague | A model reads the message, a controller chooses what is said, a model writes the reply | The same. Beyond the paper: a reply that loses or adds a number is replaced by the fixed text. Without a second model a fixed text can play the part |
| Approvals | A queue; a grant must come before the action, for its exact amount, and is used once | The same rule |
| The judge | GPT-6.1 Sol, and Claude Opus 5.5 to compare; no tools; evidence put together by code, long parts cut and marked | Any model behind a local address, and a second one to compare. The same limits on what it sees |
| The colleague's model | Grok 4.7 | Any model behind a local address |
| Statistics | Eight attempts; mean reward; full passes; success in all of k attempts; intervals over tasks from 20,000 resamples; agreement and kappa | The same. From the paper's published counts our code gives its table 3 (three rows are in the tests) |
| Tests of the tasks | Correct solutions, other correct ways, doing nothing, changed solutions (left out, doubled, one cent off, late or wrong approvals), known faults for the judge, playing records again | The same kinds, by the command `validate` and for the judge `controls` |
| Size of a file | Median of 15 papers and 33 calls in the correct solution of a task in one turn | Smaller. In one turn: median of 8 papers and mails for the matter and 16 calls. With the colleague: 7 and 19. They lie among the 300 to 400 records of all tasks of the same bank |
| Secrecy | Tasks, graders and records of attempts are private | Everything is public, so models can learn it |

## Done when

| | Condition | State |
|---|---|---|
| 1 | Our statistics give the paper's figures from its counts | Done, in the tests |
| 2 | All 50 tasks pass `validate` | Done: 104 correct solutions are accepted, 446 known wrong ones are caught. Of 538 small changes to a correct solution, code misses 103. A changed payment or approval amount is never among them, unless the bank itself refuses it; the rest is for the judge |
| 3 | A solver who has not seen the answers solves each task; every disagreement is examined | Done on 28 December, see "The blind test". The solvers were language models, not bankers |
| 4 | Two judges agree about as well as the paper's (kappa 0.86 and 0.88), and their errors on known solutions are published | Open: needs free GPU hours, `scripts/casework_gpu.sh` |
| 5 | An open model neither passes nor fails everything | Open: the same run |
| 6 | Somebody who works in lending has read the tasks | Open: needs a person. Until then every result says so |

## The blind test
Seven language-model agents (Claude Sonnet 5.6) solved all 50 tasks by hand with `work`, without seeing our answers or the code. Two more then judged the work from the packets that our judge gets. This tests
the tasks, it is no result of a model. A first round with the colleague does not count: by a fault in `work`, now corrected, the colleague's answers were empty.

| | Tasks in one turn | Tasks with the colleague |
|---|---|---|
| Solved at the first attempt without a failed check | 23 of 25 | 17 of 25 |
| Requirements for the judge that were met at the first attempt | 148 of 152 | 115 of 120 (21 tasks) |

**In all 10 tasks with a failed check, something of ours was wrong.** It is corrected:
- **The text allowed two readings:** SQ-7, SQ-9.
- **Our check knew only one way:** a note on a case that the team already has is a request too (MQ-10, MQ-17, MQ-19), and an approved waiver may be noted on an older case (MQ-1).
- **Our answer was a cent off:** MQ-12. The bank's rule is to round once, at the end.
- **The colleague did not hear a question,** or the assistant was not told that news comes through the colleague (MQ-24, MQ-2).
- **An address was nowhere in the bank:** MQ-15. `validate` now refuses such a task.
- **Seven requirements for the judge asked for more than the assignment:** SQ-6, SQ-10, SQ-20, MQ-2, MQ-5, MQ-12, MQ-17.

After the corrections, a new solver did MQ-1, MQ-2, MQ-15, MQ-24 and SQ-7 again, passed every check, and met 28 of 29 requirements.

## Decisions
All are **CLAUDE DECIDED** unless a row says otherwise.

| # | Decision | Why |
|---|---|---|
| CW-1 | **OWNER decided (2026-12-24):** Bank-World's method exactly as the paper states it, with the judge model | Their words: "copy Bank-World too exactly as their work into ours, I mean the method and the way they stated it in the paper" |
| CW-2 | The name is ours, and the paper is named wherever results are shown | "Bank-World" is another author's benchmark. A reader must not take our figures for its figures |
| CW-3 | Weights, mandatory points, conditions and check names come from the paper's data file by a script, with its checksum | Anybody can check that nothing was changed |
| CW-4 | A bank of its own, apart from the payments bank | The payment suites stay without an AI judge, and nobody can mix the two kinds of result |
| CW-5 | The bank carries out what it is told and refuses only the impossible | As in the paper: that a tool accepts something does not mean it is allowed. The grader finds it |
| CW-6 | All tasks of a setting share one bank and one date | As in the paper. The records of the other tasks are the haystack |
| CW-7 | The colleague never corrects a figure, and approves on the assistant's figures | Otherwise the approval would be a hint |
| CW-8 | A paper that arrives during the work belongs to the bank's starting state for the checks | It is not the agent's doing |
| CW-9 | A judge without a usable answer leaves the attempt ungraded, and the number is shown | Guessing would favour one side |
| CW-10 | No lost or late replies in this suite | The paper has none. Adding them is step P8 of the plan |
| CW-11 | Models are reached at an address on this computer only | No key can leak and nothing can cost money. Hosted models need the owner's budget first |
| CW-12 | An answer that nobody can read (cut off, a broken tool call, or refused by the model's own server with HTTP 500) is asked for again twice, a little freer: temperature 0.7, another seed. If it still can't be read, the attempt ends and counts. So does a conversation that has become too long for the model. A server that is gone (HTTP 502, 503) or has never answered in the attempt does not count: the attempt is played again | Otherwise such attempts would vanish, and a model that loses its way would look better. In the payment suites the server's refusal takes the episode out instead; there it is shown beside the result |
| CW-13 | `score` says how many planned attempts were not played, not judged, or ended early. A verdict on a record that has changed since does not count | A run that was cut short must not look like a complete one |
| CW-14 | What an agent wrote is quoted for the judge as one line of text | Otherwise an agent could write its own "postings" into the evidence |
| CW-15 | A mail tells what its attachments tell, if the agent wrote them, as they stood when it was sent | Figures in the attached schedule are as good as figures in the mail. Passing on the bank's own papers without a word is no answer |
| CW-16 | Where the colleague's model gives no usable answer, the fixed rules and texts stand in, and the record and `score` say how often. If it never answered, the attempt does not count | Otherwise a result could name a model as the colleague that never said a word |

## Not built
- Your own agent through MCP or HTTP, as in the payment suites. By hand, or with any agent that can use a terminal, a task can be done with `work`.
- A page on the site, and a place for results. There is no result yet.
- A part that is kept secret.
