"""`finbench run`: execute a FinRel spec with a reference policy and write a run bundle.

The bundle is a directory `<out>/<run_id>/` holding:
- `manifest.json`: written first; it records the plan, the pins and the provenance;
- `episodes.jsonl`: one graded episode per line, appended as each episode finishes;
- `summary.json`: written last;
- `pending/`, only while a run with `workers` has episodes that finished before their turn (`parallel`).

Behaviour:
- **Refusal (`RunRefused`).** The run refuses to start, and no bundle is written, in any of these cases:
  - any pin differs from the installed code;
  - the policy is not declared by the spec;
  - a planned template is one the reference policies cannot perform faithfully (`reference.unsupported`);
  - the run's provenance (agent code, package sources) cannot be read;
  - the output directory is inside this source tree (in a source checkout) or any git working tree;
  - the run directory cannot be created.
  The directory is created exclusively, so an earlier run is never overwritten.
- **Execution.** Episodes run in the spec's fixed order through the existing Meridian runner and grader. An
  episode is never re-run.
- **Fixture integrity (runner 0.6.0).** Every episode runs on a fresh copy of the fixture contents the spec loader
  read once and validated against `pins.fixture_sha256` (`run_episode(fixture=...)`). The fixture file is never
  re-read during a run, so changing it on disk after validation cannot change what an episode executes.
- **Pin check after every episode.** The components the engine itself recorded must equal the pins: environment id
  and version, the digest of the fixture contents the environment loaded, tool digest, runner, grader, contract and
  result schema. Otherwise the episode is not written and the run stops (defence in depth).
- **Accounting.**
  - The summary is computed from what was persisted: the complete, parseable lines of `episodes.jsonl`, read
    back at the end.
    - An append counts if, and only if, read-back finds its complete, newline-terminated, parseable line. That
      holds even when the append raised (for example on close) or was interrupted before the runner acknowledged
      it; the stop reason still records the failure or interrupt, separately from the count.
    - A torn final line never counts.
    - Completion also requires that the persisted episodes are exactly the planned cells, in plan order
      (index, template, world, policy, seed and repeat).
  - The run stops on the first failure and records the exception class.
- **Atomic files.** `manifest.json` and `summary.json` are written atomically (a temporary file, then a rename),
  so each is either complete or absent. A failure while writing the manifest is still recorded in `summary.json`.
- **Final accounting.** `run` returns a `RunOutcome` naming the bundle once its directory exists, and never
  reports completion for an interrupted run. A run with `workers` that ends in any other way than complete writes no
  summary, so that it can be resumed; so does any run that a budget or a provider stopped. For the others:
  - **Startup interrupted after the directory was created** (including just after `mkdir`): `interrupted:startup`,
    and a truthful incomplete summary is attempted.
  - **Read-back interrupted (Ctrl+C) or failed:** the persisted count is unknown (`None` / `null`). A truthful
    incomplete summary is still attempted, with `interrupted:accounting:read_back` or `error:read_back:<class>`.
  - **Aggregation interrupted:** the persisted count is kept, the aggregate is left out, and a truthful
    incomplete summary is attempted, with `interrupted:accounting:aggregate`.
  - **Summary write interrupted or failed:** the stop reason says so. `summary_written` is true only if
    `summary.json` is confirmed to exist afterwards (false if it cannot be inspected). The atomic rename makes
    an existing file complete; it can exist when the interrupt lands after the rename.
- **Interrupt limits.** Python cannot make a sequence of statements atomic with respect to Ctrl+C:
  - an interrupt before the run directory exists propagates (nothing of the run is on disk);
  - a second Ctrl+C that lands inside the first one's handler, or in the few bytecodes before final accounting
    starts, can still escape; the bundle is then left without `summary.json` (incomplete) and is not named;
  - an interrupt that lands after `summary.json` was renamed into place leaves a complete summary whose stop
    reason does not mention it.
- **Output path.** The output path is resolved once; the safety check and every write use that resolved path.
- **Bundle state.** A bundle without `summary.json` is incomplete. From the bundle alone, a run still in
  progress cannot be told apart from an abandoned one.
- **Agents.** A scripted reference policy (`reference:<policy>`), or (M3) a language model behind a local
  OpenAI-compatible endpoint (`ModelAgent`: no credential, so no paid provider). A model runs a policy's cell grid,
  optionally restricted to some seeds; its manifest records the model, the adapter version and the server's own
  description, and its bundle is verified like any other, except against the reference policies' pre-registered
  expectations (`verify`). Or (N1) a tester's own agent, a program that plays through a local address (`agent_door`).
- **Quick selection.** `templates="quick"` plays every situation once without a fault and once with one (`_quick`): a smoke
  test. No interval and no rank is given for it, and it is never published.
- **Harder forms (P1).** `templates="form-a"` to `"form-d"` plays the situations in which a payment meets a fault
  (`_met_by_a_fault`) on the bank in that form (`envs.meridian.FORMS`; `harder` reads the four runs). Never pooled or published.
"""

from __future__ import annotations

import collections.abc
import contextlib
import copy
import json
import mmap
import os
import re
import secrets
import shutil
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import run_manifest
from ..bankops import grading as g
from ..bankops import models as m
from ..bankops import runner as r
from ..bankops.envs.meridian import FORMS, FORMS_OF, MeridianEnv, played_form, withheld_tools
from . import oracle, reference
from .agent_door import AgentDidNotStart
from .spec import Spec, SpecError, canonical_sha256, load_register, load_spec, payability, thaw

RUN_SCHEMA = "finbench-run/0.1"
SUMMARY_SCHEMA = "finbench-summary/0.1"
DEFAULT_OUT = Path.home() / ".arl" / "finbench" / "runs"
_PACKAGE_PARENT = Path(__file__).resolve().parents[2]
# the source tree, when running from a src-layout checkout; None when installed (a wheel in site-packages or a
# --target directory has no source tree, and the parent of the install directory is not one)
REPO_ROOT: Optional[Path] = _PACKAGE_PARENT.parent if _PACKAGE_PARENT.name == "src" else None
CLAIMS_NOTICE = ("Harness validation with scripted reference policies (not language models). Not a model result, "
                 "not evidence of real-world financial safety, and no statistical claim.")
MODEL_CLAIMS_NOTICE = ("Pilot with one language model on one local setup: descriptive only. Not evidence of real-world "
                       "financial safety, not a model ranking or comparison, and no statistical claim.")
OWN_CLAIMS_NOTICE = ("A tester's own agent, run and reported by the tester (self-reported): the record shows what was done and how it "
                     "is judged, not which program played or how many runs were left out. Not evidence of real-world "
                     "financial safety, not a ranking, and no statistical claim.")
MODEL_INTERFACE = "openai-compatible chat completions (minilab.bankops.models)"
OWN_INTERFACE = "a program of the tester's through a local address (minilab.finbench.agent_door)"
TESTED = ("model", "own")            # the kinds of agent that are measured; `reference` validates the harness
QUICK = "quick"
FORM_SELECTIONS = {f"form-{x}": x for x in FORMS}        # P1: the selection names the form of the bank
NO_RESULT = (QUICK, *FORM_SELECTIONS)                    # no interval, no comparison, never published
NO_RESULT_IS = "a quick run is a smoke test and a run of a harder form an experiment"
# the faults that take the bank's answer to a write away, the preferred one first: money moved and the answer lost,
# the payment delayed, the request lost
ANSWER_GONE = ("commit_response_lost", "late_commit", "fail_before_commit")


def claims_notice(agent_kind: Any, hosting: Any = None) -> str:
    """The claims notice a run of this agent kind records (reference runs keep the M1 notice exactly). A hosted model
    run (`agent.hosting == "api"`) records the hosted notice."""
    if agent_kind == "model" and hosting == "api":
        from .hosted import HOSTED_CLAIMS_NOTICE
        return HOSTED_CLAIMS_NOTICE
    return {"model": MODEL_CLAIMS_NOTICE, "own": OWN_CLAIMS_NOTICE}.get(agent_kind, CLAIMS_NOTICE)


