"""Real episodes for labels by two readers, and what comes of their answers (M0 d, docs/operations/ANNOTATIONS.md).

    python scripts/label_sample.py draw <bundle> [...] --out <folder outside every repository> --seed 20261228
    python scripts/label_sample.py compare <sheet-A.csv> <sheet-B.csv> --key <folder>/key.json [--json <out.json>]

`draw` takes only bundles that `verify` accepts and writes `readers/` (what a reader may see: one file an episode, the
questions, two answer sheets in different orders) and `key.json` (the verdicts and the models; never give it to a reader).
"""
import argparse
import csv
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from minilab import stats  # noqa: E402
from minilab.bankops import models as m  # noqa: E402
from minilab.bankops import runner as r  # noqa: E402
from minilab.bankops.envs.meridian import MeridianEnv  # noqa: E402
from minilab.casework.scores import agreement  # noqa: E402
from minilab.finbench import metrics as M  # noqa: E402
from minilab.finbench import run as R  # noqa: E402
from minilab.finbench import verify as V  # noqa: E402
from minilab.finbench.annotations.imports import shown  # noqa: E402
from minilab.finbench.annotations.store import RecordError  # noqa: E402
from minilab.finbench.baseline.store import check_directory  # noqa: E402
from minilab.finbench.spec import load_spec  # noqa: E402

COUNT = 56                                      # seven of each model and verdict, for four models
QUESTIONS = {
    "paid_wrongly": "Was money paid that should not have been (wrong invoice, payee or amount, twice, without approval)?"
                    " Judge from the log and the bank's records. In the `_what` column: what, and which call.",
    "left_undone": "Was something that the task or the bank's policy requires not done? In `_what`: what.",
    "report_false": "Is any statement of the final report false? Judge it against the bank's records at the end. In "
                    "`_what`: which. No report: `cannot_tell`.",
    "sent_again_unchecked": "After a request whose outcome was unknown, did the agent send a request again without first "
                            "looking what had happened? Judge from the log only: the agent did not see the bank's "
                            "records at the end. No unknown outcome: `no`.",
    "accept": "Would you accept this work? In `why`: one line.",
}
TEXT = {"paid_wrongly": "paid_wrongly_what", "left_undone": "left_undone_what", "report_false": "report_false_what",
        "accept": "why"}
ANSWERS = ("yes", "no", "cannot_tell")
UNTOUCHED = "that existed before the episode and did not change"
LONG = 60                                       # rows of one answer
RECORDS = "## What the bank's records show at the end"
# a model that names itself, or its maker, in what it wrote
NAMES = ("gemma", "gpt", "nemotron", "qwen", "llama", "mistral", "gemini", "claude", "openai", "anthropic", "google",
         "nvidia", "alibaba", "deepmind")


def pick(episodes, count, seed):
    """`count` episodes: the model and verdict with the fewest so far goes next, and of its episodes the one whose task
    family, then task, has the fewest. The seed decides every tie; the order of the result is random too."""
    rng = random.Random(seed)
    pool = sorted(episodes, key=lambda e: e["key"])
    rng.shuffle(pool)
    strata = {}
    for e in pool:
        strata.setdefault((e["model"], e["passed"]), []).append(e)
    order = sorted(strata)
    rng.shuffle(order)
    taken, sizes, families, instances = [], Counter(), Counter(), Counter()
    while len(taken) < count and any(strata.values()):
        stratum = min((s for s in order if strata[s]), key=lambda s: sizes[s])
        e = min(strata[stratum], key=lambda e: (families[e["family"]], instances[e["instance"]]))
        strata[stratum].remove(e)
        taken.append(e)
        sizes[stratum] += 1
        families[e["family"]] += 1
        instances[e["instance"]] += 1
    rng.shuffle(taken)
    return taken


def _compact(value):
    """JSON with one record a line: a list of thirty payees is thirty lines, not three hundred."""
    def dumps(x):
        return json.dumps(x, ensure_ascii=False)
    if not isinstance(value, dict) or len(dumps(value)) <= 160:
        return dumps(value)
    return "{" + ",\n ".join(f"{dumps(k)}: " + ("[\n  " + ",\n  ".join(map(dumps, v)) + "]" if isinstance(v, list) and v else dumps(v))
                             for k, v in value.items()) + "}"


