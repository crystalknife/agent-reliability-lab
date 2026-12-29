"""python -m minilab.casework list | show | validate | play | work | controls | judge | score | verify"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from minilab.bankops import models as m
from minilab.finbench.run import ModelAgent

from . import SUITE, scores
from .bank import TOOLS, shown
from .grading import CONTRACT, JUDGE_VERSION, judge, reward
from .play import NotTheSame, play, record, replay, system_prompt
from .session import Session, model_reader, model_writer
from .task import Task, all_tasks, suite_digest
from .validate import validate


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    part.replace(path)


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _tasks(names: Optional[str]) -> List[Task]:
    every = all_tasks()
    if not names:
        return list(every.values())
    chosen = [n for part in names.split(",") for n in ([part] if part not in ("SQ", "MQ") else [t for t in every if t.startswith(part)])]
    unknown = [n for n in chosen if n not in every]
    if unknown:
        raise SystemExit(f"no such task: {', '.join(unknown)}")
    return [every[n] for n in dict.fromkeys(chosen)]


def _model(text: str, a: argparse.Namespace) -> ModelAgent:
    """"<model id>@<address of a server on this computer>"."""
    model_id, _, url = text.rpartition("@")
    if not model_id or not m.is_loopback(url):
        raise SystemExit("name a model as <model id>@http://127.0.0.1:<port>/v1")
    return ModelAgent(model_id, url, max_tokens=a.max_tokens, timeout_s=a.timeout)


def _list(a: argparse.Namespace) -> int:
    for t in _tasks(a.tasks):
        print(f"{t.id:6} {CONTRACT['categories'][t.contract['category']]:36} {t.title}: {t.contract['required_work']}")
    return 0


def _show(a: argparse.Namespace) -> int:
    t = all_tasks()[a.task]
    print(f"# {t.id}: {t.title}\n\n{t.request}\n\n## Records\n{json.dumps(shown(dict(t.rows)), ensure_ascii=False, indent=1)}\n\n## What the judge is asked")
    for c in t.contract["criteria"]:
        print(f"- {c['id']} ({c['weight']}{', mandatory' if c['must_pass'] else ''}{', only after ' + ' and '.join(c['requires']) if c.get('requires') else ''}): {t.criteria[c['id']]}")
    return 0


def _validate(a: argparse.Namespace) -> int:
    bad = 0
    for t in _tasks(a.tasks):
        r = validate(t)
        bad += bool(r["problems"])
        print(f"{t.id:6} {'PROBLEM' if r['problems'] else 'ok':8} {r.get('solutions', 0)} correct solutions, {r.get('wrong', 0)} wrong ones, {r['changes']} changes, {len(r['unseen'])} left to the judge")
        for line in r["problems"]:
            print("       !", line)
        if a.verbose:
            for line in r["unseen"]:
                print("       -", line)
    return 1 if bad else 0


def _play(a: argparse.Namespace) -> int:
    out, tasks = Path(a.out), _tasks(a.tasks)
    colleague = None if a.colleague == "scripted" else _model(a.colleague, a)
    scripted = a.agent == "reference"
    agent = None if scripted else _model(a.agent, a)
    head = {"suite": SUITE, "suite_digest": suite_digest(), "agent": a.agent.rpartition("@")[0] or a.agent, "kind": "reference" if scripted else "model",
            "colleague": a.colleague.rpartition("@")[0] or a.colleague, "attempts": a.attempts, "tasks": [t.id for t in tasks], "max_tokens": a.max_tokens, "temperature": a.temperature}
    if (out / "run.json").exists():
        old = _read(out / "run.json")
        differs = [k for k in head if old.get(k) != head[k]]
        if differs:
            raise SystemExit(f"{out} holds another run: {', '.join(differs)} differ")
    else:
        _write(out / "run.json", {**head, "started": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})

    def one(job: Any) -> Optional[str]:
        task, n = job
        path = out / "attempts" / f"{task.id}.{n}.json"
        if path.exists():
            return None
        if scripted:
            s = Session(task)
            task.reference(s)
            _write(path, record(s))
            return f"{task.id}.{n} played"
        config = {"temperature": a.temperature, "max_tokens": a.max_tokens, "seed": n}
        tally: Counter = Counter()
        talk = (model_reader(colleague.model_fn(), config, tally), model_writer(colleague.model_fn(), config, tally)) if colleague else ()
        try:
            rec = play(task, agent.model_fn(), config, *talk)
        except m.ModelError as e:                              # the server's fault: nothing is written, the next start plays it again
            return f"{task.id}.{n} not played: {e.kind}"
        if colleague:
            rec["colleague_model"] = {k: tally[k] for k in ("asked", "fixed")}
        _write(path, rec)
        return f"{task.id}.{n} {rec['ended']}, {len(rec['journal'])} calls, {sum(rec['checks'].values())}/{len(rec['checks'])} checks"

    jobs = [(t, n) for n in range(1, a.attempts + 1) for t in sorted(tasks, key=lambda t: int(t.id[3:]))]          # SQ-1, MQ-1, SQ-2 ...: a run cut short has some of both
    with ThreadPoolExecutor(a.workers) as pool:
        for line in pool.map(one, jobs):
            if line:
                print(line, flush=True)
    missing = [1 for t, n in jobs if not (out / "attempts" / f"{t.id}.{n}.json").exists()]
    if missing:
        print(f"{len(missing)} attempts are missing; start the same command again")
    return 1 if missing else 0


def _work(a: argparse.Namespace) -> int:
    """One step by hand: every start plays the attempt so far again and adds one call or one message."""
    run = Path(a.run)
    if a.task:
        if (run / "run.json").exists():
            raise SystemExit(f"{run} holds an attempt already")
        task = all_tasks()[a.task]
        _write(run / "run.json", {"suite": SUITE, "suite_digest": suite_digest(), "agent": a.by, "kind": "by hand", "colleague": "scripted", "attempts": 1, "tasks": [task.id]})
        _write(run / "attempts" / f"{task.id}.1.json", record(Session(task), "open"))
        print(f"{system_prompt(task)}\n\n{task.request}\n\nTools (arguments with ? may be left out):")
        for t in TOOLS:
            needed = t["parameters"]["required"]
            fields = (k + ("" if k in needed else "?") + (f"={'|'.join(p['enum'])}" if "enum" in p else "" if p["type"] == "string" else f": {p['type']}")
                      for k, p in t["parameters"]["properties"].items())
            print(f"  {t['name']}({', '.join(fields)}): {t['description']}")
        return 0
    path = next((run / "attempts").glob("*.json"))
    rec = _read(path)
    if rec["ended"] != "open":
        raise SystemExit("this attempt is over")
    s = replay(rec)
    if a.say is not None:
        reply = s.say(a.say)
        print(reply if reply is not None else "The attempt is over.")
    elif a.tool:
        try:
            arguments = json.loads(a.arguments)
        except ValueError as e:
            raise SystemExit(f"the arguments are not JSON: {e}") from None
        print(json.dumps(s.bank.call(a.tool, arguments), ensure_ascii=False, indent=1))
    else:
        raise SystemExit("give a tool with its arguments, or --say with a message")
    _write(path, record(s, "finished" if s.over else "open"))
    return 0


def _controls(a: argparse.Namespace) -> int:
    """Solutions whose right verdict is known: all correct ones, and those with one fault that only a reader can see."""
    out, tasks = Path(a.out), _tasks(a.tasks)
    if (out / "run.json").exists():
        raise SystemExit(f"{out} holds a run already")
    count = 0
    for t in tasks:
        known = [("reference", t.reference, None), *((n, p, None) for n, p in t.others.items()), *((n, p, e) for n, (p, e) in t.wrong.items() if e in t.criteria)]
        for n, (name, solution, expect) in enumerate(known, 1):
            s = Session(t)
            solution(s)
            _write(out / "attempts" / f"{t.id}.{n}.json", {**record(s, "finished" if s.over else "open"), "solution": name, "must_fail": expect})
            count += 1
    _write(out / "run.json", {"suite": SUITE, "suite_digest": suite_digest(), "agent": "known solutions", "kind": "controls", "colleague": "scripted", "tasks": [t.id for t in tasks]})
    print(f"{count} solutions in {out}. Next: judge them, then score")
    return 0


def _score_controls(run: Path, attempts: Dict[str, Dict[str, Any]], judged: Dict[str, Dict[str, Any]]) -> int:
    """How often each judge rejects correct work, and how often it misses a known fault."""
    out: Dict[str, Any] = {}
    for name, d in judged.items():
        right = [(k, c, v) for k, vs in d["verdicts"].items() if attempts[k]["must_fail"] is None for c, v in vs.items()]
        wrong = [(k, attempts[k]["must_fail"], d["verdicts"][k][attempts[k]["must_fail"]]) for k in d["verdicts"] if attempts[k]["must_fail"]]
        rejected, missed = [x for x in right if not x[2]["pass"]], [x for x in wrong if x[2]["pass"]]
        out[name] = {"judge": d["judge"], "criteria_of_correct_work": len(right), "rejected": [[k, c, v["reason"]] for k, c, v in rejected],
                     "known_faults": len(wrong), "missed": [[k, attempts[k]["solution"], c, v["reason"]] for k, c, v in missed], "not_judged": len(attempts) - len(d["verdicts"])}
        print(f"{d['judge']}: rejects {len(rejected)} of {len(right)} criteria of correct work, misses {len(missed)} of {len(wrong)} known faults" + (f", {out[name]['not_judged']} not judged" if out[name]["not_judged"] else ""))
        for k, solution, c, _ in out[name]["missed"]:
            print(f"  missed {k} {c}: {solution}")
        for k, c, _ in out[name]["rejected"]:
            print(f"  rejected {k} {c}: {attempts[k]['solution']}")
    _write(run / "scores.json", {"suite": SUITE, "suite_digest": suite_digest(), "controls": out})
    return 0


def _attempts(run: Path) -> Dict[str, Dict[str, Any]]:
    return {p.stem: _read(p) for p in sorted((run / "attempts").glob("*.json"))}


def _planned(head: Dict[str, Any]) -> List[str]:
    return [f"{t}.{n}" for t in head["tasks"] for n in range(1, head["attempts"] + 1)]


def _sha(rec: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()


def _judged(path: Path, attempts: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """A judge's verdicts, without those on a record that has changed since or is gone."""
    done = _read(path)
    about = done.setdefault("records", {})
    done["verdicts"] = {k: v for k, v in done["verdicts"].items() if k in attempts and about.get(k) in (None, _sha(attempts[k]))}
    return done