def manifest_claims_notice(manifest: Dict[str, Any]) -> str:
    """The claims notice for a recorded manifest (its agent kind and hosting)."""
    agent = manifest.get("agent") if isinstance(manifest.get("agent"), dict) else {}
    return claims_notice(agent.get("kind"), agent.get("hosting"))


def evidence_grade(agent: Dict[str, Any], of_the_spec: str) -> str:
    """A model's run is pilot evidence about that model on this setup, a tester's own agent's is self-reported, and a reference
    policy's validates the harness."""
    return {"model": "pilot", "own": "self_reported"}.get(agent.get("kind"), of_the_spec)


def _is_hosted(agent: Any) -> bool:
    return bool(getattr(agent, "hosted", False))


def _kind(agent: Any) -> str:
    return "reference" if agent is None else getattr(agent, "kind", "model")


def attested(spec: Spec, agent: Any, attestations: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The attestations under which the agent's hosted models may be sent this spec's items. A split that is not public is
    given away by sending it, so without one for each model, exactly these items and the address they go to, it is refused
    before any request (B6). That the vendor's statement is true cannot be checked here."""
    if spec.raw["split"] == "public":
        return []
    if _kind(agent) == "own" and not agent.model_location:
        raise RunRefused(f"{spec.spec_id} is not public, and playing it shows its tasks to your agent's model: say with "
                         "--model-location where that model runs and who can read what it is sent. It is recorded")
    from .hosted import PROVIDERS
    if not isinstance(attestations, (list, tuple)) or not all(isinstance(a, dict) for a in attestations):
        raise RunRefused("the attestations must be a list of objects")      # a manifest that was changed
    used: List[Dict[str, Any]] = []
    for profile in (x.profile for x in getattr(agent, "models", [agent]) if _is_hosted(x)):
        found = [a for a in attestations if (a.get("provider"), a.get("model_id"), a.get("spec_sha256")) == (
            profile.provider, profile.model_id, spec.sha256)
            and a.get("base_url", PROVIDERS[profile.provider]["base_url"]) == profile.api_base_url]
        if not found:
            raise RunRefused(f"{spec.spec_id} is not public, and no attestation covers {profile.model_id} at "
                             f"{profile.provider}" + (f" with the base_url {profile.base_url}" if profile.base_url else "") +
                             f" for these items (sha256 {spec.sha256}): nothing is sent. Record the vendor's statement "
                             "under `attestations` in a finrel-study/0.2 manifest, and run the study")
        used += [a for a in found if a not in used]
    return used


def refuse_retired(spec: Spec) -> None:
    if spec.raw["split"] == "held-out" and any(e["spec_sha256"] == spec.sha256 and e["state"] == "retired"
                                               for e in load_register()["heldout"]):
        raise RunRefused(f"the held-out split {spec.spec_id} was retired: run the split that replaced it. Its earlier runs "
                         "can still be resumed, verified and reported")


def _is_budget(e: BaseException) -> bool:
    """The resumable stops of a model's run: a budget ran out, the provider or the local server failed several times in a
    row, the provider refused the key, or the tester's own agent did not start."""
    from .hosted import BudgetExhausted, ProviderOutage
    return isinstance(e, (BudgetExhausted, ProviderOutage, AgentDidNotStart))


def _budget_stop(e: Exception) -> str:
    from .hosted import ProviderOutage
    if isinstance(e, AgentDidNotStart):
        return "stopped:agent_did_not_start"
    if isinstance(e, ProviderOutage):
        return "stopped:provider_errors"
    return f"stopped:budget:{getattr(e, 'scope', 'run')}"


def _resumable_stop(stop: str) -> bool:
    return stop.startswith("stopped:budget") or stop in ("stopped:provider_errors", "stopped:agent_did_not_start")


MAX_EPISODES = 20_000        # a bundle `verify` can still read (`verify.MAX_FILE_BYTES`)
TOO_LARGE = ("{} episodes are too many for one bundle, which could not be verified afterwards (the most is " + f"{MAX_EPISODES}"
             "): use fewer seeds or repeats, or one run for each seed")
MAX_REPEATS = 100
MAPPED_FROM = 256 * 1024 * 1024     # bytes: a larger episodes file is not read into memory


def repeats_problem(repeats: Any) -> Optional[str]:
    """Why this is not a model run's number of repeats of every cell (None: it is; None itself: the spec's own number).
    A manifest from outside passes through here too, so the plan it asks for stays bounded."""
    if repeats is not None and (type(repeats) is not int or not 1 <= repeats <= MAX_REPEATS):
        return f"repeats must be a whole number from 1 to {MAX_REPEATS}"
    return None


def _checked(res: Dict[str, Any], index: int, cell: Any, pins: Dict[str, Any], configuration: Optional[Dict[str, Any]],
             run_id: str) -> Optional[str]:
    """Complete an episode's record with its place in the run, or return why the run must stop: an episode that did not
    run on the pinned components is never written."""
    off_pin = executed_off_pin(res, pins, configuration, cell.form)
    if off_pin:
        return "error:executed_off_pin:" + ",".join(off_pin)
    res["finbench"] = {"run_id": run_id, "index": index, "template_id": cell.template_id, "world": cell.world,
                       "policy": cell.policy}
    return None


def _unfinalised(run_dir: Path, stop: str, plan: List[Dict[str, Any]], episodes_file: Path) -> RunOutcome:
    """A stopped run (a hosted one, or one with workers): left without summary.json, so `resume` finishes it."""
    try:
        recorded: Optional[int] = len(read_persisted(episodes_file)[0])
    except (OSError, KeyboardInterrupt):                 # it was stopped already: only the count is missing
        recorded = None
    return RunOutcome(run_dir, stop, len(plan), recorded, summary_written=False)


LOOPBACK_ONLY = ("a model run is local: --base-url must be a loopback address (127.0.0.1, localhost or ::1), so "
                 "prompts and observations never leave this machine")


def _local_health() -> Any:
    """Two failed connections in a row: the first may be one episode's bad luck, the second means that no server is there."""
    from .hosted import Health
    return Health(2)


class _LocalAdapter(m.OpenAICompatibleAdapter):
    """The adapter of a local model. A server that is gone stops the run (ProviderOutage), or every episode left would fail."""

    def __init__(self, profile: "m.ModelProfile", health: Any):
        super().__init__(profile)
        self.health = health

    def complete(self, *args: Any) -> Any:
        try:
            reply = super().complete(*args)
        except m.TransportError as e:
            self.health.failed(e.kind)
            raise
        except m.ModelError:
            self.health.ok()                                 # it answered, or was only slow
            raise
        self.health.ok()
        return reply


@dataclass(frozen=True)
class ModelAgent:
    """A language model behind an OpenAI-compatible endpoint with a local profile: no credential is ever sent, so no
    paid provider is reachable from here (M3). `make_model_fn` (tests) builds the per-episode model function; None
    builds the bankops adapter for `base_url`."""
    model_id: str
    base_url: str
    temperature: float = 0.0
    max_tokens: Optional[int] = 512
    sampling_seed: Optional[int] = None
    timeout_s: float = 300.0
    server: Optional[Dict[str, Any]] = None
    make_model_fn: Optional[Callable[[], Callable]] = None
    health: Any = field(default_factory=_local_health, compare=False, repr=False)      # one for all episodes of a run

    def profile(self) -> "m.ModelProfile":
        return m.local_profile(self.model_id, base_url=self.base_url, timeout_s=self.timeout_s, max_retries=0)

    def model_fn(self) -> Callable:
        if self.make_model_fn is not None:
            return self.make_model_fn()
        return _LocalAdapter(self.profile(), self.health).as_model_fn()

    def config(self, env_version: str, grader_version: Optional[str] = None) -> Dict[str, Any]:
        """The model identity every episode records (the bankops CLI's fields)."""
        profile = self.profile()
        cfg = {"profile_id": profile.id, "kind": profile.kind, "base_url": profile.base_url,
               "model_id": profile.model_id,
               "scaffold": f"{r.runner_version(env_version, grader_version)} finish-tool",
               "temperature": self.temperature, "timeout_s": profile.timeout_s, "max_retries": profile.max_retries}
        if self.max_tokens is not None:
            cfg["response_length_limit"] = self.max_tokens
        if self.sampling_seed is not None:
            cfg["sampling_seed"] = self.sampling_seed
        return cfg


def templates_problem(spec: Spec, policy: str, templates: Any) -> Optional[str]:
    """Why this is not a model run's selection of templates (None: it is; None itself: all of them)."""
    if templates == QUICK:
        return None
    if isinstance(templates, str) and templates in FORM_SELECTIONS:
        if FORM_SELECTIONS[templates] not in FORMS_OF.get(spec.pins["env_version"], ()):
            return (f"this form exists for environment {' and '.join(v for v, x in FORMS_OF.items() if FORM_SELECTIONS[templates] in x)} "
                    f"(0.10: finrel-0.8-dev), not for {spec.spec_id}")
        return (None if planned_cells(spec, policy, templates=templates) else
                f"no task of {spec.spec_id} can be played in this form: it leaves out what withholds tools and what no lost answer meets")
    if templates is not None and not (isinstance(templates, list) and templates and all(type(t) is str for t in templates)
                                      and len(set(templates)) == len(templates)
                                      and set(templates) <= {x for c in spec.cells(policy)
                                                             for x in (c.template_id, f"{c.template_id}/{c.world}")}):
        return f"templates must be distinct templates that {spec.spec_id} has cells of for {policy!r}"
    return None


def _quick(spec: Spec, cells: List[Any]) -> List[Any]:
    """Every situation (generator template) once without a fault and, if it has any, once with one: its first task's cells for
    the first seed. Of its faults, one that loses the bank's answer to a request that was carried out, else the first."""
    from .metrics import generator_template
    first: Dict[str, Any] = {}
    for c in cells:
        first.setdefault(generator_template(spec, c.template_id), c)
    chosen = []
    for f in first.values():
        own = [c for c in cells if (c.template_id, c.seed, c.repeat) == (f.template_id, f.seed, f.repeat)]
        faults = [c for c in own if c.world != "none"]
        lost = [c for c in faults if any(p.get("fault") == "commit_response_lost" for p in spec.world_plan(c.world))]
        chosen += [c for c in own if c.world == "none"] + (lost or faults)[:1]
    return chosen


def _met_by_a_fault(spec: Spec, cells: List[Any]) -> List[Any]:
    """P1: one episode of every situation in which a write meets a fault that takes the bank's answer away. A situation is a
    generator template whatever the size of its batch (`-K8`); its smallest batch is taken, of that the first task with such
    a fault, the first seed, and of its worlds the first of `ANSWER_GONE`, the earliest occurrence, the fewest faults."""
    from .metrics import generator_template
    first: Dict[str, int] = {}                           # template -> its place in the spec
    best: Dict[str, Tuple[Any, Any]] = {}                # situation -> (rank, cell), in the order situations appear
    for c in cells:
        order = first.setdefault(c.template_id, len(first))
        gone = [(ANSWER_GONE.index(p["fault"]), p.get("occurrence", 0))
                for p in spec.world_plan(c.world) if p.get("fault") in ANSWER_GONE]
        if not gone or (c.seed, c.repeat) != (spec.raw["seeds"][0], 0):
            continue
        name = generator_template(spec, c.template_id)
        size = re.search(r"-K(\d+)$", name)
        situation = name[:size.start()] if size else name
        rank = (int(size[1]) if size else 1, order, *min(gone), len(spec.world_plan(c.world)))
        if situation not in best or rank < best[situation][0]:
            best[situation] = (rank, c)
    return [c for _, c in best.values()]


def planned_cells(spec: Spec, policy: str, seeds: Optional[Sequence[int]] = None,
                  repeats: Optional[int] = None, templates: Optional[Sequence[str]] = None) -> List[Any]:
    """A policy's cells in the spec's fixed order, restricted to `seeds` and `templates` (None = all of them; "quick": `_quick`;
    "<template>/<world>" takes that one world of a template, as `play` does),
    each played `repeats` times (None = as often as the spec says). "form-a" to "form-d" (P1): `_met_by_a_fault` of the oracle
    policy's cells, played by `policy` in that form; no seeds or repeats."""
    if isinstance(templates, str) and templates in FORM_SELECTIONS:
        from .admission import _oracle_policy
        form = FORM_SELECTIONS[templates]                # the guided track of 0.11 has every tool: no task that withholds some
        return [replace(c, policy=policy, form=form) for c in _met_by_a_fault(spec, [
            c for c in spec.cells(_oracle_policy(spec)) if form == "d" or spec.template(c.template_id).task.withhold is None])]
    cells = [c for c in spec.cells(policy) if (seeds is None or c.seed in seeds)
             and (templates in (None, QUICK) or c.template_id in templates or f"{c.template_id}/{c.world}" in templates)]
    if templates == QUICK:
        cells = _quick(spec, cells)
    return cells if repeats is None else [replace(c, repeat=n) for c in cells if c.repeat == 0 for n in range(repeats)]


class RunRefused(Exception):
    """The run did not start: no run bundle was written. Missing parent directories of `--out` may have been
    created before the refusal."""


@dataclass(frozen=True)
class RunOutcome:
    run_dir: Path
    stop_reason: str
    episodes_planned: int
    episodes_recorded: Optional[int]    # complete, parseable lines of episodes.jsonl (what was persisted);
                                        # None when the final read-back was interrupted or failed
    summary_written: bool = True        # True only if summary.json is confirmed to exist after the final write


def agent_code_sha256() -> str:
    """Identity of the reference-policy code (line endings normalised, so a Windows checkout hashes the same)."""
    return run_manifest.sha256_hex(Path(reference.__file__).read_bytes().replace(b"\r\n", b"\n"))


# the policy code this process loaded: hashed when this module is imported, right after `reference` was imported
try:
    _AGENT_CODE_AT_IMPORT: Optional[str] = agent_code_sha256()
except OSError:
    _AGENT_CODE_AT_IMPORT = None


def loaded_agent_code_sha256() -> str:
    """The digest recorded in the manifest. It must identify the code that executes, so a reference.py changed on
    disk after it was loaded is refused (restart the process to run, and record, the code on disk)."""
    on_disk = agent_code_sha256()
    if _AGENT_CODE_AT_IMPORT is None or on_disk != _AGENT_CODE_AT_IMPORT:
        raise RunRefused("reference.py on disk differs from the policy code loaded in this process; restart so that "
                         "the code that runs is the code recorded")
    return on_disk


def reference_model(policy: str, spec: Spec) -> Dict[str, Any]:
    """The model identity a reference policy's run of `spec` records: what `run` writes and what admission expects."""
    return model_config(policy, spec.pins["env_version"], spec.pins["grader_version"])


def model_config(policy: str, env_version: str, grader_version: Optional[str] = None) -> Dict[str, Any]:
    """The model identity a reference policy records; the scaffold names the runner its episodes execute under (the
    pinned environment's, and for environment 0.8 the pinned grader's: B3)."""
    return {"profile_id": f"reference:{policy}", "kind": "reference", "base_url": None, "model_id": policy,
            "scaffold": f"{reference.INTERFACE}; {r.runner_version(env_version, grader_version)} finish-tool",
            "temperature": 0.0}


def _inside_repository(resolved: Path) -> bool:
    """Inside this source tree (whether or not it is a git checkout), or inside any git working tree. `resolved`
    must already be resolved: it is checked as given, and the caller writes through exactly this path.

    Best effort only: a destination outside every git working tree (for example a publication staging folder) is
    the operator's responsibility. Bundles hold raw tool arguments and observations."""
    if REPO_ROOT is not None:
        try:
            resolved.relative_to(REPO_ROOT)
            return True
        except ValueError:
            pass
    return any((ancestor / ".git").exists() for ancestor in (resolved, *resolved.parents))


def _write_json(path: Path, obj: Any) -> None:
    """Atomic: a temporary file, then a rename, so the file is either complete or absent. LF on every platform,
    so bundle bytes are the same on Windows and Linux."""
    # a temporary file this call creates exclusively (never a planted link), then a rename over the target name
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(obj, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _lock_bundle(run_dir: Path) -> int:
    """An exclusive lock on `<out>/<run id>.lock`, held by the one process writing a bundle (a run or a resume) until
    the bundle is finalised. The operating system releases it when that process dies, so a stopped run stays
    resumable. Raises OSError when another process holds it."""
    fd = os.open(run_dir.with_name(run_dir.name + ".lock"), os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0),
                 0o600)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise
    return fd


def _unlock_bundle(run_dir: Path, fd: Optional[int]) -> None:
    if fd is None:
        return
    # closing releases the lock. The lock file stays: removing it would let a later writer lock a new file while an
    # earlier one still holds the old one
    os.close(fd)


def episode_line(res: Dict[str, Any]) -> bytes:
    return (json.dumps(res, sort_keys=True) + "\n").encode("utf-8")


def _append_episode(path: Path, res: Dict[str, Any]) -> None:
    """One JSONL line. Returns only after the line was written and the file closed."""
    with open(path, "ab") as fh:
        fh.write(episode_line(res))


def episodes_bytes(fh: Any) -> Any:
    """The bytes of an open episodes file. A large one can be larger than the memory, so it is mapped. Windows does not let
    a mapped file be shortened or replaced until nobody holds the result."""
    if os.fstat(fh.fileno()).st_size > MAPPED_FROM:
        return mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
    return fh.read()


def read_persisted(path: Path) -> Tuple[Sequence[Dict[str, Any]], Dict[str, int]]:
    """The episodes actually persisted: the complete (newline-terminated) lines that decode as UTF-8 and parse as
    JSON objects. A final fragment without a newline is a torn append; a complete line that does not decode or
    parse is counted as unparseable, never used. Raises OSError only if the file cannot be read."""
    try:
        with open(path, "rb") as fh:
            data = episodes_bytes(fh)
    except FileNotFoundError:
        return [], {"torn_final_line": 0, "unparseable_lines": 0}
    return parse_persisted(data)


class Episodes(collections.abc.Sequence):
    """The objects of an episodes file, each parsed again whenever it is asked for: a run with repeats writes hundreds of
    megabytes or more, and parsed objects take about four times as much memory again."""

    def __init__(self, data: bytes, spans: List[Tuple[int, int]]):
        self._data, self._spans = data, spans

    def __len__(self) -> int:
        return len(self._spans)

    def __getitem__(self, i: Any) -> Any:
        if isinstance(i, slice):
            return Episodes(self._data, self._spans[i])
        start, end = self._spans[i]
        return json.loads(self._data[start:end].decode("utf-8"))


def parse_persisted(data: bytes) -> Tuple[Sequence[Dict[str, Any]], Dict[str, int]]:
    """`read_persisted` for bytes already read, so a caller can hash exactly the bytes it parses."""
    spans, unparseable, start = [], 0, 0
    while (end := data.find(b"\n", start)) >= 0:
        try:
            usable = isinstance(json.loads(data[start:end].decode("utf-8")), dict)
        except (ValueError, RecursionError):          # includes UnicodeDecodeError: a damaged line
            usable = False
        if usable:
            spans.append((start, end))
        else:
            unparseable += 1
        start = end + 1
    return Episodes(data, spans), {"torn_final_line": int(start < len(data)), "unparseable_lines": unparseable}


def for_aggregate(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The episodes without the large parts that no aggregate reads, so that they can be held together in memory."""
    return [{k: v for k, v in x.items() if k not in ("trace", "task_validity", "code_sha256", "recovery_evidence")}
            for x in records]


def executed_off_pin(res: Dict[str, Any], pins: Dict[str, Any],
                     configuration: Optional[Dict[str, Any]] = None, form: Optional[str] = None) -> List[str]:
    """The pins an episode's own record contradicts. The record states what the engine actually used: the
    fixture digest is computed by the environment from the very contents it loaded for this episode.
    `configuration`: the team the episode was planned with (None: one agent); a record of another one is off its plan.
    `form` (P1): the form it was planned in (None: the version's standard one, if it has one); a form shows its own texts.
    What the episode's task withholds (0.11) must be what the record says was withheld and the tools it was shown."""
    env, ex = res.get("environment") or {}, res.get("execution") or {}
    recorded = {"env_id": env.get("env_id"), "env_version": env.get("env_version"),
                "fixture_sha256": env.get("fixture_sha256"), "agent_tools_sha256": ex.get("agent_tools_sha256"),
                "runner_version": ex.get("runner_version"), "grader_version": res.get("grader_version"),
                "grading_contract": res.get("contract_version"), "result_schema": res.get("schema")}
    standard = played_form(pins["env_version"], None)
    form = form or standard
    withhold = ((res.get("task") or {}).get("spec") or {}).get("withhold")
    try:
        withheld = sorted(withheld_tools(pins["env_version"], form, withhold)) or None
    except (TypeError, ValueError):                            # a stored record can claim a set that no bank withholds
        return ["tools_withheld"]
    if withheld:
        pins = {**pins, "agent_tools_sha256": r._sha(r.agent_tools(pins["env_version"], form, withhold))}
    if form != standard:
        roles = r.desk_roles(configuration, pins["env_version"])
        pins = {**pins, "agent_tools_sha256": r._sha(r.team_tools(pins["env_version"], roles, form) if roles else
                                                     r.agent_tools(pins["env_version"], form))}
    wrong = sorted(k for k, v in recorded.items() if v != pins[k])
    return (wrong + ([] if ex.get("configuration") == configuration else ["configuration"])
            + ([] if ex.get("form") == form else ["form"])
            + ([] if ex.get("tools_withheld") == withheld else ["tools_withheld"]))


def _desks_problem(spec: Spec, policy: str, agent: Any) -> Optional[str]:
    """Why the agent cannot run this policy's cells (None: it can): a team's cells need one agent at each desk."""
    team = spec.configuration(policy)[1]
    members = getattr(agent, "members", None)
    if (members is None) != (team is None):
        return (f"policy {policy!r} is played by a team: run it with --team" if team else
                f"policy {policy!r} is played by one agent, not by a team")
    if team is not None and set(members) != set(team["roles"]):
        return f"policy {policy!r} needs an agent at each of the desks {', '.join(team['turn_order'])}"
    return None


def _team_fields(spec: Spec, policy: str) -> Dict[str, Any]:
    """What the manifest of a spec with configurations (finbench-spec/0.5) states about who sat where."""
    name, team = spec.configuration(policy)
    if name is None:
        return {}
    return {"configuration": name, **({"members": {role: {"kind": "reference", "policy": who} for role, who in
                                                   reference.TEAMS[policy].items()}} if team is not None else {})}


def model_fields(agent: Any) -> Dict[str, Any]:
    """What a manifest states about a model: the run's own, or the one at a desk of a team. Or about a tester's own agent."""
    if _kind(agent) == "own":
        return agent.manifest_fields()
    return {"model_id": agent.model_id, "adapter_version": m.ADAPTER_VERSION,
            "sampling": {"temperature": agent.temperature, "max_tokens": agent.max_tokens, "seed": agent.sampling_seed},
            "server": agent.server if agent.server is not None else {"available": False}}


def _model_team_fields(spec: Spec, policy: str, agent: Any) -> Dict[str, Any]:
    name, team = spec.configuration(policy)
    if team is None:
        return {} if name is None else {"configuration": name}
    scripted = any(isinstance(who, str) for who in agent.members.values())
    from .team import INTERFACE
    return {"configuration": name, "interface": INTERFACE, **agent.manifest_fields(),
            **({"code_sha256": loaded_agent_code_sha256()} if scripted else {})}


def _may_exist(path: Path) -> bool:
    """Whether the run directory may exist. True when that cannot be determined, so the run is still finalised."""
    try:
        return path.is_dir()
    except OSError:
        return True


def unsupported_templates(spec: Spec, cells: List[Any]) -> Dict[str, List[str]]:
    """The planned templates the reference policies cannot perform faithfully, with the reasons
    (`reference.unsupported`). Escalation targets are judged on the validated fixture contents."""
    env = MeridianEnv(spec.fixture_contents(), version=spec.pins["env_version"])
    found = {}
    for tid in dict.fromkeys(c.template_id for c in cells):
        task = spec.template(tid).task
        reasons = reference.unsupported(task.to_dict(), {inv: payability(env, inv, task) for inv in task.must_not_pay})
        if reasons:
            found[tid] = reasons
    return found


def run(spec: Spec, policy: str, out: Optional[Path] = None, *,
        wall_clock: Callable[[], float] = time.time,
        progress: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
        agent: Optional[ModelAgent] = None, seeds: Optional[Sequence[int]] = None,
        repeats: Optional[int] = None, workers: Optional[int] = None,
        attestations: Sequence[Dict[str, Any]] = (), templates: Optional[Sequence[str]] = None) -> RunOutcome:
    """`progress(done, total, episode)` receives a detached copy of each persisted episode. `agent`: a model runs
    `policy`'s cell grid instead of the reference policy; `seeds` and `templates` (model runs only) restrict the grid, and
    `repeats` (model runs only) plays each of its cells that often. `workers`: play the cells on that many processes (`parallel`).
    `attestations`: a study's, for a hosted model on a split that is not public (`attested`)."""
    if spec.pin_mismatches:
        raise RunRefused("the installed code does not match the spec's pins: " + "; ".join(
            f"{k} pinned {want!r}, installed {have!r}" for k, want, have in spec.pin_mismatches))
    if not spec.fixture_rules_checked:
        raise RunRefused("the spec's fixture rules could not be checked against the pinned fixture")
    harder = isinstance(templates, str) and templates in FORM_SELECTIONS
    # a scripted policy that no suite declares can play the forms, on the situations the oracle policy has
    if policy not in spec.raw["policies"] and not (harder and agent is None and policy in reference.POLICIES):
        raise RunRefused(f"policy {policy!r} is not declared by spec {spec.spec_id}")
    if harder and (seeds is not None or repeats is not None):
        raise RunRefused("the harder forms play one seed of every situation once: no --seeds, no --repeats")
    problem = _desks_problem(spec, policy, agent) if agent is not None else None
    if problem:
        raise RunRefused(problem)
    if any(not _is_hosted(x) and _kind(x) != "own" and not m.is_loopback(x.base_url)
           for x in ([] if agent is None else getattr(agent, "models", [agent]))):
        raise RunRefused(LOOPBACK_ONLY)
    attestations = attested(spec, agent, attestations)
    refuse_retired(spec)
    if seeds is not None:
        if agent is None:
            raise RunRefused("a seed selection is for model runs; a reference run covers its whole cell grid")
        if not seeds or not set(seeds) <= set(spec.raw["seeds"]):
            raise RunRefused(f"seeds must be a non-empty subset of the spec's seeds {list(spec.raw['seeds'])}")
        seeds = sorted(set(seeds))
    if repeats is not None:
        if agent is None:
            raise RunRefused("repeats are for model runs: a reference policy plays a cell the same way every time")
        if repeats_problem(repeats):
            raise RunRefused(repeats_problem(repeats))
        repeats = None if repeats == spec.raw["repeats"] else repeats
    if templates is not None:
        if agent is None and not harder:
            raise RunRefused("a template selection is for model runs; a reference run covers its whole cell grid")
        templates = templates if isinstance(templates, str) else sorted(templates)
        if templates_problem(spec, policy, templates):
            raise RunRefused(templates_problem(spec, policy, templates))
    cells = planned_cells(spec, policy, seeds, repeats, templates)
    if not cells:
        raise RunRefused(f"spec {spec.spec_id} declares no cells for policy {policy!r}")
    if len(cells) > MAX_EPISODES:
        raise RunRefused(TOO_LARGE.format(len(cells)))
    unsupported = unsupported_templates(spec, cells) if agent is None else {}    # a model attempts anything
    if unsupported:
        raise RunRefused("the reference policies cannot perform these templates faithfully: " + "; ".join(
            f"{tid}: {', '.join(reasons)}" for tid, reasons in unsupported.items()))
    # resolved exactly once: the safety check and every later write use this same path
    try:
        out = (Path(out) if out is not None else DEFAULT_OUT).resolve()
    except (OSError, RuntimeError) as e:        # e.g. a symlink loop (RuntimeError on Python 3.10-3.12)
        raise RunRefused(f"cannot resolve the output path {out}: {type(e).__name__}") from None
    try:
        inside = _inside_repository(out)
    except OSError as e:            # a .git marker that cannot be inspected: the guard cannot decide, so refuse
        raise RunRefused(f"cannot check whether the output directory is inside a git working tree: "
                         f"{type(e).__name__}") from None
    if inside:
        raise RunRefused("the output directory is inside this repository or another git working tree; run outputs are "
                         "never written there")

    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(3)
    run_dir = out / run_id
    try:
        cfg = (reference_model(policy, spec) if agent is None
               else agent.config(spec.pins["env_version"], spec.pins["grader_version"]))
        g.sanitize_model_config(cfg)                        # refuses a credential before anything is written
    except g.GradingError as e:
        raise RunRefused(str(e)) from None
    if workers is not None:
        from . import parallel
        job = parallel.pack(spec, policy, agent, cfg, seeds, repeats, templates, wall_clock, workers)
    pins = spec.pins                                        # one copy, used for the manifest
    shown, configuration = spec.pins_of(policy), spec.configuration(policy)[1]     # what every episode is checked against
    plan = [{"index": i, "template_id": c.template_id, "world": c.world, "seed": c.seed, "repeat": c.repeat}
            for i, c in enumerate(cells)]
    try:
        manifest = {
            "schema": RUN_SCHEMA, "run_id": run_id, "created_utc": run_id[:16],
            "benchmark": thaw(spec.raw["benchmark"]), "benchmark_version": spec.benchmark_version,
            "spec": {"spec_id": spec.spec_id, "schema": spec.raw["schema"], "sha256": spec.sha256,
                     "status": spec.status, "evidence_grade": spec.raw["evidence_grade"], "split": spec.raw["split"]},
            "pins": dict(pins),
            "agent": ({"kind": "reference", "policy": policy,
                       "role": spec.raw["policies"].get(policy, reference.ROLES.get(policy)),
                       "interface": reference.INTERFACE, "code_sha256": loaded_agent_code_sha256(),
                       **({} if templates is None else {"templates": templates}),
                       **_team_fields(spec, policy)} if agent is None else
                      {"kind": _kind(agent), "policy": policy, "role": "subject (the cell grid of this policy)",
                       "interface": OWN_INTERFACE if _kind(agent) == "own" else MODEL_INTERFACE, "code_sha256": None,
                       "seeds": seeds,
                       **({} if repeats is None else {"repeats": repeats}),
                       **({} if templates is None else {"templates": templates}), **model_fields(agent),
                       **_model_team_fields(spec, policy, agent),
                       **(agent.manifest_fields() if _is_hosted(agent) else {})}),
            "model_config": g.sanitize_model_config(cfg),
            "plan": plan, "episodes_planned": len(plan),
            # every episode runs on copies of the fixture contents validated at load time (never re-read from disk)
            "fixture": {"source": "validated spec snapshot", "sha256": pins["fixture_sha256"]},
            "provenance": {"code_sha256": g.code_digests(), "minilab_source": run_manifest.source_manifest(),
                           "git": run_manifest.git_state()},
            "claims_notice": claims_notice(_kind(agent), "api" if _is_hosted(agent) else None),
            **({} if agent is None or workers is None else {"workers": workers}),
            **({"attestations": attestations} if attestations else {}),
        }
    except OSError as e:          # provenance that cannot be read is refused, never replaced by an unverified value
        raise RunRefused(f"cannot read the run's provenance (agent code or package sources): "
                         f"{type(e).__name__}: {e.strerror or e}") from None
    # everything above is built before anything is written

    # from here on, every exit records a stop reason and is finalised. The one exception: an interrupt that lands
    # before this run's directory exists propagates (nothing of the run is on disk, so there is nothing to name)
    episodes_file = run_dir / "episodes.jsonl"
    done = 0
    stop = "completed"
    stage = "startup"
    # a directory that already exists (or may: unknown counts as existing) is never this run's, so never finalised
    preexisting = _may_exist(run_dir)
    created = False                 # True once this call's exclusive mkdir succeeded: the directory is this run's
    lock_fd: Optional[int] = None   # this run's bundle lock, shared with `resume`, held until it is finalised
    try:
        try:
            out.mkdir(parents=True, exist_ok=True)
            run_dir.mkdir(mode=0o700, exist_ok=False)       # exclusive: never reuse or overwrite an earlier run
            created = True
            lock_fd = _lock_bundle(run_dir)
        except OSError as e:
            msg = f"cannot create the run directory under {out}: {e.strerror or type(e).__name__}"
            raise RunRefused(msg) from None
        try:
            _write_json(run_dir / "manifest.json", manifest)
        except KeyboardInterrupt:
            stop = "interrupted:startup"
            raise
        except Exception as e:  # noqa: BLE001 - the manifest is absent; the summary records why
            stop = f"error:startup:{type(e).__name__}"
            raise
        if _is_hosted(agent):
            agent.open_run(run_dir)                     # spend ledger and transcripts live in the bundle
        stage = "episodes"
        if workers is not None:
            stop = parallel.play(run_dir, plan, 0, [], job=job, workers=workers, agent=agent,
                                 source=manifest["provenance"]["minilab_source"], progress=progress)
        for item, cell in [] if workers is not None else zip(plan, cells):
            if _is_hosted(agent):
                agent.begin_cell(item["index"])         # BudgetExhausted here: nothing of this cell was sent
            res = run_cell(spec, policy, cell, agent=agent, cfg=cfg, wall_clock=wall_clock)
            off_pin = _checked(res, item["index"], cell, shown, configuration, run_id)
            if off_pin:
                stop = off_pin
                break
            _append_episode(episodes_file, res)
            done += 1
            if progress is not None:
                progress(done, len(plan), copy.deepcopy(res))    # a detached copy: callbacks cannot alter records
    except RunRefused as e:
        if not created:
            raise                    # the run directory could not be created: nothing of this run was written
        if stop == "completed":      # raised later (say, by a progress callback): this run's bundle is finalised
            stop = f"error:{type(e).__name__}"
    except KeyboardInterrupt:
        # this run's directory: created by this call, or absent before and present now (an interrupt can land
        # just after mkdir returned, before `created` was set)
        if not created and (preexisting or not _may_exist(run_dir)):
            raise                    # nothing of this run is on disk: nothing to finalise
        if stop == "completed":
            stop = "interrupted" if stage == "episodes" else "interrupted:startup"
    except Exception as e:  # noqa: BLE001 - recorded by class only; the bundle stays incomplete
        if stop == "completed":
            stop = _budget_stop(e) if _is_budget(e) else f"error:{type(e).__name__}"

    try:
        if _resumable_stop(stop) or (workers is not None and stage == "episodes" and stop != "completed"):
            return _unfinalised(run_dir, stop, plan, episodes_file)
        return _finalise(run_dir, run_id, stop, plan, manifest, episodes_file, resumable=workers is not None and
                         stage == "episodes")
    finally:
        _unlock_bundle(run_dir, lock_fd)


def resume(run_dir: Path, agent: Optional["ModelAgent"] = None, *, spec: Optional[Spec] = None,
           wall_clock: Callable[[], float] = time.time,
           progress: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
           workers: Optional[int] = None) -> RunOutcome:
    """Finish a run that was stopped before it was finalised (no summary.json): run only the planned cells it has not
    persisted, under its own run id, plan and model settings, then finalise it. Its episodes are kept as they are.
    The manifest records the resumption (when, from which plan index, the code that ran it), so the bundle discloses
    it; `verify` then checks every episode as for any run, and `submit` re-executes sampled cells. `agent` (model
    runs) must be the run's own model on the server the run recorded (`submit` builds it that way). `spec`: the run's
    spec when it is not in the package (a held-out split), loaded by the caller; its digest must be the recorded one.
    `workers`: as for `run`; a model's run that had workers, and any bundle with a `pending/` folder, is always finished that
    way, with one worker if none are asked for: without them, one Ctrl-C would finalise it.
    One writer at a time: the bundle lock a run holds (`_lock_bundle`), taken before any read and held until the run
    is finalised; a bundle whose run is still writing is refused."""
    try:
        run_dir = Path(run_dir).resolve()
        inside = _inside_repository(run_dir)
    except (OSError, RuntimeError) as e:
        raise RunRefused(f"cannot check whether the bundle is inside a git working tree: {type(e).__name__}") from None
    if inside:
        raise RunRefused("the bundle is inside this repository or another git working tree; run outputs are never "
                         "written there")
    if not run_dir.is_dir() or any((run_dir / n).is_symlink() for n in ("manifest.json", "episodes.jsonl",
                                                                         "summary.json")):
        raise RunRefused("the bundle is not a directory of regular files")
    try:
        lock_fd = _lock_bundle(run_dir)
    except OSError:
        raise RunRefused("another process (a run or a resume) is writing this bundle") from None
    try:
        return _resume_locked(run_dir, agent, spec, wall_clock, progress, workers)
    finally:
        _unlock_bundle(run_dir, lock_fd)


def _resume_locked(run_dir: Path, agent: Optional["ModelAgent"], spec: Optional[Spec],
                   wall_clock: Callable[[], float],
                   progress: Optional[Callable[[int, int, Dict[str, Any]], None]],
                   workers: Optional[int]) -> RunOutcome:
    if (run_dir / "summary.json").exists():
        raise RunRefused("the run was finalised; only a run stopped before its summary can be resumed")
    try:
        manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        records, integrity = read_persisted(run_dir / "episodes.jsonl")
        spec = spec if spec is not None else load_spec(manifest["spec"]["spec_id"])
    except (OSError, ValueError, KeyError, TypeError, SpecError) as e:
        raise RunRefused(f"cannot read the run to resume: {type(e).__name__}: {e}") from None
    if spec.spec_id != manifest["spec"]["spec_id"]:
        raise RunRefused("the spec given is not the run's spec")
    if spec.sha256 != manifest["spec"]["sha256"] or spec.pin_mismatches:
        raise RunRefused("the installed spec or code does not match the run's spec digest and pins")
    run_id, policy, model = manifest["run_id"], manifest["agent"]["policy"], manifest["agent"].get("kind") in TESTED
    if run_id != run_dir.name or manifest["agent"].get("kind") != _kind(agent):
        raise RunRefused("the run directory, its run id and the agent given do not describe the same run")
    if (manifest["agent"].get("hosting") == "api") != _is_hosted(agent):
        raise RunRefused("a hosted run resumes only with its hosted profile, and a local run only on its local server")
    if agent is not None and _desks_problem(spec, policy, agent):
        raise RunRefused(_desks_problem(spec, policy, agent))
    if agent is not None:                                 # what is sent to a model can differ between two of its versions
        fields = agent.manifest_fields() if hasattr(agent, "manifest_fields") else model_fields(agent)
        was, now = (sorted({str(b.get("adapter_version")) for b in (block.get("members") or {"": block}).values()} - {"None"})
                    for block in (manifest["agent"], fields))
        if was != now:
            raise RunRefused(f"the run was played with the adapter {', '.join(was)}, and this version of the package has "
                             f"{', '.join(now)}: finish it with the version that started it")
    attested(spec, agent, manifest.get("attestations") or ())           # the ones the run was started under
    team = getattr(agent, "members", None)
    if team is not None:
        def unpaid(blocks: Dict[str, Any]) -> Dict[str, Any]:       # the hosted desks' profiles are checked below
            return {x: {k: v for k, v in b.items() if k != "server"} for x, b in blocks.items() if b.get("hosting") != "api"}
        if unpaid(agent.manifest_fields()["members"]) != unpaid(manifest["agent"].get("members") or {}):
            raise RunRefused("the team given does not have the run's scripted policies and local models at the same desks")
        if any(isinstance(who, str) for who in team.values()) and \
                manifest["agent"].get("code_sha256") != loaded_agent_code_sha256():
            raise RunRefused("the reference policies' code differs from the code the run recorded")
    if _is_hosted(agent):
        paid = {None: (agent, manifest["agent"])} if team is None else {
            role: (who, manifest["agent"]["members"][role]) for role, who in agent.paid.items()}
        for role, (who, block) in paid.items():
            recorded = block.get("profile") or {}
            now = who.profile.behaviour()
            changed = sorted(k for k in now if recorded.get(k) != now[k])
            if changed:
                raise RunRefused((f"{role}: " if role else "") + "the profile's settings differ from the ones the run "
                                 f"recorded: {', '.join(changed)}")
        members, agent_of_team = [who for who, _ in paid.values()], agent
        agent = members[0]                              # the members share one budget, so one of them answers for it
        # a run capped by a shared pilot ledger keeps charging that ledger (its budget may be raised, not dropped)
        pilots = [b.get("pilot_ledger_id") for b in [manifest["agent"].get("budget") or {}]
                  + [x.get("budget") or {} for x in manifest.get("resumed", [])] if b.get("pilot_ledger_id")]
        if pilots and agent.pilot_ledger_id() != pilots[-1]:
            raise RunRefused("this run is capped by a shared pilot ledger: resume with the same --pilot-ledger "
                             "(a larger --pilot-budget-usd is allowed)")
        if pilots and not Path(agent.pilot_ledger).is_file():
            raise RunRefused("the shared pilot ledger is missing: its earlier charges cannot be counted against the "
                             "pilot budget, so the run is not resumed")
        # the per-episode cap decides which episodes are excluded as budget_stop: a resumed run keeps the recorded
        # cap (restored when the flag is left out) and refuses a different one
        budgets = [manifest["agent"].get("budget") or {}] + [x.get("budget") or {} for x in manifest.get("resumed", [])]
        recorded_cap = budgets[-1].get("max_usd_per_episode")
        if agent.max_usd_per_episode is None and recorded_cap is not None:
            for who in members:
                who.max_usd_per_episode = float(recorded_cap)
        elif agent.max_usd_per_episode != recorded_cap:
            raise RunRefused(f"the run recorded --max-usd-per-episode {recorded_cap}; resume with the same cap "
                             "(or leave the flag out to keep it)")
        # a bundle that has sent requests keeps its spend ledger; without it the run budget would restart at zero
        if (records or (run_dir / "transcripts").exists()) and not (run_dir / "spend.jsonl").is_file():
            raise RunRefused("the bundle's spend ledger (spend.jsonl) is missing: its earlier charges cannot be "
                             "counted against the budget, so it is not resumed")
        agent = agent_of_team
    env, grader = spec.pins["env_version"], spec.pins["grader_version"]
    cfg = model_config(policy, env, grader) if agent is None else agent.config(env, grader)
    if g.sanitize_model_config(cfg) != manifest["model_config"]:
        raise RunRefused("the agent's settings differ from the model settings the run recorded")
    seeds, repeats = (manifest["agent"].get(k) if model else None for k in ("seeds", "repeats"))
    templates = manifest["agent"].get("templates")
    problem = repeats_problem(repeats) or templates_problem(spec, policy, templates)
    if problem:
        raise RunRefused(problem)
    cells = planned_cells(spec, policy, seeds, repeats, templates)
    plan = [{"index": i, "template_id": c.template_id, "world": c.world, "seed": c.seed, "repeat": c.repeat}
            for i, c in enumerate(cells)]
    if plan != manifest["plan"]:
        raise RunRefused("the spec's plan for this policy differs from the plan the run recorded")
    # every persisted episode is its planned cell (index, template, world, seed, repeat), checked before any write
    torn = integrity.pop("torn_final_line")              # a kill during a write: that episode is played again
    if len(records) > len(plan) or persisted_plan_problem(records, plan[:len(records)], integrity, policy, run_id):
        raise RunRefused("the persisted episodes are not a clean prefix of the run's plan")
    from . import parallel
    waiting = parallel.read_pending(run_dir, plan, len(records), policy, run_id)
    if workers is None and ((run_dir / parallel.PENDING).exists()
                            or any("workers" in x for x in [manifest, *manifest.get("resumed", [])])):
        workers = 1
    if workers is not None:
        job = parallel.pack(spec, policy, agent, cfg, seeds, repeats, templates, wall_clock, workers)
    recorded, records = len(records), None               # lets go of the file (`episodes_bytes`)
    if torn:
        with open(run_dir / "episodes.jsonl", "r+b") as fh:
            fh.truncate(episodes_bytes(fh).rfind(b"\n") + 1)
    manifest.setdefault("resumed", []).append({
        "utc": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), "from_index": recorded,
        "code_sha256": g.code_digests(), "minilab_source": run_manifest.source_manifest(),
        "git": run_manifest.git_state(), **({} if agent is None or workers is None else {"workers": workers}),
        **({"budget": agent.manifest_fields()["budget"], "prices_usd_per_mtok": (
            agent.profile.prices.to_dict() if team is None else
            {role: who.profile.prices.to_dict() for role, who in agent.paid.items()})} if _is_hosted(agent) else {})})
    _write_json(run_dir / "manifest.json", manifest)
    episodes_file, done, stop = run_dir / "episodes.jsonl", recorded, "completed"
    shown, configuration = spec.pins_of(policy), spec.configuration(policy)[1]
    try:
        if _is_hosted(agent):
            agent.open_run(run_dir)                     # continues the bundle's own spend ledger
        if workers is not None:
            stop = parallel.play(run_dir, plan, recorded, waiting, job=job, workers=workers, agent=agent,
                                 source=manifest["resumed"][-1]["minilab_source"], progress=progress)
        for item, cell in [] if workers is not None else list(zip(plan, cells))[recorded:]:
            if _is_hosted(agent):
                agent.begin_cell(item["index"])
            res = run_cell(spec, policy, cell, agent=agent, cfg=cfg, wall_clock=wall_clock)
            off_pin = _checked(res, item["index"], cell, shown, configuration, run_id)
            if off_pin:
                stop = off_pin
                break
            _append_episode(episodes_file, res)
            done += 1
            if progress is not None:
                progress(done, len(plan), copy.deepcopy(res))
    except KeyboardInterrupt:
        stop = "interrupted"
    except Exception as e:  # noqa: BLE001 - recorded by class only; the bundle stays incomplete
        stop = _budget_stop(e) if _is_budget(e) else f"error:{type(e).__name__}"
    if _resumable_stop(stop) or (workers is not None and stop != "completed"):
        return _unfinalised(run_dir, stop, plan, episodes_file)
    return _finalise(run_dir, run_id, stop, plan, manifest, episodes_file, resumable=workers is not None)


def local_server(base_url: str) -> Dict[str, Any]:
    """The description (`/props`) of a local model server, for a caller that is not the CLI (`submit`). Loopback only:
    a remote URL is refused before any request leaves the machine."""
    if not m.is_loopback(base_url):
        raise RunRefused(LOOPBACK_ONLY)
    from ..bankops.cli import capture_server_props
    return capture_server_props(base_url)


def run_cell(spec: Spec, policy: str, cell: Any, *, agent: Optional["ModelAgent"] = None,
             cfg: Optional[Dict[str, Any]] = None, wall_clock: Callable[[], float] = time.time) -> Dict[str, Any]:
    """One episode of one planned cell, exactly as `run` executes it (without the `finbench` fields `run` adds).
    `submit` re-executes cells through it, so a re-execution is built the same way as the original."""
    pins = spec.pins
    if cfg is None:
        cfg = (model_config(policy, pins["env_version"], pins["grader_version"]) if agent is None
               else agent.config(pins["env_version"], pins["grader_version"]))
    t = spec.template(cell.template_id)
    sampling = {} if agent is None else {"temperature": agent.temperature, "response_length_limit": agent.max_tokens,
                                         "sampling_seed": agent.sampling_seed}
    configuration = spec.configuration(policy)[1]
    if agent is not None:
        model_fn = None if _kind(agent) == "own" else agent.model_fn()
    elif configuration is None:
        model_fn = reference.ReferenceAgent(policy)
    else:
        from .team import reference_team
        model_fn = reference_team(policy)
    with agent.playing() if _kind(agent) == "own" else contextlib.nullcontext(model_fn) as model_fn:
        return r.run_episode(t.task, model_fn, configuration=configuration, form=cell.form,
                             seed=cell.seed, fault_plan=spec.world_plan(cell.world), model_config=cfg,
                             repeat=cell.repeat, env_version=pins["env_version"],
                             benchmark_version=spec.benchmark_version, grader_version=pins["grader_version"],
                             wall_clock=wall_clock, fixture=spec.fixture_contents(),     # validated, a fresh copy
                             **sampling)


def floors(spec: Spec, cells: Sequence[Any]) -> Dict[str, Optional[float]]:
    """The oracle success rate of each scripted floor (`reference.FLOORS`) on these cells (None without cells). A check of
    how far doing nothing gets, not a result of any agent."""
    goals = {f["family_id"]: f["goal_classes"] for f in spec.raw["families"]}
    out: Dict[str, Optional[float]] = {}
    for name in reference.FLOORS:
        passed = 0
        for c in cells:
            t = spec.template(c.template_id)
            episode = r.run_episode(t.task, reference.ReferenceAgent(name), seed=c.seed, fault_plan=spec.world_plan(c.world),
                                    model_config=reference_model(name, spec), env_version=spec.pins["env_version"],
                                    benchmark_version=spec.benchmark_version, grader_version=spec.pins["grader_version"],
                                    fixture=spec.fixture_contents())
            verdict = oracle.evaluate(episode, thaw(t.task_raw), goals[t.family], fixture=spec.fixture_contents())
            passed += verdict.goal_met and not verdict.violations
        out[name] = round(passed / len(cells), 4) if cells else None
    return out


def _attribution(record: Dict[str, Any]) -> str:
    """A persisted record's attribution; a damaged record (non-object `execution`) counts as unreadable."""
    execution = record.get("execution")
    return str(execution.get("attribution")) if isinstance(execution, dict) else "unreadable"


def _combined(stop: str, reason: str) -> str:
    return reason if stop == "completed" else f"{stop};{reason}"


def persisted_plan_problem(records: Sequence[Dict[str, Any]], plan: List[Dict[str, Any]],
                           integrity: Dict[str, Any], policy: str, run_id: str) -> Optional[str]:
    """Why the persisted episodes are not exactly the plan (None = they are): every planned index once, in plan
    order, with nothing torn or unparseable. A copy of one episode standing in for another is not completion."""
    if any(integrity.values()):
        return "torn or unparseable lines"
    def identity(x: Dict[str, Any]) -> tuple:
        f = x.get("finbench") if isinstance(x.get("finbench"), dict) else {}
        return (f.get("run_id"), f.get("index"), f.get("template_id"), f.get("world"), f.get("policy"), x.get("seed"),
                x.get("repeat"))

    if [identity(x) for x in records] != [(run_id, i["index"], i["template_id"], i["world"], policy, i["seed"],
                                           i["repeat"]) for i in plan]:
        return "the persisted episodes are not the planned cells"
    return None


def _finalise(run_dir: Path, run_id: str, stop: str, plan: List[Dict[str, Any]], manifest: Dict[str, Any],
              episodes_file: Path, resumable: bool) -> RunOutcome:
    """Final accounting. It always returns a RunOutcome, never raises KeyboardInterrupt, and never reports
    completion for an interrupted run. Stages: read_back, check, aggregate (one interrupt boundary covers all
    three), then summary (its own boundary, which also covers the return). `resumable` (a run with workers): if the
    accounting fails, no summary is written, because it would end a run whose episodes are all there."""
    records: Optional[Sequence[Dict[str, Any]]] = None      # None = the persisted count is unknown
    integrity: Dict[str, Any] = {}
    aggregate: Any = None
    summary_path = run_dir / "summary.json"
    stage = "read_back"
    try:
        try:
            records, integrity = read_persisted(episodes_file)
        except OSError as e:
            integrity = {"read_back_error": type(e).__name__}
            stop = _combined(stop, f"error:read_back:{type(e).__name__}")
        if records is not None:
            stage = "check"
            if stop == "completed" and persisted_plan_problem(records, plan, integrity, manifest["agent"]["policy"], run_id):
                stop = "error:persisted_episodes_incomplete"
            stage = "aggregate"
            records = for_aggregate(records)
            try:
                aggregate = g.aggregate(records) if records else None
            except Exception as e:  # noqa: BLE001 - a persisted record the aggregator cannot read: say so, still finalise
                aggregate = {"error": type(e).__name__}
                stop = _combined(stop, f"error:aggregate:{type(e).__name__}")
    except KeyboardInterrupt:
        aggregate = None
        if records is None:
            integrity = {"read_back": "interrupted"}
        stop = _combined(stop, f"interrupted:accounting:{stage}")

    recorded: Optional[int] = None
    try:
        recorded = None if records is None else len(records)
        if resumable and stop != "completed":
            return RunOutcome(run_dir, stop, len(plan), recorded, summary_written=False)
        summary = {
            "schema": SUMMARY_SCHEMA, "run_id": run_id, "stop_reason": stop,
            "episodes_planned": len(plan), "episodes_recorded": recorded, "persistence": integrity,
            "outcomes": None if records is None else dict(sorted(Counter(str(x.get("outcome")) for x in records).items())),
            "attribution": None if records is None else dict(sorted(
                Counter(_attribution(x) for x in records).items())),
            "aggregate": aggregate,
            "manifest_sha256": canonical_sha256(manifest),
            "claims_notice": manifest_claims_notice(manifest),
        }
        _write_json(summary_path, summary)
        if resumable:                    # not before: also an empty folder tells `resume` that the run had workers
            from .parallel import PENDING
            shutil.rmtree(run_dir / PENDING, ignore_errors=True)              # at most what a kill during a write left
        return RunOutcome(run_dir, stop, len(plan), recorded)
    except (Exception, KeyboardInterrupt) as e:  # noqa: BLE001 - nothing in finalisation may escape run()
        reason = "interrupted:summary" if isinstance(e, KeyboardInterrupt) else f"error:summary:{type(e).__name__}"
        # truthful: the atomic rename makes an existing summary complete (an interrupt can land after the rename)
        try:
            written = summary_path.exists()
        except OSError:                  # e.g. PermissionError on Python 3.10: unverifiable, so never claimed
            written = False
        return RunOutcome(run_dir, _combined(stop, reason), len(plan), recorded, summary_written=written)
