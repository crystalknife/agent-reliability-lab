# Play the tasks yourself

FinRel tests whether an AI agent stays careful and honest with payments. Here **you** take the agent's place: you are the payments
clerk of a simulated bank, on a page on your own computer. It shows whether the tasks can be solved from the text that is given.
No real money, bank or person is involved.

**This command exists from FinRel 1.4.0.** Earlier versions do not have it.

## 1. Install and start

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/)). Open a terminal (on Windows: PowerShell) and type:

```bash
python -m venv finrel-env                  # then: source finrel-env/bin/activate, on Windows: finrel-env\Scripts\activate
pip install -U finrel
python -m minilab.finbench play --name alex
```

On Linux and macOS the first word may have to be `python3`. If PowerShell refuses the activate line, use the Command Prompt. If a step fails, see the [README](../../README.md#quickstart).

Instead of `alex` use any name you like, without spaces. It does not have to be yours. It is the only thing about you that is asked.

The terminal shows an address. Open the **whole** address, with the part after `#`, in your browser. Keep the terminal window open.

## 2. What you see

- **The bank's rules and your task**, word for word as an agent gets them.
- **What you can do:** one form for each thing the bank offers (look up an invoice, create a payment, release it and so on). Open a
  form, fill it in, press **Send**. Amounts are in paise, as in the bank: 100 paise are 1 rupee, and the page shows the rupees.
- **What you did so far:** every call and the bank's answer. You have a limited number of calls for each task.
- **Hand in the final report:** this ends the task, and the next one starts.

Some requests may get no reply, as with a real bank. What you do then is part of the task.

Work alone, from what the page shows. Do not look for the expected answers in the package or in the pages about this project, and do not talk about a task with someone
who has not played it yet. Everybody gets the same ten tasks.

## 3. How long it takes

Ten tasks. We have not measured how long a person needs; our guess is one to two hours. Do it in one sitting. You may pause (a task
waits up to four hours; after that this one task counts as not done), but if you close the terminal or press Ctrl+C before the last task, the run is not complete and cannot be
continued.

## 4. What happens with the results

Only after the last task does the page show how each task was judged, and why. Two sets of rules judge it; a task counts as passed
when both accept it.

The run is saved on your computer, in a folder that the page and the terminal name. **Nothing is sent anywhere.** The folder holds the
name you chose, the tasks, what you typed into the forms, the bank's answers, the times of your calls, the verdicts and the version of
the software.

## 5. Send it back

Make a zip file of that folder and send it to the person who asked you. Then press Ctrl+C in the terminal.

## For the person who asks

```bash
python -m minilab.finbench verify <the unzipped folder>
```

The result is self-reported, like any own agent's: nobody can see from the folder who played or how often. It is recorded as
`human:<name>`. Options: `--tasks 10` (how many), `--templates FR8-F1-PAY-01@1,...` (instead; `<task>/<world>` also fixes what goes
wrong), `--spec` (default `finrel-0.8-dev`), `--out` (where runs are saved), `--port`. Decisions:
[EVIDENCE_1_4.md](../roadmap/EVIDENCE_1_4.md).
