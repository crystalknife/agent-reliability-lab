"""Publish one run of the live store on the public site, while it runs.

    python -m minilab.live.publish --db live.sqlite                 # the run that is going now; ends when it has ended
    python -m minilab.live.publish --db live.sqlite --run <id>      # this one, also when it has ended
    python -m minilab.live.publish --remove <id>                    # take a published run down
    python -m minilab.live.publish --key-digest                     # what the site is given instead of the key

It is a process of its own: a run never waits for the network and never notices a failed upload. The key is read from
ARL_LIVE_KEY only. What is sent is `snapshot`: totals, one letter for each trial, and names, counts and outcomes of the
latest trials. Only runs of public tasks can be sent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from ..tasks import TASKS
from .sanitize import assert_safe
from .server import DEFAULT_DB, STALE_AFTER_S, run_detail
from .store import RunStore

SITE = "https://agent-reliability-lab.pages.dev"
KEY = "ARL_LIVE_KEY"
LATEST = 30                                     # trials sent in detail: the site has 10 ms of processor time for an update
TRIAL_FIELDS = ("run_id", "task_id", "seq", "state", "trial_status", "passed", "failure", "termination_reason",
                "fault_origin", "fault_attribution", "fault_basis", "model_requests", "tool_calls", "tool_activity")
TASK_FIELDS = ("task_id", "family", "declared_depth", "depth_status", "candidate_depths", "trials", "valid", "excluded",
               "passed", "rate")
GIVE_UP_AFTER = 24                              # failed attempts in a row
SILENT_S = 3600                                 # a killed run says "running" for ever; one episode of a slow model takes minutes


class PublishRefused(Exception):
    """This run, address or key cannot be used. Trying again would not help."""


def check_public(config):
    """Refuse a run of anything but the tasks this repository publishes."""
    if config["framework"] == "finrel":
        from ..finbench.spec import SpecError, is_published, load_spec
        try:
            spec = load_spec(config.get("suite") or "")
        except (SpecError, OSError) as e:
            raise PublishRefused(f"the run's suite is not in this package ({type(e).__name__})") from None
        if not is_published(spec) or spec.sha256 != config.get("suite_sha256"):
            raise PublishRefused("the run's suite is not a public suite of this package")
    elif not config["task_ids"] or not set(config["task_ids"]) <= {t["task_id"] for t in TASKS}:
        raise PublishRefused("the run has tasks that are not in the public task list")


def snapshot(store, experiment_id, now):
    detail = run_detail(store, experiment_id, now)
    if detail is None:
        raise PublishRefused("no recorded run has this id")
    config = detail["experiment"]["config"]
    check_public(config)
    trials = detail["trials"]
    analytics = detail["analytics"]
    manifest = {k: v for k, v in (config.get("manifest") or {}).items()     # a field that says "not recorded" says nothing
                if not (isinstance(v, dict) and v.get("status") == "unavailable")}
    out = {"experiment": {**detail["experiment"], "config": {**config, "manifest": manifest}},
           "analytics": {**analytics, "by_task": [{k: t[k] for k in TASK_FIELDS} for t in analytics["by_task"]]},
           "trials": [{k: t[k] for k in TRIAL_FIELDS if t.get(k) is not None} for t in trials[-LATEST:]]}
    # the analytics are counts over records that were checked when they were stored; a counter may be named after a
    # violation class, such as `authorization`, which is a forbidden field name elsewhere
    assert_safe({"config": out["experiment"]["config"], "error": out["experiment"]["error"], "trials": out["trials"]})
    return {**out, "outcomes": detail["outcomes"]}


def send(site, key, experiment_id, body=None):
    """PUT the snapshot, or DELETE the run when there is none. An address or key the site refuses is final."""
    url = urlsplit(site)
    if url.scheme != "https" and url.hostname not in ("127.0.0.1", "localhost"):
        raise PublishRefused("the site must be an https address: the key is sent to it")
    req = urllib.request.Request(f"{site.rstrip('/')}/api/v1/live/{experiment_id}", data=body,
                                 method="PUT" if body else "DELETE",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          "User-Agent": "arl-live-publish/1"})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            res.read()
    except urllib.error.HTTPError as e:
        with e:
            said = f"HTTP {e.code} " + " ".join(e.read(300).decode("utf-8", "replace").split())
        if e.code < 500 and e.code not in (408, 429):
            raise PublishRefused(f"the site refused it: {said}") from None
        raise ConnectionError(said) from None


def follow(store, experiment_id, site, key, every, *, sleep=time.sleep, clock=time.time, out=sys.stderr):
    """Send the run every few seconds until it has ended and its last state has arrived. Returns how often it was sent."""
    sent = failed = 0
    while True:
        doc = snapshot(store, experiment_id, clock())
        try:
            send(site, key, experiment_id, json.dumps(doc, separators=(",", ":")).encode())
            sent, failed = sent + 1, 0
        except OSError as e:                    # no network, a timeout or a server error: the next round tries again
            failed += 1
            print(f"not sent, attempt {failed}: {e}", file=out, flush=True)
            if failed >= GIVE_UP_AFTER:
                raise PublishRefused(f"{failed} attempts in a row failed") from None
        if not failed and doc["experiment"]["status"] in ("completed", "failed"):
            return sent
        if clock() - doc["experiment"]["updated_at"] > SILENT_S:
            raise PublishRefused("the run has recorded nothing for an hour; if it is still going, start this again with --run")
        sleep(every)


def going(store, wait, *, sleep=time.sleep, clock=time.time):
    """The newest run that is going now. A finished one is never picked here: it is published only when it is named."""
    for left in range(wait, -1, -1):
        runs = store.list_experiments()
        for r in runs:
            if r["status"] not in ("completed", "failed") and clock() - r["updated_at"] <= STALE_AFTER_S:
                return r["experiment_id"]
        if left:
            sleep(1)
    raise PublishRefused("no run is going in this database; to publish a finished one, name it with --run"
                         + "".join(f"\n  {r['experiment_id']}  {r['status']}" for r in runs[:10]))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m minilab.live.publish", description="Publish one run on the public site.")
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="the database of --live-db (default: %(default)s)")
    p.add_argument("--run", default=None, help="the run's id (default: the run that is going now)")
    p.add_argument("--site", default=SITE, help="default: %(default)s")
    p.add_argument("--every", type=float, default=5, help="seconds between two updates (default 5, at least 2)")
    p.add_argument("--wait", type=int, default=60, help="seconds to wait for a run to start (default 60)")
    p.add_argument("--remove", metavar="ID", default=None, help="take this run off the site")
    p.add_argument("--key-digest", action="store_true", help=f"print the SHA-256 of {KEY}, for the site's LIVE_KEY_SHA256")
    a = p.parse_args(argv)
    key = os.environ.get(KEY, "").strip()
    try:
        if len(key) < 32:
            raise PublishRefused(f"set {KEY} to a random key of at least 32 characters (docs/deployment/PUBLIC_API.md)")
        if a.key_digest:
            print(hashlib.sha256(key.encode()).hexdigest())
        elif a.remove:
            send(a.site, key, a.remove)
            print(f"removed {a.remove}")
        else:
            store = RunStore(a.db)
            run = a.run or going(store, a.wait)
            print(f"publishing {run} at {a.site.rstrip('/')}/live/runs/{run}", flush=True)
            print(f"done: sent {follow(store, run, a.site, key, max(a.every, 2))} times")
    except (PublishRefused, OSError) as e:
        print(f"not published: {e if isinstance(e, PublishRefused) else type(e).__name__}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("stopped; the site shows the last update until you send another or remove it", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
