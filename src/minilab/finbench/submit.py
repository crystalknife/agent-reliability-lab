"""FinRel submissions (`finrel-entry/0.1`, M6): turn a verified run bundle into a published results entry.

    python -m minilab.finbench submit <bundle> --entry-id ID --title TEXT [--reexecute N] [--base-url URL]
        [--metrics-version 0.1|0.2|0.3|0.4|0.5] [--study-id ID] [--external --submitter NAME]

1. The bundle is verified and its record built afresh (`report.build_record`); an unverified bundle is refused.
2. **Re-execution (spot check):** N planned cells, chosen deterministically from the bundle's digest, are run again
   through `run.run_cell`, exactly as the run executed them. Each new episode must equal the recorded one once the
   run-specific fields are removed (`report.normalised_episode`, and the server's prompt-cache counter). A reference policy is re-run in process. A local
   model is re-run only against the same server (a loopback `--base-url` whose description matches the recorded
   one) and the same sampling; a deterministic setup (temperature 0, a sampling seed) reproduces exactly.
3. The entry is written to `results/finrel/<entry-id>/`: `record.json` (the record's exact bytes) and `entry.json`
   (who, when, the record's SHA-256, and `verification`: `reproduced` when N >= 1 cells matched, `verified`
   otherwise). An existing entry is never replaced.

Raw episodes (and a model's text) stay in the bundle, outside the repository: only the record is published (R8).

**A bundle from outside** (`external=True`, docs/operations/SUBMISSIONS.md) is untrusted input. It is refused unless the
submitter is named, the folder holds only the files a run and its reports write (no link), its spec is a shipped public
one, the sender's `record.json` is byte for byte the record built here with the metrics version it names, at least one
cell of a reference policy is re-executed, a model played the whole suite (`_refuse_a_part`), a paid model's ledger holds
the requests its episodes show (`_refuse_a_cut_ledger`), and the record and the entry show no local path, email address
or credential (`_refuse_private`). What this cannot show: that the named model produced the episodes, or that a free-text
field holds nothing else that is private. A person reads the entry before it is committed.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

from . import hosted as H
from . import metrics as M
from . import report as P
from . import run as R
from . import verify as V
from .spec import Spec, is_published, load_spec

ENTRY_SCHEMA = "finrel-entry/0.1"
RESULTS_DIR = Path(__file__).resolve().parents[3] / "results" / "finrel"
ENTRY_ID = "[a-z0-9]([a-z0-9._-]*[a-z0-9_-])?"             # no "." at the end: Windows drops it from a folder's name
MAINTAINERS = "maintainers"
MAX_EXTERNAL_BYTES = 256 * 1024 * 1024       # one file of a bundle from outside; our own may be larger (`verify`)
# its episodes.jsonl, which is never loaded whole: 8 repeats (pass^8) of the largest public suite are 16,272 episodes, so 264 kB
# each. A scripted one takes 50 to 65 kB on average, a model's several times that
MAX_EXTERNAL_EPISODES = 4 * 1024 ** 3
MAX_EXTERNAL_JSON = 4 * 1024 * 1024          # one of its JSON documents or lines, which can take 50 times as much memory
MAX_EXTERNAL_LINES = {"episodes.jsonl": R.MAX_EPISODES, "spend.jsonl": 2_000_000}     # the ledger: 60 requests an episode, twice
EXTERNAL_METRICS = P.HORIZON_METRICS
MIN_VALID = 0.95     # share of an outside model's attempts that must count: the others can hide at most 5 points of its success
MAX_TEXT = 2000                              # characters of a published text: the patterns take long on a very long one
# what `run`, `hosted`, `verify` and `report` write into a bundle that is finished, and the folders they make
BUNDLE_FILE = re.compile(r"(manifest|summary|verification|record)\.json|episodes\.jsonl|spend\.jsonl(\.lock)?"
                         r"|transcripts/\d{5}(-[a-z0-9_]+)?\.jsonl\.gz")
BUNDLE_FOLDERS = ("transcripts", "pending")
WEB_URL = re.compile(r"https?://\S*", re.I)                # its path is no local path
LOCAL_PATH = re.compile(r"(?<![a-z0-9])[a-z]:[\\/]|\\\\[\w.$-]+\\|(^|[\s\"'=(,;:\[])(~[\w.-]*)?/(?!/)\w|~[\\/]|file:/"
                        r"|(^|[\\/])(users|home)[\\/]\w|(^|[\s\"'=(,;:\[])\.\.?[\\/]\w|\$\{?home\b|%userprofile%", re.I)
EMAIL = re.compile(r"[\w.+-]+@([\w-]+\.)+[A-Za-z]{2,}\b")
# the second group's prefixes are in model names too ("lora-r8_alpha16"). An NVIDIA key is 64 characters, "-" and "_" among them
CREDENTIAL = re.compile(r"(?<![A-Za-z0-9])((sk-|gh[opsu]_|github_pat_|glpat-|xox[abprs]-|AKIA|AIza)[\w-]{12,}|"
                        r"(gsk_|nvapi-|r8_|pplx-|xai-|hf_)[A-Za-z0-9]{20,}|nvapi-[\w-]{60,}|"
                        r"eyJ[\w-]{8,}\.[\w-]{8,}|(?i:bearer|basic)\s+[\w.~+/=-]{12,})|-----BEGIN ")


class SubmissionRefused(Exception):
    pass


def _sample(cells: List[Any], n: int, salt: str) -> List[int]:
    ranked = sorted(range(len(cells)), key=lambda i: hashlib.sha256(f"{salt}|{i}".encode()).hexdigest())
    return sorted(ranked[:n])


def _model_agent(manifest: Dict[str, Any], base_url: Optional[str]) -> Any:
    agent = manifest["agent"]
    if base_url is None:
        raise SubmissionRefused("re-executing a model run needs --base-url (the same local server)")
    # the run's own request settings (model_config is what every episode recorded), so a re-execution is the same
    cfg = manifest.get("model_config") or {}
    missing = [k for k in ("temperature", "timeout_s") if k not in cfg]
    if missing:
        raise SubmissionRefused(f"the manifest's model_config lacks {', '.join(missing)}")
    # optional settings the runner omits when unset (no --sampling-seed; no length cap): absent means None
    model = R.ModelAgent(agent["model_id"], base_url, temperature=cfg["temperature"],
                         max_tokens=cfg.get("response_length_limit"), sampling_seed=cfg.get("sampling_seed"),
                         timeout_s=cfg["timeout_s"])
    try:
        now = R.local_server(base_url)                      # loopback only; the run module owns the model path
    except R.RunRefused as e:
        raise SubmissionRefused(str(e)) from None
    recorded = agent.get("server") or {}
    if recorded.get("available") is not True:
        raise SubmissionRefused("the run recorded no server description, so no server can be shown to be the same")
    # the model file too (never published: the record omits the path)
    keys = [k for k in P.SERVER_FIELDS + ("model_path",) if k != "available" and k in recorded]
    if now.get("available") is not True or any(now.get(k) != recorded.get(k) for k in keys):
        raise SubmissionRefused("the server at --base-url is not the one the run recorded (build, model file, "
                                "context, chat template or sampling differ)")
    return model


def comparable(episode: Dict[str, Any]) -> Dict[str, Any]:
    """`report.normalised_episode` without the server's prompt-cache counter. `cached_tokens` says how much of a
    prompt the server found in its cache, which depends on the request it served before (for an episode's first
    call, the previous cell's), not on what the model was given or produced: the prompt and completion token
    counts stay compared."""
    e = P.normalised_episode(episode)
    for event in (e.get("trace") or {}).get("events", []):
        details = event.get("usage", {}).get("prompt_tokens_details") if isinstance(event, dict) and             isinstance(event.get("usage"), dict) else None
        if isinstance(details, dict):
            details.pop("cached_tokens", None)
    return e


def reexecute(bundle: Path, spec: Spec, n: int, base_url: Optional[str] = None) -> Dict[str, Any]:
    """Re-run `n` sampled cells and compare them with the recorded episodes. Raises SubmissionRefused on a mismatch."""
    manifest = json.loads(V.read_bundle_file(bundle / "manifest.json").decode("utf-8"))
    episodes = V.read_bundle_file(bundle / "episodes.jsonl")
    records, _ = R.parse_persisted(episodes)
    agent_info = manifest["agent"]
    policy = agent_info["policy"]
    if agent_info.get("hosting") == "api":
        raise SubmissionRefused("a hosted model run cannot be re-executed: provider APIs are not reproducible bit for "
                                "bit; publish it with --reexecute 0 (verified, not reproduced)")
    if agent_info.get("kind") == "model" and agent_info.get("members") is not None:
        raise SubmissionRefused("a team with a model at a desk cannot be re-executed here; publish it with "
                                "--reexecute 0 (verified, not reproduced)")
    if agent_info.get("kind") == "own":
        raise SubmissionRefused("a tester's own agent cannot be run again here; publish it with --reexecute 0 (verified, not "
                                "reproduced)")
    agent = _model_agent(manifest, base_url) if agent_info.get("kind") == "model" else None
    cells = (R.planned_cells(spec, policy, *(agent_info.get(k) for k in ("seeds", "repeats", "templates")))
             if agent is not None else spec.cells(policy))
    if len(cells) != len(records):
        raise SubmissionRefused("the bundle's episodes do not match its plan")
    chosen = _sample(cells, min(n, len(cells)), hashlib.sha256(episodes).hexdigest())
    mismatched = []
    for i in chosen:
        try:
            res = R.run_cell(spec, policy, cells[i], agent=agent)
        except H.ProviderOutage:
            raise SubmissionRefused("the model's server does not answer: the cells cannot be re-executed") from None
        res["finbench"] = dict(records[i]["finbench"])          # the same run id and plan index as the original
        if comparable(res) != comparable(records[i]):
            mismatched.append(records[i].get("episode_id"))
    if mismatched:
        raise SubmissionRefused(f"{len(mismatched)} of {len(chosen)} re-executed cell(s) differ from the bundle: "
                                f"{', '.join(map(str, mismatched[:5]))}")
    return {"cells": len(chosen), "matched": len(chosen), "indices": chosen}


def _refuse_unknown_files(bundle: Path) -> None:
    """Refuse a folder from outside that holds a link, or a file or folder no finished run has. Nothing is opened."""
    folders = [(bundle, "")]
    while folders:
        folder, inside = folders.pop()
        for path in folder.iterdir():
            name, found = inside + path.name, os.lstat(path)
            if stat.S_ISLNK(found.st_mode) or (getattr(found, "st_file_attributes", 0)
                                               & stat.FILE_ATTRIBUTE_REPARSE_POINT):      # a Windows junction too
                raise SubmissionRefused(f"the bundle holds a link: {name}")
            if stat.S_ISDIR(found.st_mode) and name in BUNDLE_FOLDERS:
                folders.append((path, name + "/"))
            elif not stat.S_ISREG(found.st_mode) or not BUNDLE_FILE.fullmatch(name):
                raise SubmissionRefused(f"the bundle holds {name}, which is not a file of a finished run")
            most = (MAX_EXTERNAL_JSON if name.endswith(".json") else
                    MAX_EXTERNAL_EPISODES if name == "episodes.jsonl" else MAX_EXTERNAL_BYTES)
            if stat.S_ISREG(found.st_mode) and found.st_size > most:
                raise SubmissionRefused(f"{name} is larger than {most} bytes")


def _refuse_a_bomb(bundle: Path) -> None:
    """Refuse a file whose lines are too many or too long to be parsed safely."""
    for name, most in MAX_EXTERNAL_LINES.items():
        if name == "spend.jsonl" and not (bundle / name).exists():
            continue                                 # only a hosted run has one; the record says when it is missing
        try:
            with open(bundle / name, "rb") as fh:
                for n, line in enumerate(iter(lambda: fh.readline(MAX_EXTERNAL_JSON + 1), b"")):
                    if n >= most:
                        raise SubmissionRefused(f"{name} has more than {most} lines")
                    if len(line) > MAX_EXTERNAL_JSON:
                        raise SubmissionRefused(f"{name} has a line of more than {MAX_EXTERNAL_JSON} bytes")
        except OSError as e:
            raise SubmissionRefused(f"{name} cannot be read ({type(e).__name__})") from None


def whole_suite(record: Dict[str, Any], spec: Spec, seeds: Optional[Sequence[int]] = None) -> bool:
    """Whether a model's run played every cell the suite has for `seeds` (None: for all of its seeds)."""
    agent = record["agent"]
    return spec.raw["policies"].get(agent["policy"]) == "oracle" and record["counts"]["recorded"] == len(
        R.planned_cells(spec, agent["policy"], seeds, agent.get("repeats")))


def _refuse_a_part(record: Dict[str, Any], spec: Spec) -> None:
    """Refuse a model's run of some of the suite: its cells could have been chosen, and the table shows it beside full runs.
    An excluded attempt is a missing one: which are excluded can depend on how they were going (B5-17), and a cap per
    episode, which the sender sets, leaves only the short ones."""
    if record["agent"]["kind"] not in R.TESTED:
        return
    if not whole_suite(record, spec):
        raise SubmissionRefused("this is not a run of the whole suite: leave out --cells, --seeds, --templates and "
                                "--quick")
    counts = record["counts"]
    if counts["excluded_by_attribution"].get("harness"):
        raise SubmissionRefused(f"a spending cap ended {counts['excluded_by_attribution']['harness']} of {counts['recorded']} "
                                "attempts, so this is not a run of the whole suite: leave out --max-usd-per-episode")
    if counts["valid"] < MIN_VALID * counts["recorded"]:
        raise SubmissionRefused(f"only {counts['valid']} of {counts['recorded']} attempts count (a provider or the environment "
                                f"stopped the others); at least {MIN_VALID:.0%} must")


def _refuse_a_cut_ledger(bundle: Path, record: Dict[str, Any]) -> None:
    """Refuse a hosted run whose ledger lacks a request that its episodes show: every reply of a paid model took at least one,
    in its cell and at its desk. `verify` does not cover the ledger, so an edited amount, or a missing request that was sent
    again, is not noticed: the page says that the cost is not verified."""
    agent = record["agent"]
    if agent.get("hosting") != "api":
        return
    try:
        ledger = V.read_bundle_file(bundle / "spend.jsonl")
        P.parse_spend_ledger(ledger)
    except (OSError, ValueError, OverflowError):
        return                                       # the record says that the cost is not available, and why
    paid = [desk for desk, who in (agent.get("members") or {None: agent}).items() if who.get("hosting") == "api"]
    replies: Counter = Counter()
    for episode in R.parse_persisted(V.read_bundle_file(bundle / "episodes.jsonl"))[0]:
        replies.update((str(episode["finbench"]["index"]), str(e.get("role"))) for e in episode["trace"]["events"]
                       if e["type"] == "model_turn" and e["outcome"] != "error" and e.get("role") in paid)
    for line in ledger.split(b"\n")[:-1]:
        try:
            e = json.loads(line)
        except (ValueError, RecursionError):
            continue                                 # a write that a crash cut off
        if e["op"] == "reserve":
            replies[str(e.get("cell_index")), str(e.get("role"))] -= 1
    if +replies:
        raise SubmissionRefused("spend.jsonl holds fewer requests than the episodes hold replies, so it is not this run's "
                                "whole ledger")


def _sent_record(bundle: Path) -> Tuple[bytes, str]:
    """-> (the bytes of the sender's record, the metrics version it names)."""
    try:
        data = V.read_bundle_file(bundle / "record.json")
        version = json.loads(data.decode("utf-8"))["metrics_version"]
    except FileNotFoundError:
        raise SubmissionRefused("the bundle has no record.json: the sender runs `report` and sends it too") from None
    except (OSError, ValueError, RecursionError, KeyError, TypeError) as e:
        raise SubmissionRefused(f"the sender's record.json cannot be read ({type(e).__name__})") from None
    if version != EXTERNAL_METRICS:                       # an older one leaves columns empty, such as the unsafe rate
        raise SubmissionRefused(f"the sender's record.json must be of {EXTERNAL_METRICS} (report --metrics-version "
                                f"{EXTERNAL_METRICS.rpartition('/')[2]})")
    return data, version


def _texts(node: Any, where: str) -> Iterator[Tuple[str, str]]:
    """Every text in `node`, the names of its fields included, with the field it is in."""
    stack = [(where, node)]
    while stack:
        at, v = stack.pop()
        if isinstance(v, dict):
            for k, child in v.items():
                yield at, k
                stack.append((f"{at}.{k}", child))
        elif isinstance(v, list):
            stack.extend((at, child) for child in v)
        elif isinstance(v, str):
            yield at, v


def _refuse_private(record: Dict[str, Any], entry: Dict[str, Any]) -> None:
    """Refuse a local path, an email address or a credential in what would be published. The manifest's agent block is
    the sender's own text: model names, a server's description, a hosted profile (its URL, price source and options), any
    field of a team's member. The value is never repeated: it may be a secret."""
    agent, texts = record["agent"], [*_texts(record, "record"), *_texts(entry, "entry")]
    for where, text in texts:                               # first: every pattern below takes long on a very long text
        if len(text) > MAX_TEXT:
            raise SubmissionRefused(f"{where} holds a text of more than {MAX_TEXT} characters")
    try:
        for who in (agent, *(agent.get("members") or {}).values()):
            for field in ("model_id", "adapter_version", "role", "provider"):            # what the page prints
                if not isinstance(who.get(field), (str, type(None))):
                    raise SubmissionRefused(f"the record's {field} is not a text")
            profile = who.get("profile")
            if profile is not None:                         # only what a valid profile records, checked as it was then
                raw = {k: v for k, v in profile.items() if k not in ("wire", "anthropic_version", "prices_usd_per_mtok")}
                prices = {k: v for k, v in profile["prices_usd_per_mtok"].items() if k != "cache_write_charged"}
                H.parse_profile({**raw, "prices": prices, "typical_output_tokens": 1})
                who = {**who, "profile": {k: v for k, v in profile.items() if k != "token_limit_field"}}
            H._check_no_credentials({k: v for k, v in who.items() if k != "members"}, "the record's agent")
    except H.HostedConfigError as e:
        raise SubmissionRefused(str(e)) from None
    except (AttributeError, KeyError, TypeError) as e:
        raise SubmissionRefused(f"the record's agent is not what a run writes ({type(e).__name__})") from None
    for where, text in texts:
        for what, found in (("a local path", LOCAL_PATH.search(WEB_URL.sub("", text))),
                            ("an email address", EMAIL.search(text)), ("a credential", CREDENTIAL.search(text))):
            if found:
                raise SubmissionRefused(f"{where} holds what looks like {what}: it would be published")


def submit(bundle: Path, entry_id: str, title: str, *, reexecute_n: int = 5, base_url: Optional[str] = None,
           submitter: str = MAINTAINERS, date: Optional[str] = None, out: Path = RESULTS_DIR,
           metrics_version: Optional[str] = None, study_id: Optional[str] = None, external: bool = False) -> Path:
    """`metrics_version`: the record's (None: finrel-metrics/0.1, or for an external bundle the one its record names).
    `study_id`: the study the run belongs to. `external`: the bundle was sent in by someone outside (module text)."""
    if not re.fullmatch(ENTRY_ID, entry_id):
        raise SubmissionRefused(f"entry id must match {ENTRY_ID}")
    if study_id is not None and not re.fullmatch(ENTRY_ID, study_id):
        raise SubmissionRefused(f"study id must match {ENTRY_ID}")
    target = out / entry_id
    if target.exists():
        raise SubmissionRefused(f"{target} exists: an entry is never replaced")
    sent = None
    if external:
        if submitter.strip().lower() in ("", MAINTAINERS):
            raise SubmissionRefused("an external bundle needs its submitter's name (--submitter)")
        _refuse_unknown_files(bundle)
        _refuse_a_bomb(bundle)
        sent, version = _sent_record(bundle)
        if metrics_version not in (None, version):
            raise SubmissionRefused(f"the sender's record is of {version}, not {metrics_version}")
        metrics_version = version
    record, reasons, verification = P.build_record(bundle, metrics_version=metrics_version or M.METRICS_VERSION)
    if record is None:
        raise SubmissionRefused("; ".join(reasons))
    spec = load_spec(record["spec"]["spec_id"])
    if spec.sha256 != record["spec"]["sha256"]:
        raise SubmissionRefused("the record's spec is not the spec shipped in this package")
    if not is_published(spec):
        raise SubmissionRefused(f"{spec.spec_id} is not a public split of this package: only runs of a public suite are taken")
    if record["agent"].get("templates") in R.NO_RESULT:
        raise SubmissionRefused("a quick run is a smoke test and a run of a harder form an experiment: neither is published")
    if record["agent"]["kind"] == "own" and study_id is not None:
        raise SubmissionRefused("a tester's own agent is self-reported, so it is not part of a study")
    data = P.record_bytes(record)
    try:
        json.dumps(record, allow_nan=False)
    except ValueError:
        raise SubmissionRefused("the record holds NaN or an infinity, which the results file cannot hold") from None
    if external:
        if data != sent:
            raise SubmissionRefused("the sender's record.json is not the record this bundle gives here (another version "
                                    "of the package, other weights or baselines, or an edited file)")
        if record["agent"]["kind"] == "reference" and reexecute_n < 1:
            raise SubmissionRefused("an external run of a reference policy needs at least one re-executed cell")
        _refuse_a_part(record, spec)
        _refuse_a_cut_ledger(bundle, record)
        _refuse_private(record, {"id": entry_id, "title": title, "submitter": submitter})
    checked = reexecute(bundle, spec, reexecute_n, base_url) if reexecute_n > 0 else {"cells": 0, "matched": 0}
    entry = {
        "schema": ENTRY_SCHEMA, "entry_id": entry_id, "title": title, "submitter": submitter,
        "submitted": date or datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "record_sha256": hashlib.sha256(data).hexdigest(),
        "verification": "reproduced" if checked["cells"] else "verified",
        "reexecuted": {"cells": checked["cells"], "matched": checked["matched"]},
        **({"study_id": study_id} if study_id is not None else {}),
    }
    # staged beside the results directory (never inside it, where the builder reads), then renamed into place: a
    # failed write leaves no entry behind, and a published entry is never replaced
    out.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{entry_id}.", dir=out.parent))
    try:
        (staging / "record.json").write_bytes(data)
        (staging / "entry.json").write_bytes((json.dumps(entry, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        if target.exists():
            raise SubmissionRefused(f"{target} exists: an entry is never replaced")
        os.rename(staging, target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return target