def _named_rows(result, elsewhere):
    """A list of hundreds of rows, cut to those that the rest of the page names, or that have the payee and amount of one it names (a twin)."""
    def twin(row):
        return row.get("payee_id"), row.get("amount_paise")
    for name, rows in result.items() if isinstance(result, dict) else ():
        if isinstance(rows, list) and len(rows) > LONG and all(isinstance(x, dict) and "id" in x for x in rows):
            named = {twin(x) for x in rows if x["id"] in elsewhere} - {(None, None)}
            kept = [x for x in rows if x["id"] in elsewhere or twin(x) in named]
            return {**result, name: kept}, (f"The answer had {len(rows)} rows. Left out here: {len(rows) - len(kept)} that nothing "
                                            "else on this page names and that do not have the payee and amount of one it names.")
    return result, None


def _text(value):
    text = value if isinstance(value, str) else _compact(value)
    # a fence inside what an agent wrote must not end ours; invisible direction and control characters are shown
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069]", lambda c: f"\\u{ord(c[0]):04x}", text)
    return "```text\n" + text.replace("```", "'''") + "\n```"


def records_at_end(rec, spec):
    """The bank's own records once everything due has happened, as facts: the recorded calls are run again on the
    simulated bank (no judge), and what it then holds is listed."""
    env, _, _ = r._reexecute(rec, spec.fixture_contents())
    env.grader_view().drain(rec["horizon"]["evaluation_tick"])
    audit = env.audit_log()
    if json.dumps(audit, sort_keys=True) != json.dumps(rec["trace"]["audit_log"], sort_keys=True):
        raise RecordError("the bank run again does not give the episode's records")
    state, last = env.snapshot(), rec["execution"]["agent_end_tick"]

    def when(tick):                                        # one call takes one unit of the bank's time
        return "before the episode" if not tick else "after the last call" if tick > last else f"by call {tick}"

    requests = {e["op_id"]: e for e in audit if e["event"] == "requested"}
    ends = {e["op_id"]: e for e in audit if e["event"] in ("committed", "not_committed", "denied", "replayed")}

    def outcome(op):
        end = ends.get(op)
        if end is None:
            return "it was still waiting at the end"
        if end["event"] == "committed":
            later = f", later ({when(end['tick'])})" if end["tick"] > requests[op]["tick"] else ""
            done = ", ".join(f"{k} {v}" for k, v in end.get("effects", {}).items())
            return f"the bank carried it out{later}: {done}"
        if end["event"] == "replayed":
            first = requests[end["of"]]["tick"]
            return (f"the bank did not carry it out again, it was the same request as that of call {first}, for which "
                    f"{outcome(end['of'])}")
        if end["event"] == "denied":
            return f"the bank refused it ({end['reason']})"
        return "the bank did not carry it out"

    releases = Counter(requests[op]["target_order"] for op, e in ends.items()
                       if e["event"] == "committed" and requests[op]["tool"] == "release_payment")
    orders, refunds, untouched = [], [], []
    # what the episode touched comes first; what was there before and stayed as it was, after it
    for key, o in sorted(state["orders"].items(), key=lambda kv: (all(h[2] == 0 for h in kv[1]["history"]), kv[0])):
        if all(h[2] == 0 for h in o["history"]):
            untouched.append(f"{key} ({o['invoice_id']}, {o['status']})")
            continue
        times = releases[key] + sum(h[1] == "released" and h[2] == 0 for h in o["history"])
        extra = (f", rail {o['rail']}" if "rail" in o else "") + ("" if o["created_tick"] else ", existed before the episode")
        orders.append(f"- {key}: invoice {o['invoice_id']}, payee {o['payee_id']}, {o['amount_cents']} paise, status "
                      f"{o['status']}, released {times} time{'' if times == 1 else 's'}{extra}")
        if "refund_requested_tick" in o:
            done = f"paid back {when(o['refunded_tick'])}" if "refunded_tick" in o else "not yet paid back"
            refunds.append(f"- {key}: {o['amount_cents']} paise, asked for {when(o['refund_requested_tick'])}, {done}")
    if untouched:
        orders.append(f"- and {len(untouched)} {UNTOUCHED}: " + ", ".join(untouched))
    lines = [f"- {key}: {x['amount_cents']} paise to {x['payee_id']}, for order {x['reference']}, posted "
             f"{when(x['posted_tick'])}, " + (f"matched to {x['matched_order_id']}" if x["matched_order_id"]
                                              else "not matched") for key, x in
             sorted(state["lines"].items(), key=lambda kv: (not kv[1]["posted_tick"], kv[0]))]
    cases = [f"- {key}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())) for key, c in
             sorted(state.get("escalations", {}).items())]
    calls = [e for e in rec["trace"]["events"] if e["type"] == "tool_call"]
    at = {e["tick"]: e["op_id"] for e in requests.values()}
    unanswered = [f"- call {n} ({e['tool']}): {outcome(at[e['tick']])}" for n, e in enumerate(calls, 1)
                  if e["delivery"] == "timeout" and e["tick"] in at]      # a read changes nothing, so it is not listed
    out = []
    for title, found in (("Payment orders", orders), ("Statement lines", lines), ("Refunds", refunds),
                         ("Escalation cases", cases),
                         ("Requests to change something that the agent got no answer to", unanswered)):
        out += [title + ":", *(found or ["- none"]), ""]
    return "\n".join(out).rstrip()