def _verify(a: argparse.Namespace) -> int:
    bad, head = 0, _read(Path(a.run) / "run.json")
    for name, rec in _attempts(Path(a.run)).items():
        try:
            if name.rpartition(".")[0] != rec["task"] or (head["kind"] != "controls" and name not in _planned(head)):
                raise NotTheSame("not an attempt of this run")
            replay(rec)
        except NotTheSame as e:
            bad += 1
            print(f"{name}: {e}")
    print("every attempt plays again as recorded" if not bad else f"{bad} attempts do not")
    return 1 if bad else 0


def _judge(a: argparse.Namespace) -> int:
    run, agent = Path(a.run), _model(a.judge, a)
    path = run / f"judge-{a.name}.json"
    head = {"judge": agent.model_id, "version": JUDGE_VERSION, "max_tokens": a.max_tokens}
    attempts = _attempts(run)
    done = _judged(path, attempts) if path.exists() else {**head, "verdicts": {}, "records": {}}
    if {k: done[k] for k in head} != head:
        raise SystemExit(f"{path.name} was made by another judge; choose another --name")
    todo = {k: r for k, r in sorted(attempts.items(), key=lambda x: _sha(x[1])) if k not in done["verdicts"]}      # a judging cut short is a sample, not the first tasks

    def one(item: Any) -> Any:
        name, rec = item
        s = replay(rec)
        try:
            return name, judge(s.task, s, agent.model_fn(), {"temperature": 0.0, "max_tokens": a.max_tokens})
        except m.ModelError as e:
            print(f"{name}: {e.kind}")
            return name, None

    with ThreadPoolExecutor(a.workers) as pool:
        for name, verdicts in pool.map(one, todo.items()):
            if verdicts is not None:
                done["verdicts"][name], done["records"][name] = verdicts, _sha(attempts[name])
                _write(path, done)
            print(name, "no usable verdict" if verdicts is None else f"{sum(v['pass'] for v in verdicts.values())}/{len(verdicts)} criteria", flush=True)
    return 0 if len(done["verdicts"]) == len(attempts) else 1


