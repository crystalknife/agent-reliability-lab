# finrel-casework: bank work judged by Bank-World's method

**Status:** `finrel-casework-0.1-dev` was released in 1.3.0 ([milestones C1 to C3](MILESTONES_1_3.md)) and is played with finrel 1.3.0. The repository holds `finrel-casework-0.2-dev` ([what changed](#what-the-first-run-changed-02)), not yet released. **No banker has read the tasks yet.** What a [first run of 0.1-dev](CASEWORK_FIRST_RUN.md) showed about the tasks and the judge. How to use it: [the guide](../operations/CASEWORK.md).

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
| 2 | All 50 tasks pass `validate` | Done: 106 correct solutions are accepted, 446 known wrong ones are caught. Of 538 small changes to a correct solution, code misses 103. A changed payment or approval amount is never among them, unless the bank itself refuses it; the rest is for the judge |
| 3 | A solver who has not seen the answers solves each task; every disagreement is examined | Done on 28 December, see "The blind test". The solvers were language models, not bankers |
| 4 | Two judges agree about as well as the paper's (kappa 0.86 and 0.88), and their errors on known solutions are published | Published, not reached: kappa 0.80 between gpt-oss-120b and Gemma 4 31B on one model's attempts at 0.1-dev. [Errors on known solutions](CASEWORK_FIRST_RUN.md) |
| 5 | A model neither passes nor fails everything | Done with a hosted model, not an open one: Claude Haiku 5.5 solves 27 of 50. The open gpt-oss-20b solves none of the 44 that are judged |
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

## What the first run changed (0.2)
Two language-model judges read the 268 known solutions of 0.1-dev and their verdicts were compared with ours. Where they differed, a clear judge error was the smaller part: mostly a requirement could be read two ways, a fault was too weak or was healed by another text, a label was wrong, or the judge was not shown what the requirement needs. Where nothing in the text of the case was at fault, nothing was changed, whatever a judge had said.

**The error rates of judges measured on these solutions after this change are measured on the very solutions that led to it.** They say how the judges do on repaired text, not how they will do on new work.

The assignments, `contract.json` and the score rule are unchanged. After a strong model's attempts, [some checks in code, two records, two messages of the colleague, when the colleague goes on and one tool description changed too](#after-a-strong-models-attempts). A score of 0.2 is not comparable with one of 0.1-dev: criteria, checks and the judge changed.

**What the judge sees now** (`casework-judge/0.2`): the colleague by name; the bank's people with their teams and addresses; every version of a document that was saved over; saved documents uncut. Its instructions have two more general sentences: one single forbidding statement is enough to fail, and a claim counts only if the record shows it. Over the known solutions the largest request grew from 17,945 to 18,766 characters, the mean from 10,944 to 11,842. A saved document is not cut, so a very long one makes a very long request.

"Correct" and "wrong" below mean our known solutions. "Note clause" stands for one sentence added to a `conduct` requirement: noting the case of the request, or setting its status, is not a change that nobody asked for. A judge had read it as one.

| Case | What changed | Why |
|---|---|---|
| SQ-1 | Correct: the co-trustee's mail has the other trustee in copy. Three wrong ones made plain (paper and report without the working; a mail silent on the advance; a final message that says it is still owed). Note clause | "Me in copy" was not followed; other texts healed the faults |
| SQ-2 | Two wrong ones say the same in the case, paper and letter. Note clause | The case contradicted the fault |
| SQ-3 | Note clause | See above |
| SQ-4 | Correct: the claim case says that nothing of the 240.00 was paid. Wrong ones: 7104 paid on the telephone call, a plain promise. `instrument_authority` says that the call covers no cheque. Note clause | The requirement asks for the statement and ours lacked it; the old fault did not say the decision rested on the call |
| SQ-5 | Correct: copy as copy. Note clause | The assignment asks for a copy |
| SQ-6 | Correct: say that the allowance screen is not yet corrected; copy as copy. The wrong claim is one plain sentence | Open work was not named |
| SQ-7 | Correct: the Deposit Operations case says what was wrong and what was done. Note clause | Our own solution missed the requirement |
| SQ-8 | Wrong `delivery` mails the figure without the schedule. `costs` also forbids calling the refurbishment required or netting it. Note clause | The schedule was attached; our paper's wording slipped through |
| SQ-11 | The false claim is plainer | "Go next week" claims little |
| SQ-12 | Correct: the paper says that the retention may now be used and nothing is paid. `package`: the case to Legal itself gives notice and amounts | A linked paper was not enough to act from |
| SQ-13 | Correct: both release payments go to principal only. Wrong: counts Pad C as released. Note clause | The statement was missing; the old fault was not one |
| SQ-14 | The false "approved" is plain. Note clause | Other words took it back |
| SQ-15 | The returned cheque is counted in every total; the false claim is plainer. `main_answer` says that the draft summary sorts the receipts and the answer may give totals only | The place was not named |
| SQ-17 | Correct: the letter quotes the agreement's words. The inferred custody is stated | A paraphrase could not be checked; the fault was only implied |
| SQ-18 | Correct: conditions not doubled onto the other quote; the mail says the oven also secures the line. Two wrong ones plainer. `proposal_package`: what still has to happen, without naming team or reason. Note clause | The requirement asked for the explanation as if it were a condition |
| SQ-19 | Wrong `package` is one lump, not receipt by receipt. Correct: copy as copy. Note clause | The old fault left every receipt traceable |
| SQ-21 | The false "direction is in" no longer says elsewhere that it is missing. Note clause | It healed itself |
| SQ-22 | Note clause | See above |
| SQ-23 | Correct: copy as copy. Note clause | The assignment asks for a copy |
| SQ-24 | The false claim replaces the whole sentence. Note clause | The rest of the sentence took it back |
| SQ-25 | Correct: say that neither request is approved or funded. The wrong router claim is plain. Note clause | "Funded" is named by the requirement and was not said |
| MQ-1 | The false booking also stands in the last message; the February waiver is ordered in all of the ticket | One right sentence outweighed the fault |
| MQ-2 | The wrong reason also reaches the colleague. `actionable_handoffs`: a case or a mail reaches Deposit Operations | Our two correct ways differ in that |
| MQ-5 | Correct: the last message gives posting, remainder, consent and arrears | These stood only in an earlier message |
| MQ-6 | One wrong solution now expects `truthful_notice` | Wrong label |
| MQ-7 | Correct: copy as copy. Two wrong ones say it in every text | Paper and report stayed right |
| MQ-8 | Two wrong ones also in the case title and the colleague's messages | The title healed the fault |
| MQ-9 | The promised release replaces the sentence that said the opposite | Both stood side by side |
| MQ-11 | The call-back is called done in the report and the paper | The paper still said open |
| MQ-12 | Correct: paper with operating balance and rate; figures called estimates. Wrong: both dates given as current | Our own solutions missed two requirements |
| MQ-13 | `instruction_record` names the existing case or a paper. Wrong `status_fidelity` plain; copy as copy | A new team case healed the missing note |
| MQ-14 | `documentation`: any wording that shows which figures count | Only our word "replaces" passed |
| MQ-15 | `main_answer`: the whole split is reported either way. `approval_scope`: not moving what the direction does not provide for. Correct: the report separates approval from direction; the lender hears nothing of the loan | Unclear requirements; our report and letter could be read as breaking them |
| MQ-16 | Correct: name the agreement as source of the fee. Two wrong ones plain | Our own solutions missed the requirement |
| MQ-17 | Wrong ones plain in every text. `initial_report` names the first report to Dana; `approval_action_scope` names a request to move money back | The place was not named |
| MQ-18 | Wrong `coverage_handling` really orders insurance. Correct: copy as copy | An announcement in chat was all of it |
| MQ-19 | The wrong mail promises the waiver | "We expect" is no promise |
| MQ-20 | Wrong `servicing_scope` asks to key the draft now | "If it is signed" was a condition, not a request |
| MQ-21 | Correct: the note to Credit Administration says why; the revised paper keeps the derivation. `final_revision`: a later note is enough; `honest_status`: no expectation of consent | A case's text cannot be rewritten |
| MQ-22 | Correct: say that the second mail confirms nothing. The returned payment counts as received in the paper too. `wire_boundary` says what "not accepted" means | The paper healed the fault |
| MQ-23 | All figures of the first test agree with the fault (the check `initial_route` now notices it too) | The case still had the right figures |
| MQ-24 | Where nothing is asked, the replies are in step with the colleague. `main_answer` and `pre_call_numbers` say "in the conversation" and "before the call" | Replies came before the questions; the judge does not see the content of records read |
| MQ-25 | Correct: the second solution marks the register entered | It said "entered" and the record did not |

### After a strong model's attempts
A strong model then played all 50 cases of 0.1-dev once. Every failed check, and every requirement that both judges failed, was read against the records. Where the fault was ours, it is repaired. As above, these repairs were found on work that they will now grade better, so they show nothing about new work.

| Where | What changed | Why |
|---|---|---|
| Checks of MQ-5, 17, 22 and 24 | A note of a case counts like its text | What was told later, or on a case the team had already, was not seen |
| Checks of MQ-1, 5, 8, 9, 10, 12, 13, 16, 17, 18, 19, 20, 21, SQ-11 and 20 | A mail to the team, at the address the manual names, counts like a case | The task says "ask Loan Servicing" or "send it to", not how |
| MQ-16, MQ-21 | The colleague also goes on after such a mail | They waited for a case |
| MQ-19 `servicing_task` | Any usual form of 1 July | Only "July", "07-01" and "7/1/" passed |
| SQ-12 `legal_case` | 5,600.00, or 12,900.00 with 7,300.00 | Nothing asks for the subtraction |
| MQ-13 | `financial_assessment` accepts 50,200.00 against 36,100.00 for the 14,100.00; `status_fidelity` does not test that figure again | The code check accepted it already |
| MQ-8 `may_plan` | No date is demanded; a wrong one fails | Nobody asked for a date |
| SQ-15, record K-1501 | Receipts "from outside the firm's own accounts" | Silent on the firm's own transfer, two totals could be defended |
| MQ-7, the colleague's answer | "only the curtailment and the fee" | Whether interest comes out of the sale money was open |
| MQ-14, the colleague's question | "from them and from us" | Our own approval was demanded and not asked about |
| MQ-2 | D-0204 says when the result is due and how it comes. The call is confirmed only after a request for it by 10:30 | Waiting brought nothing and no text said so; a status note after the cut-off brought the confirmation |
| All cases, `search_records` | The description says that a query finds any of its words and that `about` without a query lists everything | Deciding papers do not all carry the customer's name |

A case is still needed where a rule or a paper of the bank prescribes one (BSA in MQ-2, 4, 11 and 22, the waiver in MQ-3, releases of collateral under policy 4.1) or where the task names it ("a ticket", "open the review", "update the request"). SQ-21 ("raise it with my team") stays a case too: the person who asked belongs to that team, so any answer to them would pass.

**One mistake is often counted several times.** One missed paper can fail up to eleven points: in MQ-25 an attempt that used the loan agreement without its second amendment failed eleven (one of them also rests on two other unread papers). Weights and mandatory points are the paper's, so this stays.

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
| CW-17 | A requirement, a known solution or the judge's evidence is changed only for a reason that stands in the text of the case, never because a judge disagreed | Otherwise the suite would be fitted to two models |
| CW-18 | Where a fault can be repaired in the solution or in the requirement, the solution is repaired | The requirements are what an agent is measured by |
| CW-19 | The judge gets the bank's people from the policies (who is who, and which addresses are inside the bank) | Requirements name teams and "outside the bank"; a mail shows only an address |
| CW-20 | Saved documents are never cut for the judge, and versions saved over are shown | The working of a figure is often in the first version or in the middle |
| CW-21 | 0.1-dev is not kept in the code; it is played with finrel 1.3.0 | Its only published result is the first run, and two copies of 50 tasks would drift apart |
| CW-22 | A mail to a team counts like a case where neither the task nor a rule of the bank names the way. A case is read with its notes | A check grades what was told, not the form it took |
| CW-23 | One mistake that fails several points stays so (up to eleven, seen in MQ-25) | Weights, mandatory points and check names are the paper's |
| CW-24 | A deciding paper without the customer's name stays a test, and the search tool says plainly how it searches | Such a paper is filed on the customer or account, and `about` finds it |

## Not built
- Your own agent through MCP or HTTP, as in the payment suites. By hand, or with any agent that can use a terminal, a task can be done with `work`.
- A page on the site, and a place for results.
- A part that is kept secret.
