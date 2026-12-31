# Asking bank practitioners

How to get the tasks and the severity weights checked by people who know payment work. They get one HTML file, answer in their own
browser, and send one small file back. Nothing is installed, and the page sends nothing. **No practitioner has been asked yet.** The
decisions behind this are in [PRACTITIONER_KIT.md](../roadmap/PRACTITIONER_KIT.md).

**Or with a website:** the same questions, and the answers arrive in your Google Drive by themselves. Setup: [REVIEW_SITE.md](REVIEW_SITE.md). Who
qualifies, the numbers for people, and what may be said are the same. The difference: the website asks for a name, which can be the bank's.
It is only in your Drive.

## 1. Who qualifies

- Somebody who has worked with real payments, for at least a year: payments operations, trade finance, treasury operations, reconciliation,
  payment risk, compliance or audit. In India, if possible: the suite uses NEFT, RTGS and UPI.
- No conflict of interest: not paid by, an owner of, or employed by a company whose agent is evaluated, or by its competitor (the draft
  [governance rules](../product/GOVERNANCE.md), section 2). Ask before you send the file.
- **At least two people**, who do not see each other's answers. Better from different banks or fields.
- Not somebody who will label episodes later: the page shows the expected results.

## 2. What you do

**Make the file once** and send the same one to everybody. An existing file is never replaced.

```bash
python -m minilab.finbench annotations kit --out D:/review/finrel-review.html
```

Look at it yourself first. Then send it with one of the texts in section 7. Many bank mail systems remove HTML attachments: ask for a
private address, or send a link to the file in your own cloud storage. An iPhone shows only a preview of such a file, in which nothing can
be saved; the page says so. A computer is best.

**Give each person a number** (`A-` and digits) and a role line, `<field>, <N> years`. Keep the list of who has which number on paper, not
on the PC. The number and the role are not in the file, because you give them when you import it. Check that the role names nobody.

**When an answer comes back**, save the file outside git and import it:

```bash
python -m minilab.finbench annotations import --answers D:/review/a-007.json --annotator A-007 --role "payments operations, 3 years"
```

- It goes into the private store of [ANNOTATIONS.md](ANNOTATIONS.md) (`~/.arl/finrel/annotations.sqlite`, or `--store FILE`), like answers
  from the review page. Back up the store, then delete the file and the mail.
- The same file again adds nothing. Under another number it is refused.
- A newer file from the same person adds what is new, and stores a changed answer beside the old one as a correction.
- A file that is damaged, holds an answer that is not allowed, or is about another version of the suite is refused whole (exit code 2).
  Ask the person to save it again. Nobody can see whether an allowed answer was edited on the way: if one surprises you, ask.

**Read the answers.** The export with notes is private:

```bash
python -m minilab.finbench annotations export --out D:/review/answers.jsonl --with-notes
```

`task_validity` rows are the task reviews, `severity_weights` rows the numbers for the five kinds of mistake.

## 3. What the page asks, and how long it takes

| Part | What | Time |
|---|---|---|
| 1 | The bank's rules, and 16 tasks: one for each main kind of task, one of them on a bank that takes no reference. "Is this what a real operator would do?" Yes, no, or with changes, and a note | about 35 minutes |
| 2 | How serious is each of the five kinds of mistake? One number each | about 5 minutes |
| 3 | The other 55 tasks, only for those who have time | about 145 minutes |

**Parts 1 and 2 are the short version, about 40 minutes.** Ask for that. Everything can be left out or done later, and unfinished answers
can be sent too.

The times are an estimate and nobody has measured them: the words of each part at 200 a minute, half a minute for each answer, rounded up
to five minutes. Ask the first person how long it took, and correct the invitations.

The suite is `finrel-core-1`, the frozen suite ([CORE_1.md](../roadmap/CORE_1.md)): 71 tasks on the harder bank, and the page shows all of them. Part 1 has the first task of
15 of its 24 families, and the first task on the bank that takes no reference. The other nine families ask a question that one of these already asks, so they are in part 3. `--spec` makes the page for another public suite,
for example `finrel-0.8-dev`.

## 4. What practitioners are told

The page says it, and you should not promise more:

- We made the tasks, the rules and the judgment ourselves. We want them checked. "No" helps as much as "yes".
- The page sends nothing. The answers stay in the browser until the person saves the file and sends it.
- The answers are kept under a number, with a role line. Name, employer and notes are not published.
- No personal or customer data in the notes, and nothing confidential about a real bank.
- They can have everything deleted at any time.

**To delete it:** `annotations withdraw A-007`, then the answers file, the mail, exports and backups by hand.

## 5. When people disagree

- **Everything is kept.** Each person's answers stay as they are. Nothing is averaged, and nobody is asked to agree with another.
- **A "no" or "with changes" from one person is enough to look at the task.** Read the note, and ask what they would do instead.
- **Two people say opposite things:** ask a third, without telling them what the others said. Banks differ, so both can be right. Then
  the task needs a clearer rule, or a sentence that says this is Meridian's own rule.
- **A task that is wrong** changes only in a new version of the suite. A released one never changes. Until then, name the problem in the
  suite's limits.
- **The severity weights** are proposals and change no published result. Look at the proportions, not the numbers. New weights need the
  owner's decision and a new version.

## 6. What may be said in public

Before a review has taken place: nothing, except that practitioners have not reviewed the tasks yet.

After it, only what happened, with real counts and the disagreements, and only if each person agreed to be counted:

> `<n>` bank practitioners (`<fields>`) read `<k>` of the 71 tasks of finrel-core-1 in `<month and year>`. They found `<j>` of
> them unrealistic or in need of changes: `<which, and what was done>`.

- Never "validated", "approved" or "certified by bankers", and never a bank's name.
- Never a person's name or a quote from a note, unless that person agreed in writing to exactly that text.
- Say which part was read. Sixteen tasks are not the suite.
- The report's sentence "Bank practitioners have not reviewed them yet" (`OWN_SUITE` in `validation_report.py`) changes only then, and by the
  owner's decision.

## 7. Texts to copy

Nothing is sent by the tool. Fill in what is in brackets, and say truthfully whether you pay for it.

**Email**

> Subject: 40 minutes of your payments experience?
>
> Dear [name],
>
> I am building FinRel, an open test for AI agents that do payment work in a simulated bank. It checks whether an agent stays careful when
> something goes wrong, for example when the bank's answer to a payment is lost.
>
> The tasks were made without a banker, and I need people who know real payment operations to tell me where they are wrong. Would you look at 16
> tasks and say for each one: is this what a real operator would do? There are also five numbers to give, on how serious each kind of
> mistake is. I expect about 40 minutes. You can stop at any time and send what you have.
>
> You get one HTML file that opens in your browser. It installs nothing and sends nothing. You save your answers as a file and send it
> back to me. I keep them under a number, and I do not publish your name, your employer or your notes. Everything in it is invented:
> please do not add anything confidential from your work.
>
> [It is unpaid.] If you would like to help, please tell me your field and how many years you have worked in it, whether you work for or
> own part of a company that makes AI agents, and an address where an HTML file can reach you.
>
> Thank you,
> [your name]
> https://github.com/crystalknife/agent-reliability-lab

**LinkedIn** (under 300 characters, so that it fits a connection request)

> Hello [name], I am building an open test for AI agents that do bank payments, and I need people from payment operations to tell me where
> my tasks are unrealistic. About 40 minutes, in your browser, nothing published about you. [Unpaid.] May I send you the details?