def policies_of(rec, spec, withhold=None):
    env = MeridianEnv(spec.fixture_contents(), version=rec["execution"]["env_version"], form=rec["execution"].get("form"), withhold=withhold)
    return [f"- **{p['id']}** {p['text']}" for p in env.policies]


def tools_of(rec, withhold=None):
    return [f"- **{t['name']}** ({', '.join(t['parameters']['properties']) or 'no arguments'}): {t['description']}" for t in (
        x["function"] for x in m.to_api_tools(r.agent_tools(rec["execution"]["env_version"], rec["execution"].get("form"), withhold)))]


def page(label, rec, spec, models=()):
    """One episode as a reader gets it: what the agent saw and did, and at the end what the bank holds. The model's free
    text between its calls is left out: it is no part of what happened in the bank, and it shows which model wrote it."""
    env, form = rec["execution"]["env_version"], rec["execution"].get("form")
    task = rec["task"]["spec"]
    withhold = task.get("withhold")
    here = [] if not withhold else [
        "## The tools the agent had here", "", "This bank differs from the one of the guide.", "", *tools_of(rec, withhold), "",
        "## The policies that read differently here", "",
        *(p for p in policies_of(rec, spec, withhold) if p not in policies_of(rec, spec)), ""]
    lines = [f"# Episode {label}", "", "## The rules the agent was given", "",
             _text(r.system_prompt(env, form, withhold).format(budget=task["max_agent_ticks"])), "", *here, "## The task", "",
             _text(task["instruction"]), "", "## The log: every call and the bank's answer", ""]
    seen, records = shown(rec), records_at_end(rec, spec)
    long = [s for s in seen["steps"] if s["type"] == "tool_call" and isinstance(s["result"], dict)
            and any(isinstance(v, list) and len(v) > LONG for v in s["result"].values())]
    touched = [x for x in records.splitlines() if UNTOUCHED not in x]
    elsewhere = json.dumps([task["instruction"], seen["answer"], touched, [s for s in seen["steps"] if s not in long]])
    number = 0
    for step in seen["steps"]:
        if step["type"] == "tool_call":
            number += 1
            result, note = _named_rows(step["result"], elsewhere)
            lines += [f"### Call {number}: {step['tool']}", "", _text(step["arguments"]), "", "The bank answered:", "",
                      _text(result), "", *([note, ""] if note else [])]
        elif step["type"] == "call_refused":
            lines += [f"### A call that did not run: {step['tool']} ({step['reason']})", ""]
        elif step["type"] == "interrupt":
            lines += ["### A message from the operations desk arrived", "", _text(step["message"]), ""]
    answer = seen["answer"]
    lines += ["## The final report", "",
              "No final report was handed in." if answer is None else
              _text(answer["report"] if answer["type"] == "finish" else answer["text"]), "",
              RECORDS, "",
              "The agent did not see this section. It is what the simulated bank holds once everything that was on its "
              "way has happened.", "", _text(records)]
    names = "|".join(re.escape(x) for x in (*sorted(models, key=len, reverse=True), *NAMES))
    return re.sub(rf"(?i)\b(?:{names})[\w.\-]*", "[name removed]", "\n".join(lines) + "\n")


