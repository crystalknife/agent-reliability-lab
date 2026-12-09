"""Cloudflare Pages API helper for the production deploy job (standard library only).

    python scripts/ci/cloudflare_pages.py current             # writes id=, commit=, host= for the live production deployment
    python scripts/ci/cloudflare_pages.py rollback DEPLOY_ID  # makes DEPLOY_ID the production deployment again

Environment: CLOUDFLARE_API_TOKEN (Pages Write; never printed), CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_PAGES_PROJECT.
Outputs are appended to $GITHUB_OUTPUT when it is set, and printed otherwise. CLOUDFLARE_API_BASE overrides the
API base for tests; only https, or http on loopback, is accepted.
API: https://developers.cloudflare.com/api/resources/pages/subresources/projects/
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.cloudflare.com/client/v4"
ACCOUNT = re.compile(r"^[0-9a-f]{32}$")
PROJECT = re.compile(r"^[a-z0-9][a-z0-9-]{0,57}$")
DEPLOYMENT = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
HOST = re.compile(r"^[a-z0-9][a-z0-9-]*\.pages\.dev$")
SHA = re.compile(r"^[0-9a-f]{40}$")


class Fail(Exception):
    pass


def _env(name: str, pattern: re.Pattern | None = None) -> str:
    value = os.environ.get(name, "").strip()
    if not value or (pattern and not pattern.match(value)):
        raise Fail(f"{name} is missing or malformed")
    return value


def _base() -> str:
    base = os.environ.get("CLOUDFLARE_API_BASE", API).rstrip("/")
    if not (base.startswith("https://") or re.match(r"^http://127\.0\.0\.1:\d+$", base)):
        raise Fail("CLOUDFLARE_API_BASE must be https (or http on 127.0.0.1 for tests)")
    return base


def _call(method: str, path: str) -> dict:
    req = urllib.request.Request(f"{_base()}{path}", method=method, headers={
        "Authorization": f"Bearer {_env('CLOUDFLARE_API_TOKEN')}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            body = json.load(res)
    except urllib.error.HTTPError as e:
        raise Fail(f"{method} {path}: HTTP {e.code}") from None   # the body may echo request details; not printed
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise Fail(f"{method} {path}: {type(e).__name__}") from None
    if not isinstance(body, dict) or body.get("success") is not True:
        raise Fail(f"{method} {path}: API reported failure")
    return body


def _project_path() -> str:
    return f"/accounts/{_env('CLOUDFLARE_ACCOUNT_ID', ACCOUNT)}/pages/projects/{_env('CLOUDFLARE_PAGES_PROJECT', PROJECT)}"


def current() -> dict[str, str]:
    """The live production deployment (empty id and commit before the first one) and the project's pages.dev host."""
    result = _call("GET", _project_path()).get("result") or {}
    host = result.get("subdomain") or ""
    if not HOST.match(host):
        raise Fail("project has no valid pages.dev subdomain")
    canonical = result.get("canonical_deployment") or {}
    dep_id = canonical.get("id") or ""
    commit = ((canonical.get("deployment_trigger") or {}).get("metadata") or {}).get("commit_hash") or ""
    if dep_id and not DEPLOYMENT.match(dep_id):
        raise Fail("current production deployment id is malformed")
    return {"id": dep_id, "commit": commit if SHA.match(commit) else "", "host": host}


def rollback(dep_id: str) -> dict[str, str]:
    if not DEPLOYMENT.match(dep_id):
        raise Fail("deployment id is malformed")
    _call("POST", f"{_project_path()}/deployments/{dep_id}/rollback")
    return {"rolled_back_to": dep_id}


def main(argv: list[str]) -> int:
    try:
        if argv[:1] == ["current"] and len(argv) == 1:
            out = current()
        elif argv[:1] == ["rollback"] and len(argv) == 2:
            out = rollback(argv[1])
        else:
            print("\n".join(__doc__.strip().splitlines()[2:4]), file=sys.stderr)
            return 2
    except Fail as e:
        print(f"::error title=Cloudflare Pages API::{e}")
        return 1
    lines = "".join(f"{k}={v}\n" for k, v in out.items())
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(lines)
    print(lines, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
