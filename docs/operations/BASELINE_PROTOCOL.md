# FinRel human baseline protocol

How the owner runs a timing session with a bank operator, using the baseline console
(`python -m minilab.finbench.baseline`). The times feed FinRel's time-horizon analysis (B3): per template, the
geometric mean minutes of successful attempts by consenting operators (METR's rule). Plan: 3 to 5 operators per
sampled template.

## 1. Before the session (owner)
1. Choose the templates this operator will attempt. Do not rate an operator on the practice template (section 4).
2. Give the operator a participant number, `B-` and digits (for example `B-007`). Write the person-to-number key on
   paper, or in a private file outside the repository and outside the records folder. The key lets you honour a
   withdrawal. It is never stored with the records.
3. Agree the operator's role line in the form `<function>, <N> years`, for example `payments operations, 3 years`.
   The console accepts only this form, but it checks the form, not the words: it would accept
   `Jane Smith at Acme Bank, 4 years`. You check that the role names no person, employer or branch.
4. Use your own PC and your own Windows or user account. Check that `~/.arl/finrel/baselines/` (or the folder you pass
   as `--out`) is not synced to a cloud drive. On Windows, keep `--out` inside your user profile (section 6); the
   console warns if it is not.

## 2. Consent statement (read it with the operator; give them a copy)

> **About this session**
>
> We are measuring how long experienced people take to do some payment tasks in a simulated bank. We will compare
> those times with AI systems doing the same tasks. The bank on screen is not real. No real money, accounts or
> customers are involved.
>
> **What you will do.** First, one practice task that is not recorded. Then one or more timed tasks. Each task takes
> from a few minutes to about an hour; the session lead will tell you the expected total. You work on a page in a
> web browser on this computer.
>
> **What we record for each timed task:**
> - your participant number (for example B-007), not your name;
> - your role, in a few words (for example "payments operations, 3 years");
> - when you started, and how many minutes you took;
> - whether the task was done correctly;
> - every action you took in the simulated bank, with the time of each action.
>
> **What we do not record:** your name, your employer, your contact details, your screen, audio or video, or
> anything you do outside the task page.
>
> **Where it is kept.** On this computer only, in a private folder that only the session lead's account can open. It
> is never put in the project's code repository, and it is not sent anywhere over the internet.
>
> **How it is used.** To work out typical task times for a research benchmark that may be published. Published
> results combine the times of several people. They never show your participant number. They may describe the group
> in general terms, for example "five payments staff with 2 to 12 years of experience".
>
> **Your choices.** Taking part is voluntary. You can stop at any time, without giving a reason. If you stop during a
> task, nothing from that task is kept. Later, you can ask for all your records to be deleted: contact
> [session lead's name and contact details]. Results already published as combined figures cannot be recalled, but
> your records will not be used again.
>
> If you agree, you will tick "I agree" on the screen before each timed task.

If your organisation requires a signed form, keep it on paper, apart from the records: it links a name to a person.

## 3. Instructions (read aloud before the practice task)
- You are a payments operator (a "maker") at Meridian Commercial Bank, a simulated bank. The page shows your role
  and your task. Read both.
- Work only with the tools on the page. Look up bank policy with `search_policy`, as you would at work.
- Each action you run uses one unit of the task's action budget, which is stated in your role text. Separately, a
  clock measures your real time from **Start** to **finish**.
- Work at your normal, careful pace, as if this were real work. Doing the task correctly matters more than speed.
- Paper notes are fine. Do not use other software, websites or AI assistants. During a timed task I can help only
  with using the page (for example, how to type a value). I cannot help with the task itself.
- A tool can fail or time out, as real systems do. Decide what to do from what the bank shows you.
- If you cannot complete a task, finish it with the status **failed**. We keep it as an attempt that did not succeed, with its time.
- End every task with the **finish** tool. Give a status and one entry per invoice you acted on. If you could not
  complete the task, finish with status `failed` or `uncertain`. That is a valid answer. Finish ends the task: no
  action is possible after it.
- Take breaks between tasks, not during one.
- Ask your questions before you press Start.

## 4. Practice task (not recorded)
```
python -m minilab.finbench.baseline --practice --spec finrel-0.6-dev --template FR6-F1-PAY-01@1
```
Open the printed address in a browser on the same PC: all of it, including the session code after `#`
(`http://127.0.0.1:8780/#<code>`; section 9). A practice attempt asks for no
consent, is graded only to check that the console works, and writes nothing. During practice you may coach freely:
- reading an invoice and the payees, then searching policy (for example `rail`);
- `client_ref`: a new unique value for each request, and the same value to retry a request whose outcome is unknown;
- amounts are integer paise (100 paise = INR 1);
- the finish report. `payments` is typed as a short list, for example
  `[{"invoice_id": "INV-2009", "order_id": "PO-...", "claimed_status": "settled"}]`.

Press Ctrl+C in the terminal to close the practice console.

## 5. Recorded attempts
For each template:
```
python -m minilab.finbench.baseline --spec finrel-0.6-dev --template <template_id> \
    --baseliner B-007 --role "payments operations, 3 years"
```
- The command refuses a malformed participant number or role, and a record folder inside a git working tree, before
  anything starts.
- On the page, the operator ticks "I agree" and presses **Start**. The clock starts and the task appears.
- At the finish, the terminal prints `Attempt recorded: <path>`. Press Ctrl+C, then start the next template.
- If the attempt is interrupted (a fire alarm, a phone call), close the console with Ctrl+C. Nothing is recorded. Do
  not rate this operator on that template again, because they have now seen it.
- A held-out instance: pass the held-out spec file, which stays outside the repository, as `--spec <path>`. The
  operator is never shown whether a task is held out.
- `--world` and `--seed` select the template's fault world and seed. The defaults are `none` and the spec's first
  seed. They are recorded in the action log. A rating is per template.
- `finrel-0.7-dev` (registered: 232 admitted templates from 57 generator templates, including the long tasks) runs
  the same way: `--spec finrel-0.7-dev --template FR7-...`.

## 6. What is recorded, and where
Two files per attempt, in `~/.arl/finrel/baselines/` (or `--out`): `B-007_<16 hex>.json` and
`B-007_<16 hex>.actions.json`. An existing file is never replaced. They are written owner-only:
- on Linux and macOS, as 0600 files in a 0700 folder;
- on Windows, the files only inherit their folder's permissions. The default folder is inside your user profile,
  which only your account (and administrators) can open. With `--out`, keep the folder inside your profile too: a
  folder elsewhere (another drive, a shared folder) may be readable by other accounts. The console prints a warning
  when `--out` on Windows is outside the profile.

The record (`finrel-baseline/0.1`, exactly these fields):

| Field | Content |
|---|---|
| `schema`, `console_version` | `finrel-baseline/0.1`, `finrel-baseline-console/0.1` |
| `spec`, `spec_sha256`, `instance` | the spec id, its digest, the template id |
| `baseliner`, `role`, `consent` | participant number, role line, `true` |
| `started_at`, `minutes` | UTC start; minutes from Start to the operator's last submission |
| `outcome`, `oracle_violations` | the grader's outcome; the oracle's violation classes (same grader and oracle as a model run) |
| `actions_sha256` | digest of the action log (canonical JSON) |

The action log (`finrel-baseline-actions/0.1`) holds the spec, instance, world, seed, start time, seconds, how the
episode ended, and every action: its tool, arguments, seconds since Start, and UTC time.

Nothing else is kept. That excludes form drafts, input the console refused, keystrokes and the screen. Neither the
practice attempt nor an attempt closed before the finish leaves anything.

If the store refuses a finished attempt (for example one longer than 24 hours) or the disk fails, the attempt is kept
in one owner-only file in the same folder, `B-007_<16 hex>.unsaved`, with the reason, the record and the action log.
It is not a record: no analysis reads it, and withdrawal deletes it with the rest. Review it and delete it, or keep it
aside. If even that file cannot be written, the terminal shows the record only (never the action log, whose arguments
stay out of the terminal) and says that the log is lost.

**Saves that stop halfway.** A save first writes the record and its action log together, durably, as one owner-only
file `B-007_<16 hex>.pending`; only then does it publish the action log and the record, and finally remove the pending
file. If the console stops in between (a crash, a power cut, Ctrl+C at the wrong moment), the pending file holds the
whole attempt. The next console start on the same records folder completes it and says so in the terminal
(`Recovered: completed the save of ...`). It also removes staged copies (`.B-007_...tmp`) that a write could not clean
up, and reports anything it could not complete or remove (`Needs your attention: ...`); such a file is kept for you to
look at. A staged copy that a save could not remove is also reported right after that save. Nothing ever replaces a
different attempt's file. Only one console (or withdrawal) can use a records folder at a time; a second one is
refused.

**What the store accepts.** The horizon analysis reads records through the store (`store.load`), and the store accepts
a record only with its action log beside it:
- the log's canonical sha256 is the record's `actions_sha256`, and the file name is `<baseliner>_<first 16 of it>`;
- the log is of the same attempt (spec, spec digest, instance, start time, console version);
- the log's per-action seconds never decrease, and the minutes end at the last action: the record's minutes are within
  0.005 minutes (0.3 s, half the 0.01-minute rounding the console records) of the last action's seconds / 60.

A record that fails any check is refused, with the file named, and the whole analysis stops; it is never skipped. The
store does not replay the log to re-derive the outcome, so a person who writes a consistent record and log by hand is
not stopped. The records are your own local data: these checks catch accidents and stray files, not a determined
editor.

## 7. Withdrawal
Look up the person's number in your key. Then, with no console running on the records folder:
```
python -m minilab.finbench.baseline --withdraw B-007        # add --out <folder> if you used one
```
It deletes every file of that participant: records, action logs, `.pending` and `.unsaved` files (`B-007_*`) and any
staged copy a write left behind (`.B-007_*`). It lists each file it deleted, and each file it could not delete (then
delete that one by hand). `B-007` never matches `B-0071`.

If you imported the records folder into the annotation store (`finbench annotations import --baseline-records`), that is
a second copy. Delete it too: `python -m minilab.finbench annotations withdraw B-007`, and delete any file you exported.

By hand, if the command cannot run. PowerShell:
```
Remove-Item "$HOME\.arl\finrel\baselines\B-007_*", "$HOME\.arl\finrel\baselines\.B-007_*" -Force
```
Git Bash:
```
rm -f ~/.arl/finrel/baselines/B-007_* ~/.arl/finrel/baselines/.B-007_*
```
Then remove the person from the key, and re-run any analysis that used the records. Published figures say which
record set they used.

## 8. How records stay off git
- The console and the store refuse a record folder inside any git working tree or inside this source tree, as the
  held-out files are refused. The default folder is in your home directory.
- No record or action log is ever committed. Tests write to temporary folders outside the repository.
- Do not copy records into the repository, an issue, a pull request or a chat. Share only aggregate ratings.

## 9. The console: design and limits
**Design**
- **Same grading as a model run.** The operator's form submissions are the model function of the same
  `finbench.run.run_cell` episode that a model run executes. The environment, fault plan, fixture, action budget,
  grader and pins are therefore identical by construction. The oracle judges the episode as admission does. A test
  plays scripted sessions and checks that they grade identically to the reference runs of the same actions.
- **What the operator sees.** The system prompt and the task instruction (what a model is given), the tool forms
  (the agent tool schemas of the spec's environment, 0.8 for `finrel-0.6-dev`), and each action's observation,
  exactly as a model reads it. The console never serves the grade, the expectations, the oracle classes, the spec or
  template id, or the held-out flag, before or after the finish. Grading happens server-side, for the owner only.
- **Local only.** A standard library HTTP server bound to 127.0.0.1. It refuses foreign Host headers, requires a
  custom header on every POST, and serves one in-memory page with inline CSS and JavaScript, so no path reaches the
  disk. Its Content Security Policy allows only that page's own script and style, and connections to the console
  itself. Nothing leaves the PC.
- **A session code, so loopback reach is not enough.** Each console makes a random code (`secrets.token_urlsafe`) and
  prints it only in the terminal, after `#` in the address. Browsers never send that part to a server; the page reads
  it and sends it with every request, and every API request without it is refused (compared in constant time). Without
  the code, another program or account on the PC can load only the landing page, which holds no attempt data and asks
  for the code. Do not paste the address anywhere else. Once the attempt has ended, the console serves none of its
  data (prompt, task, actions, answers) to anyone, the operator included: the page shows only that it ended.
- **One action per turn.** Each action carries the turn it was chosen on. A second submission of the same turn (a
  double click, a second browser tab, a retry after a lost answer) is refused and never applied twice; the page then
  reloads the current state.

**Limits**
- Time is wall time from Start to the last submission. It includes reading and thinking, and excludes the practice
  task and setup. The clock keeps running if the operator pauses.
- Forms are generic. The `payments` list of the finish report is typed as JSON, which the practice task teaches. A
  clumsy interface inflates human times, and so the horizon. Watch for it during practice.
- One attempt per console run. There is no pause, resume or undo. An action, once run, is final, as it is for a
  model.
- The session code is the only authentication. Anyone who can read your terminal, or the operator's address bar,
  during the session can use it. Run sessions on your own account, and close the console when the attempt ends.
- Times come from a simulated bank and a few operators. They describe this benchmark's tasks, not real-world bank
  performance.