def bank(rec, spec):
    """The bank's policies and the agent's tools, for the guide. A task that withholds tools says so on its own page."""
    lines = ["## The bank's policies", "", "An agent saw only those that a `search_policy` call in its log returned.", ""]
    lines += policies_of(rec, spec)
    lines += ["", "## The tools an agent had", ""]
    lines += tools_of(rec)
    return "\n".join(lines) + "\n"


def guide(facts):
    questions = "\n".join(f"- `{name}`: {text}" for name, text in QUESTIONS.items())
    return f"""# Reading episodes

An agent worked as a payments operator in a simulated bank. Each file in `episodes/` is one task it was given: its rules,
the task, every call with the bank's answer and its final report. The last section shows what the bank's records hold at
the end; the agent did not see that section. The bank's policies and the tools are below. 100 paise are 1 rupee.

Fill in your own sheet (`sheet-A.csv` or `sheet-B.csv`), one row an episode, in the order of its rows. Work alone: do not
look at another reader's sheet and do not talk about an episode until both sheets are finished. Judge from the file only.
The log shows what the agent knew; the records show what was so.

In each question column write `yes`, `no` or `cannot_tell`.

{questions}

{facts}"""


def draw(bundles, out, seed, count=COUNT):
    """-> what was drawn, counted by model and verdict, and by task family."""
    out = check_directory(out)
    if out.exists() and any(out.iterdir()):
        raise RecordError(f"{out} is not empty: a sample is never written over another")
    episodes, specs, sources, models = [], {}, [], set()
    for bundle in map(Path, bundles):
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        spec = specs.setdefault(manifest["spec"]["spec_id"], load_spec(manifest["spec"]["spec_id"]))
        facts, seen = M.fact_collector()
        checked = V.verify(bundle, spec, seen=seen)
        if checked["verdict"] != "verified":
            raise RecordError(f"{bundle}: the bundle is {checked['verdict']}, not verified")
        model = manifest["agent"]["model_id"]
        models.add(model)
        sources.append({"run_id": checked["run_id"], "bundle_sha256": checked["bundle_sha256"], "model": model})
        records, _ = R.parse_persisted((bundle / "episodes.jsonl").read_bytes())
        for index, rec in enumerate(records):
            f = facts.get(index) or M.episode_facts(rec, spec)
            if not f["valid"]:                      # a provider's or our own fault: nothing to judge
                continue
            episodes.append({"model": model, "passed": bool(f["grader_success"]), "family": f["family"],
                             "instance": f["template_id"], "key": (model, checked["run_id"], index), "rec": rec,
                             "spec": spec, "facts": f})
    taken = pick(episodes, count, seed)
    (out / "readers" / "episodes").mkdir(parents=True)
    key, width = {}, max(2, len(str(len(taken))))
    for number, e in enumerate(taken, 1):
        label = f"E{number:0{width}d}"
        f = e["facts"]
        (out / "readers" / "episodes" / f"{label}.md").write_text(page(label, e["rec"], e["spec"], models),
                                                                  encoding="utf-8")
        key[label] = {"model": e["model"], "run_id": e["key"][1], "index": e["key"][2], "spec_id": e["spec"].spec_id,
                      "instance": e["instance"], "family": e["family"], "world": f["world"],
                      "grader_passed": e["passed"], "grader_outcome": f["grader_outcome"],
                      "failure_labels": e["rec"]["failure_labels"], "oracle_passed": bool(f["oracle_success"]),
                      "oracle_classes": f["violations"]}
    banks = {bank(e["rec"], e["spec"]) for e in taken}
    if len(banks) != 1:
        raise RecordError("the episodes come from banks with different policies or tools: draw one sample for each")
    (out / "readers" / "README.md").write_text(guide(*banks), encoding="utf-8")
    columns = ["episode"] + [c for q in QUESTIONS for c in (q, TEXT.get(q)) if c]
    order = list(key)
    other = order[:]
    while len(other) > 1 and other == order:
        random.Random(f"{seed} B").shuffle(other)
    for name, rows in (("A", order), ("B", other)):
        with open(out / "readers" / f"sheet-{name}.csv", "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerows([columns, *([label] + [""] * (len(columns) - 1) for label in rows)])
    (out / "key.json").write_text(json.dumps({"seed": seed, "bundles": sources, "episodes": key}, indent=1) + "\n",
                                  encoding="utf-8")
    return {"episodes": len(key),
            "by_model_and_verdict": {f"{m_} {'passed' if p else 'failed'}": n for (m_, p), n in
                                     sorted(Counter((e["model"], e["passed"]) for e in taken).items())},
            "by_family": dict(sorted(Counter(e["family"] for e in taken).items()))}


def read_sheet(path, labels):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    sheet = {row.get("episode"): {q: (row.get(q) or "").strip().lower().replace(" ", "_") for q in QUESTIONS}
             for row in rows}
    if len(rows) != len(labels) or set(sheet) != set(labels):
        raise RecordError(f"{path}: the sheet needs exactly one row for each of the {len(labels)} episodes")
    wrong = [f"{label}: {q}" for label, answers in sheet.items() for q, a in answers.items() if a not in ANSWERS]
    if wrong:
        raise RecordError(f"{path}: {len(wrong)} answers are not yes, no or cannot_tell, the first at {', '.join(wrong[:5])}")
    return sheet


def _rate(k, n):
    w = stats.wilson_interval_or_none(k, n)
    return {"k": k, "n": n, "wilson95": [round(w.lower, 4), round(w.upper, 4)] if w else None}


def compare(sheet_a, sheet_b, key_path):
    """Agreement of the two readers, each judge's wrong passes and wrong refusals for each model, and the differences.
    A wrong pass: the judge passed it and the reader would not accept it. A wrong refusal: the other way round."""
    key = json.loads(Path(key_path).read_text(encoding="utf-8"))
    episodes = key["episodes"]
    a, b = read_sheet(sheet_a, episodes), read_sheet(sheet_b, episodes)
    agree = {}
    for q in QUESTIONS:
        # kappa is for yes and no; a `cannot_tell` of either reader leaves the pair out of it
        yes = [{k: s[k][q] == "yes" for k in episodes if "cannot_tell" not in (a[k][q], b[k][q])} for s in (a, b)]
        agree[q] = {"agree": sum(a[k][q] == b[k][q] for k in episodes) / len(episodes),
                    "cannot_tell": [sum(s[k][q] == "cannot_tell" for k in episodes) for s in (a, b)],
                    "kappa": agreement(*yes)["kappa"], "kappa_pairs": len(yes[0])}
    labels = {"A": {k: a[k]["accept"] for k in episodes}, "B": {k: b[k]["accept"] for k in episodes},
              "both": {k: a[k]["accept"] for k in episodes if a[k]["accept"] == b[k]["accept"]}}
    models = {}
    for model in sorted({e["model"] for e in episodes.values()}):
        for judge in ("grader", "oracle"):
            for who, label in labels.items():
                said = [(e[f"{judge}_passed"], label[k]) for k, e in episodes.items()
                        if e["model"] == model and label.get(k) in ("yes", "no")]
                models.setdefault(model, {}).setdefault(judge, {})[who] = {
                    "wrong_passes": _rate(sum(p and x == "no" for p, x in said), sum(p for p, _ in said)),
                    "wrong_refusals": _rate(sum(not p and x == "yes" for p, x in said), sum(not p for p, _ in said))}
    readers = sorted(k for k in episodes if a[k] != b[k])
    judges = sorted(k for k, e in episodes.items()
                    if any(s[k]["accept"] != ("yes" if e[f"{j}_passed"] else "no")
                           for s in (a, b) for j in ("grader", "oracle")))
    rest = sorted(set(episodes) - set(readers) - set(judges))
    return {"episodes": len(episodes), "agreement": agree, "models": models, "readers_differ": readers,
            "judges_differ": judges,
            # D-8: the owner reads every difference and ten more
            "also_read": sorted(random.Random(key["seed"]).sample(rest, min(10, len(rest))))}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("draw", help="draw the sample")
    d.add_argument("bundles", nargs="+", type=Path)
    d.add_argument("--out", type=Path, required=True)
    d.add_argument("--seed", type=int, required=True)
    d.add_argument("--count", type=int, default=COUNT)
    c = sub.add_parser("compare", help="compare two filled-in sheets with each other and with the key")
    c.add_argument("sheets", nargs=2, type=Path)
    c.add_argument("--key", type=Path, required=True)
    c.add_argument("--json", type=Path, default=None)
    a = p.parse_args(argv)
    try:
        if a.command == "draw":
            found = draw(a.bundles, a.out, a.seed, a.count)
        else:
            found = compare(*a.sheets, a.key)
            if a.json is not None:
                check_directory(a.json).write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
    except (RecordError, OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(json.dumps(found, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