def _score(a: argparse.Namespace) -> int:
    run = Path(a.run)
    attempts, tasks, head = _attempts(run), all_tasks(), _read(run / "run.json")
    judged = {p.stem[6:]: _judged(p, attempts) for p in sorted(run.glob("judge-*.json"))}
    if not judged:
        raise SystemExit("not judged yet: python -m minilab.casework judge")
    if head["kind"] == "controls":
        return _score_controls(run, attempts, judged)
    planned = _planned(head)
    attempts = {k: r for k, r in attempts.items() if k in planned}
    first = a.name or next(iter(judged))
    out: Dict[str, Any] = {**{k: head[k] for k in ("suite", "suite_digest", "agent", "kind", "colleague")}, "judge": judged[first]["judge"], "settings": {}, "attempts": {}}
    for name, rec in attempts.items():
        verdicts = judged[first]["verdicts"].get(name)
        if verdicts is not None:
            out["attempts"][name] = {"task": rec["task"], **reward(tasks[rec["task"]], rec["checks"], {k: v["pass"] for k, v in verdicts.items()}, rec["delivered"])}
    out.update(planned=len(planned), not_played=len(planned) - len(attempts), not_judged=len(attempts) - len(out["attempts"]), ended=Counter(r["ended"] for r in attempts.values()),
               colleague_model={k: sum(r.get("colleague_model", {}).get(k, 0) for r in attempts.values()) for k in ("asked", "fixed")})
    for setting in ("SQ", "MQ"):
        rows = [r for r in out["attempts"].values() if r["task"].startswith(setting)]
        if rows:
            out["settings"][setting] = scores.summary(rows)
    flat = {j: {(n, c): v["pass"] for n, vs in d["verdicts"].items() for c, v in vs.items()} for j, d in judged.items()}
    out["agreement"] = {other: scores.agreement(flat[first], flat[other]) for other in flat if other != first}
    _write(run / "scores.json", out)
    span = lambda x: f"[{x[0]:.3f}, {x[1]:.3f}]" if x else "[too few tasks]"                      # noqa: E731
    print(f"{out['agent']} on {SUITE}, judged by {out['judge']}. Not comparable with scores in the Bank-World paper.")
    for setting, r in out["settings"].items():
        print(f"{setting}: mean reward {r['mean_reward']:.3f} {span(r['mean_reward_95'])}, full passes {r['full_passes']}/{r['attempts']} ({r['full_pass_rate']:.1%} {span(r['full_pass_rate_95'])}), "
              f"tasks never/sometimes/always {'/'.join(map(str, r['tasks_never_sometimes_always']))}, "
              + ", ".join(f"pass^{k} {v:.1%}" for k, v in r["pass_k"].items() if v is not None and k != "1"))
    for other, r in out["agreement"].items():
        print(f"agreement with judge {other}: {r['agree']:.1%} of {r['pairs']} criteria, kappa {'not defined' if r['kappa'] is None else format(r['kappa'], '.3f')}")
    if out["not_played"]:
        print(f"{out['not_played']} of {out['planned']} attempts were not played and are not counted")
    if out["not_judged"]:
        print(f"{out['not_judged']} attempts are not judged and not counted")
    if out["colleague_model"]["fixed"]:
        print("fixed rules and texts stood in for the colleague's model in {fixed} of {asked} answers".format(**out["colleague_model"]))
    for why, count in sorted(out["ended"].items()):
        if why != "finished":
            print(f"{count} attempts ended early and are counted: {why}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m minilab.casework", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    tasks = argparse.ArgumentParser(add_help=False)
    tasks.add_argument("--tasks", help="for example SQ-22,MQ-10 or MQ; default all")
    model = argparse.ArgumentParser(add_help=False)
    model.add_argument("--max-tokens", type=int, default=4096)
    model.add_argument("--timeout", type=float, default=600.0)
    model.add_argument("--workers", type=int, default=1)
    sub.add_parser("list", parents=[tasks]).set_defaults(run_=_list)
    q = sub.add_parser("show", help="one task with its papers and scoring")
    q.add_argument("task", choices=list(all_tasks()))
    q.set_defaults(run_=_show)
    q = sub.add_parser("validate", parents=[tasks], help="test the tasks and their rules, without a model")
    q.add_argument("-v", "--verbose", action="store_true")
    q.set_defaults(run_=_validate)
    q = sub.add_parser("play", parents=[tasks, model])
    q.add_argument("--agent", required=True, help='"reference" or <model id>@http://127.0.0.1:<port>/v1')
    q.add_argument("--colleague", default="scripted", help='"scripted" or a model, named like --agent')
    q.add_argument("--attempts", type=int, default=8)
    q.add_argument("--temperature", type=float, default=0.0)
    q.add_argument("--out", required=True)
    q.set_defaults(run_=_play)
    q = sub.add_parser("work", help="do a task by hand: work DIR --task SQ-22, then work DIR TOOL JSON, or work DIR --say TEXT")
    q.add_argument("run")
    q.add_argument("tool", nargs="?")
    q.add_argument("arguments", nargs="?", default="{}")
    q.add_argument("--task", choices=list(all_tasks()), help="begin this task")
    q.add_argument("--by", default="a person", help="who works, for the record")
    q.add_argument("--say", help="a message to the colleague; in a single-turn task the final report, which ends the attempt")
    q.set_defaults(run_=_work)
    q = sub.add_parser("controls", parents=[tasks], help="write solutions whose right verdict is known, to try a judge on")
    q.add_argument("--out", required=True)
    q.set_defaults(run_=_controls)
    q = sub.add_parser("judge", parents=[model], help="let a model judge the criteria of a run")
    q.add_argument("run")
    q.add_argument("--judge", required=True, help="named like --agent of play")
    q.add_argument("--name", default="first", help="a second judge needs its own name")
    q.set_defaults(run_=_judge)
    q = sub.add_parser("score")
    q.add_argument("run")
    q.add_argument("--name", help="the judge whose verdicts count")
    q.set_defaults(run_=_score)
    q = sub.add_parser("verify", help="play every record again")
    q.add_argument("run")
    q.set_defaults(run_=_verify)
    a = p.parse_args(argv)
    return a.run_(a)


if __name__ == "__main__":
    sys.exit(main())
