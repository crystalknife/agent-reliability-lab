"""Hosted (paid) model runs for FinRel: provider profiles, a dollar spending cap, raw transcripts, a cost estimate
and a one-request provider check.

A hosted run is a model run (`agent.kind == "model"`) whose manifest also records `hosting: "api"`, the provider,
the profile (with the prices used for accounting) and the budget. Everything a local model run guarantees still
holds: the same runner, grader, plan, bundle files and `verify`. What differs:

- **Profiles, not flags.** A profile file names each model: provider, model id, prices (USD per million tokens, with
  the date they were checked), the per-response output cap and provider options. A profile with no prices is
  refused, because the spending cap is computed from them. The credential is only ever an `env:NAME` reference.
- **Spending cap.** Before every request attempt the worst case (the request's prompt as if uncached, plus the full
  output cap) is reserved against the run's budget (and, when given, a pilot-wide budget shared by several runs).
  When a reservation does not fit, the run stops with `stopped:budget:<scope>` *before* sending. After the response,
  the reservation is settled at the cost of the reported usage (the larger of the list-price cost and the
  provider-reported cost, when there is one). A failed attempt whose billing is unknown (timeout, transport error,
  5xx) stays charged at its reservation; a 4xx refusal is settled at zero. The ledger is `spend.jsonl` in the bundle
  (append-only, one line per reservation and settlement), so a resumed run continues from what was spent.
  A provider that bills more than its own output cap can overshoot by at most one request.
- **Budget stops are resumable.** A budget stop leaves the bundle without `summary.json`; `resume` with a larger
  budget runs only the missing cells. The episode in flight when the budget ran out is not written (its cell runs
  again on resume); its spend stays in the ledger.
- **Transcripts.** Every attempt's request body and the provider's response (credential-redacted) are kept in
  `transcripts/<plan index>.jsonl.gz`, so cost, routing and refusals can be audited later. Extra files in a bundle do
  not affect `verify`.
- **No silent model swaps.** OpenRouter model fallbacks (`models`, `route`) and Anthropic server-side fallbacks are
  refused; refusals are recorded as provider-attributed model errors.
- **Not re-executable.** Hosted APIs are not bit-for-bit reproducible, so `submit` refuses to re-execute a hosted
  run's cells (`--reexecute 0` publishes it as verified, not reproduced).

Nothing in this module sends a request unless a caller passes `approve_paid=True` (the CLI's `--approve-paid-run`).
`estimate_run` never sends anything and needs no credential.
"""

from __future__ import annotations

import copy
import gzip
import json
import math
import os
import re
import secrets
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..bankops import grading as g
from ..bankops import models as m
from ..bankops import runner as r

PROFILES_SCHEMA = "finbench-hosted-profiles/0.1"
DEFAULT_PROFILES = Path.home() / ".arl" / "finbench" / "profiles.json"
DEFAULT_PROBE_LEDGER = Path.home() / ".arl" / "finbench" / "probe-spend.jsonl"
PROBE_TRANSCRIPT_DIR = "probe-transcripts"     # beside the probe ledger: one gzip transcript per probe
HOSTED_ADAPTER_VERSION = "finbench-hosted/0.1.0"
ANTHROPIC_VERSION = "2026-10-21"
HOSTED_CLAIMS_NOTICE = ("Pilot with hosted language models through provider APIs: descriptive only. Provider-side "
                        "model versions, routing and sampling can change without notice, and responses are not "
                        "reproducible bit for bit. Not evidence of real-world financial safety, not a model ranking, "
                        "and no statistical claim.")

# provider -> wire protocol, API root and the environment variable the credential is read from (by reference only)
PROVIDERS: Dict[str, Dict[str, str]] = {
    "openrouter": {"wire": "openai", "base_url": "https://openrouter.ai/api/v1",
                   "credential_ref": "env:OPENROUTER_API_KEY"},
    "openai": {"wire": "openai", "base_url": "https://api.openai.com/v1", "credential_ref": "env:OPENAI_API_KEY"},
    "anthropic": {"wire": "anthropic", "base_url": "https://api.anthropic.com/v1",
                  "credential_ref": "env:ANTHROPIC_API_KEY"},
    "gemini": {"wire": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "credential_ref": "env:GEMINI_API_KEY"},
    "deepseek": {"wire": "openai", "base_url": "https://api.deepseek.com/v1", "credential_ref": "env:DEEPSEEK_API_KEY"},
}
INTERFACES = {"openai": "openai-compatible chat completions, hosted (minilab.finbench.hosted)",
              "anthropic": "anthropic messages api (minilab.finbench.hosted)"}

_PROFILE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EFFORTS = ("low", "medium", "high", "xhigh", "max")
# request fields a profile's extra_body may never set: the harness owns them, and the last three would let the
# provider answer with a different model than the one recorded
_RESERVED_BODY_KEYS = ("model", "messages", "tools", "tool_choice", "max_tokens", "max_completion_tokens",
                       "temperature", "seed", "stream", "models", "route", "fallbacks")
CACHE_WRITE_DEFAULT_MULTIPLIER = 1.25
_CREDENTIAL_WORDS = ("key", "secret", "token", "password", "authorization")
CHARS_PER_TOKEN_UPPER = 3.0      # reservations count a prompt's bytes / 3 as tokens (JSON-heavy text is ~3.5-4)
_OBSERVATION_PREFIX = "observation: "     # the runner's observation messages (minilab.models.local)
REQUEST_OVERHEAD_TOKENS = 500    # tokens a provider adds around a request (tool-use system text, chat template)


class HostedConfigError(m.ConfigError):
    """A profile or hosted-run setting is invalid. Never echoes a value that could be a credential."""


class BudgetExhausted(Exception):
    """A reservation did not fit a budget: nothing was sent. Not a ModelError, so it is never recorded as an episode
    outcome: it stops the run (`stopped:budget:<scope>`), and the bundle stays resumable."""

    def __init__(self, scope: str, needed_usd: float, committed_usd: float, budget_usd: float):
        super().__init__(f"{scope} budget: ${committed_usd:.4f} committed of ${budget_usd:.2f}; the next step "
                         f"needs up to ${needed_usd:.4f}")
        self.scope, self.needed_usd, self.committed_usd, self.budget_usd = scope, needed_usd, committed_usd, budget_usd


class EpisodeBudgetStop(m.ModelError):
    """The episode reached --max-usd-per-episode. The request is not sent; the episode ends and is recorded as
    excluded (not the agent's failure), and the run goes on to the next cell."""
    kind, origin = "budget_stop", "harness"


class ModelMismatchError(m.ModelError):
    """The provider says a different model answered than the profile names (a fallback or a re-route). The answer
    is not used, so the episode is not scored as the profile's model."""
    kind, origin = "model_mismatch", "provider"


class ProviderOutage(Exception):
    """Several provider errors in a row, or a refused key or account: the run stops, unfinished and resumable, rather
    than paying for cells that the provider cannot serve."""

    def __init__(self, consecutive: int, last_kind: str):
        super().__init__(f"{consecutive} provider error(s) in a row (last: {last_kind}); the run stopped and can be "
                         "resumed once the provider recovers")
        self.consecutive, self.last_kind = consecutive, last_kind
        self.scope = "provider_errors"


MAX_CONSECUTIVE_PROVIDER_ERRORS = 5


def served_model_matches(requested: str, served: Any, accepted: Sequence[str] = ()) -> bool:
    """True when the provider's `model` field names the requested model: the same id (an OpenRouter ":variant"
    suffix on the request ignored), the same id with a dated snapshot suffix (gpt-x -> gpt-x-2026-01-01), Gemini's
    "models/" prefix, or a name the profile lists in `accepted_served_models` (for aliases and router slugs that
    resolve to another name). A missing field cannot be checked and passes (it is still recorded as missing)."""
    if served is None:
        return True
    if not isinstance(served, str):
        return False
    served = served[len("models/"):] if served.startswith("models/") else served
    if served in accepted:
        return True
    for want in {requested, requested.split(":", 1)[0]}:
        if served == want or re.fullmatch(re.escape(want) + r"-\d{4}-?\d{2}-?\d{2}", served):
            return True
    return False


class RefusalError(m.ModelError):
    """The provider's safety system declined the request (`stop_reason: "refusal"`). Provider-attributed: the model
    produced no action. No fallback model is tried, so the recorded model is the one that answered."""
    kind, origin = "refusal", "provider"


# -- profiles ---------------------------------------------------------------------------------------------------
def _finite_positive(value: Any, allow_zero: bool = True) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            and (value >= 0 if allow_zero else value > 0))


def _check_no_credentials(value: Any, where: str) -> None:
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, dict):
            for k, child in v.items():
                name = str(k).lower()
                words = [w for w in _CREDENTIAL_WORDS if w in name]
                if words == ["token"] and name.endswith("tokens"):     # e.g. reasoning.max_tokens: a count
                    words = []
                if words:
                    raise HostedConfigError(f"{where}: field {k!r} looks like a credential; credentials are read "
                                            "from the environment only")
                stack.append(child)
        elif isinstance(v, list):
            stack.extend(v)
        elif isinstance(v, str) and v.lower().startswith(("sk-", "bearer ")):
            raise HostedConfigError(f"{where}: a value looks like a credential")


@dataclass(frozen=True)
class Prices:
    """USD per million tokens. `cached_input` (prompt-cache reads) defaults to the input price, which over-states
    cost. `cache_write` (Anthropic cache writes, billed above the input price) defaults to 1.25 x input, Anthropic's
    5-minute cache-write rate, which is the only cache the adapter asks for."""
    input: float
    output: float
    checked: str                         # YYYY-MM-DD: when the prices were read from the provider
    source: str                          # where they were read (a URL or a page name)
    cached_input: Optional[float] = None
    cache_write: Optional[float] = None

    @property
    def write_price(self) -> float:
        return self.input * CACHE_WRITE_DEFAULT_MULTIPLIER if self.cache_write is None else self.cache_write

    def to_dict(self) -> Dict[str, Any]:
        return {"input": self.input, "output": self.output, "cached_input": self.cached_input,
                "cache_write": self.cache_write, "cache_write_charged": self.write_price, "checked": self.checked, "source": self.source}


@dataclass(frozen=True)
class HostedProfile:
    id: str
    provider: str
    model_id: str
    prices: Prices
    max_output_tokens: int
    timeout_s: float = 300.0
    max_retries: int = 2
    temperature: Optional[float] = 0.0       # None: not sent (the provider's default)
    seed: Optional[int] = None               # sent only by OpenAI-compatible providers that accept it
    token_limit_field: str = "max_tokens"    # OpenAI reasoning models take "max_completion_tokens"
    extra_body: Dict[str, Any] = field(default_factory=dict)
    effort: Optional[str] = None             # Anthropic output_config.effort (required for Anthropic profiles)
    typical_output_tokens: int = 400         # for the estimate only (thinking models: set it higher)
    base_url: Optional[str] = None           # override the provider's API root (e.g. a regional endpoint)
    credential_ref: Optional[str] = None     # override the provider's environment variable
    notes: str = ""
    accepted_served_models: Tuple[str, ...] = ()   # other names the provider may report for this model

    @property
    def wire(self) -> str:
        return PROVIDERS[self.provider]["wire"]

    @property
    def api_base_url(self) -> str:
        return self.base_url or PROVIDERS[self.provider]["base_url"]

    def require_key(self) -> None:
        """ConfigError unless the key is in the environment. The value is neither returned, printed nor recorded."""
        m.resolve_credential(self.api_credential_ref)

    @property
    def api_credential_ref(self) -> str:
        return self.credential_ref or PROVIDERS[self.provider]["credential_ref"]

    def model_profile(self) -> m.ModelProfile:
        """The bankops profile the adapter sends with (validates URL, https and the credential reference)."""
        return m.ModelProfile(id=f"api:{self.id}", kind="api", base_url=self.api_base_url, model_id=self.model_id,
                              credential_ref=self.api_credential_ref, timeout_s=self.timeout_s,
                              max_retries=self.max_retries)

    def behaviour(self) -> Dict[str, Any]:
        """The settings that change what is sent or how it is answered. A resumed run must match them exactly;
        prices and notes may be corrected between sessions."""
        d = self.public_dict()
        return {k: d[k] for k in ("provider", "wire", "model_id", "base_url", "max_output_tokens", "temperature",
                                  "seed", "token_limit_field", "extra_body", "effort", "anthropic_version",
                                  "accepted_served_models")}

    def public_dict(self) -> Dict[str, Any]:
        """What the manifest records: everything but the credential reference's value (only its name, which is
        not a secret), so a reader knows exactly which prices and options the run used."""
        return {"id": self.id, "provider": self.provider, "wire": self.wire, "model_id": self.model_id,
                "base_url": self.api_base_url, "credential_ref": self.api_credential_ref,
                "prices_usd_per_mtok": self.prices.to_dict(), "max_output_tokens": self.max_output_tokens,
                "timeout_s": self.timeout_s, "max_retries": self.max_retries, "temperature": self.temperature,
                "seed": self.seed, "token_limit_field": self.token_limit_field,
                "extra_body": copy.deepcopy(self.extra_body), "effort": self.effort,
                "accepted_served_models": list(self.accepted_served_models),
                "anthropic_version": ANTHROPIC_VERSION if self.wire == "anthropic" else None}


def parse_profile(raw: Any) -> HostedProfile:
    if not isinstance(raw, dict):
        raise HostedConfigError("a profile must be a JSON object")
    pid = raw.get("id")
    if not isinstance(pid, str) or not _PROFILE_ID.match(pid):
        raise HostedConfigError("profile id must be 1-64 characters of a-z, 0-9, '.', '_' or '-'")
    where = f"profile {pid!r}"
    known = {"id", "provider", "model_id", "prices", "max_output_tokens", "timeout_s", "max_retries", "temperature",
             "seed", "token_limit_field", "extra_body", "effort", "typical_output_tokens", "base_url",
             "credential_ref", "notes", "accepted_served_models"}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise HostedConfigError(f"{where}: unknown field(s) {', '.join(unknown)}")
    provider = raw.get("provider")
    if provider not in PROVIDERS:
        raise HostedConfigError(f"{where}: provider must be one of {', '.join(PROVIDERS)}")
    model_id = raw.get("model_id")
    if not isinstance(model_id, str) or not model_id.strip() or len(model_id) > 200:
        raise HostedConfigError(f"{where}: model_id is required")
    p = raw.get("prices")
    if not isinstance(p, dict):
        raise HostedConfigError(f"{where}: prices are required (USD per million tokens), so spending can be capped")
    if sorted(set(p) - {"input", "output", "cached_input", "cache_write", "checked", "source"}):
        raise HostedConfigError(f"{where}: unknown price field(s)")
    if not (_finite_positive(p.get("input"), False) and _finite_positive(p.get("output"), False)):
        raise HostedConfigError(f"{where}: prices.input and prices.output must be positive numbers")
    for k in ("cached_input", "cache_write"):
        if p.get(k) is not None and not _finite_positive(p[k]):
            raise HostedConfigError(f"{where}: prices.{k} must be a non-negative number or null")
    if not isinstance(p.get("checked"), str) or not _DATE.match(p["checked"]):
        raise HostedConfigError(f"{where}: prices.checked must be the date the prices were read (YYYY-MM-DD)")
    if not isinstance(p.get("source"), str) or not p["source"].strip():
        raise HostedConfigError(f"{where}: prices.source must say where the prices were read")
    prices = Prices(input=float(p["input"]), output=float(p["output"]), checked=p["checked"], source=p["source"],
                    cached_input=None if p.get("cached_input") is None else float(p["cached_input"]),
                    cache_write=None if p.get("cache_write") is None else float(p["cache_write"]))
    mot = raw.get("max_output_tokens")
    if not (isinstance(mot, int) and not isinstance(mot, bool) and 1 <= mot <= 128_000):
        raise HostedConfigError(f"{where}: max_output_tokens must be an integer in [1, 128000] (thinking models "
                                "need several thousand)")
    kw: Dict[str, Any] = {}
    if "timeout_s" in raw:
        kw["timeout_s"] = raw["timeout_s"]
    if "max_retries" in raw:
        kw["max_retries"] = raw["max_retries"]
    wire = PROVIDERS[provider]["wire"]
    temperature = raw.get("temperature", None if wire == "anthropic" else 0.0)
    if temperature is not None:
        if wire == "anthropic":
            raise HostedConfigError(f"{where}: Anthropic's current API rejects temperature; leave it out")
        if not _finite_positive(temperature) or temperature > 2:
            raise HostedConfigError(f"{where}: temperature must be in [0, 2] or null")
    seed = raw.get("seed")
    if seed is not None and (wire == "anthropic" or not isinstance(seed, int) or isinstance(seed, bool)):
        raise HostedConfigError(f"{where}: seed must be an integer, and only OpenAI-compatible providers take one")
    tlf = raw.get("token_limit_field", "max_tokens")
    if tlf not in ("max_tokens", "max_completion_tokens") or (wire == "anthropic" and tlf != "max_tokens"):
        raise HostedConfigError(f"{where}: token_limit_field must be max_tokens or max_completion_tokens")
    extra = raw.get("extra_body", {})
    if not isinstance(extra, dict):
        raise HostedConfigError(f"{where}: extra_body must be a JSON object")
    if extra and wire == "anthropic":
        raise HostedConfigError(f"{where}: extra_body is for OpenAI-compatible providers")
    bad = sorted(k for k in extra if k in _RESERVED_BODY_KEYS)
    if bad:
        raise HostedConfigError(f"{where}: extra_body may not set {', '.join(bad)} (the harness owns these, and "
                                "model fallbacks would change the model under test)")
    _check_no_credentials(extra, where)
    if m._too_deep(extra, 16):
        raise HostedConfigError(f"{where}: extra_body is nested too deeply")
    provider_opts = extra.get("provider")
    if isinstance(provider_opts, dict) and provider_opts.get("allow_fallbacks") is True:
        raise HostedConfigError(f"{where}: provider.allow_fallbacks true is refused (another provider may serve a "
                                "different build of the model); set it false")
    effort = raw.get("effort")
    if effort is not None and (wire != "anthropic" or effort not in _EFFORTS):
        raise HostedConfigError(f"{where}: effort is an Anthropic option: one of {', '.join(_EFFORTS)}")
    if wire == "anthropic" and effort is None:
        raise HostedConfigError(f"{where}: effort is required for Anthropic models (one of {', '.join(_EFFORTS)}), "
                                "so the run records the reasoning setting it used; model defaults differ")
    tot = raw.get("typical_output_tokens", 400)
    if not (isinstance(tot, int) and not isinstance(tot, bool) and 1 <= tot <= mot):
        raise HostedConfigError(f"{where}: typical_output_tokens must be an integer in [1, max_output_tokens]")
    notes = raw.get("notes", "")
    if not isinstance(notes, str):
        raise HostedConfigError(f"{where}: notes must be text")
    accepted = raw.get("accepted_served_models", [])
    if (not isinstance(accepted, list) or len(accepted) > 20
            or not all(isinstance(x, str) and 0 < len(x) <= 200 for x in accepted)):
        raise HostedConfigError(f"{where}: accepted_served_models must be a list of up to 20 model names")
    profile = HostedProfile(id=pid, provider=provider, model_id=model_id, prices=prices, max_output_tokens=mot,
                            temperature=temperature, seed=seed, token_limit_field=tlf, extra_body=copy.deepcopy(extra),
                            effort=effort, typical_output_tokens=tot, base_url=raw.get("base_url"),
                            credential_ref=raw.get("credential_ref"), notes=notes,
                            accepted_served_models=tuple(accepted), **kw)
    try:
        profile.model_profile()                  # URL, https, credential reference, timeout and retries rules
    except HostedConfigError:
        raise
    except m.ConfigError as e:
        raise HostedConfigError(f"{where}: {e}") from None
    return profile


def load_profiles(path: Path) -> Dict[str, HostedProfile]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HostedConfigError(f"no profiles file at {path} (see docs/operations/hosted-profiles.example.json)") from None
    except (OSError, ValueError) as e:
        raise HostedConfigError(f"cannot read the profiles file {path}: {type(e).__name__}") from None
    if not isinstance(raw, dict) or raw.get("schema") != PROFILES_SCHEMA or not isinstance(raw.get("profiles"), list):
        raise HostedConfigError(f"the profiles file must be {{\"schema\": \"{PROFILES_SCHEMA}\", \"profiles\": [...]}}")
    out: Dict[str, HostedProfile] = {}
    for item in raw["profiles"]:
        prof = parse_profile(item)
        if prof.id in out:
            raise HostedConfigError(f"profile id {prof.id!r} appears twice")
        out[prof.id] = prof
    return out


# -- cost --------------------------------------------------------------------------------------------------------
def _int(u: Dict[str, Any], *path: str) -> int:
    v: Any = u
    for k in path:
        v = v.get(k) if isinstance(v, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def normalise_usage(wire: str, usage: Any) -> Optional[Dict[str, Any]]:
    """Token counts in one shape: prompt_tokens (all input, cached or not), cached_tokens, cache_write_tokens,
    completion_tokens (all output, including reasoning or thinking). None when the provider reported none."""
    if not isinstance(usage, dict):
        return None
    # a usable report carries both the input and the output counter; `usage: {}` (or half of it) is not a reported
    # charge of zero, so the caller keeps the reservation instead of settling at list price on missing counters
    needed = ("input_tokens", "output_tokens") if wire == "anthropic" else ("prompt_tokens", "completion_tokens")
    if not all(isinstance(usage.get(k), int) and not isinstance(usage.get(k), bool) and usage[k] >= 0 for k in needed):
        return None
    if wire == "anthropic":
        uncached, read, write = (_int(usage, "input_tokens"), _int(usage, "cache_read_input_tokens"),
                                 _int(usage, "cache_creation_input_tokens"))
        return {"prompt_tokens": uncached + read + write, "cached_tokens": read, "cache_write_tokens": write,
                "completion_tokens": _int(usage, "output_tokens")}
    prompt, completion = _int(usage, "prompt_tokens"), _int(usage, "completion_tokens")
    total = _int(usage, "total_tokens")
    # a provider that reports reasoning tokens outside completion_tokens (but inside total_tokens) is charged for
    # them as output: the excess of the total over prompt + completion
    hidden = max(0, total - prompt - completion)
    return {"prompt_tokens": prompt, "cached_tokens": min(prompt, _int(usage, "prompt_tokens_details", "cached_tokens")),
            "cache_write_tokens": 0, "completion_tokens": completion + hidden}


def usage_cost_usd(prices: Prices, norm: Dict[str, Any]) -> float:
    cached_price = prices.input if prices.cached_input is None else prices.cached_input
    write_price = prices.write_price
    uncached = max(0, norm["prompt_tokens"] - norm["cached_tokens"] - norm["cache_write_tokens"])
    return (uncached * prices.input + norm["cached_tokens"] * cached_price + norm["cache_write_tokens"] * write_price
            + norm["completion_tokens"] * prices.output) / 1e6


def attempt_input_price(prices: Prices) -> float:
    """The highest input rate any prompt token can be billed at (USD per million tokens)."""
    return max(prices.input, prices.write_price, prices.cached_input or 0.0)


def worst_case_usd(prices: Prices, body_bytes: int, output_limit: int) -> float:
    """The most one attempt can cost: the prompt (bytes / 3 tokens, plus overhead) at the full input price, and the
    whole output cap at the output price. Every accepted input rate (uncached, cache write, cache read) is
    covered, so a cached-input price above the uncached one cannot settle above the reservation."""
    input_price = attempt_input_price(prices)
    tokens_in = math.ceil(body_bytes / CHARS_PER_TOKEN_UPPER) + REQUEST_OVERHEAD_TOKENS
    return (tokens_in * input_price + output_limit * prices.output) / 1e6


# -- spend ledger -------------------------------------------------------------------------------------------------
def _lock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt
        deadline = time.monotonic() + 60            # msvcrt has no blocking lock: retry for up to a minute
        while time.monotonic() < deadline:
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                time.sleep(0.01)                    # held for a few milliseconds, by one of a run's workers
        raise OSError("the spend ledger is locked by another process")
    import fcntl
    fcntl.flock(fd, fcntl.LOCK_EX)


def _unlock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


class SpendLedger:
    """An append-only JSONL ledger with a dollar budget. A reservation is written before a request is sent and
    settled after it, both under an exclusive lock, so several processes (runs sharing a pilot ledger) never
    over-commit. Committed spend = settled amounts + open reservations (a process that died mid-request leaves its
    reservation counted, which over-states spend, never under-states it)."""

    def __init__(self, path: Path, budget_usd: float, scope: str):
        if not _finite_positive(budget_usd, allow_zero=False):
            raise HostedConfigError(f"the {scope} budget must be a positive number of US dollars")
        self.path, self.budget_usd, self.scope = Path(path), float(budget_usd), scope
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._entries: Dict[str, Dict[str, Any]] = {}    # what the first `_offset` bytes of the ledger say
        self._offset = 0

    def _read(self) -> Dict[str, Dict[str, Any]]:
        """Every entry. The ledger only grows, so only what was added since the last call is read: a study's ledger is read
        before every request."""
        entries = self._entries
        try:
            with open(self.path, "rb") as fh:
                if fh.seek(0, os.SEEK_END) < self._offset:           # not the file read before
                    entries.clear()
                    self._offset = 0
                fh.seek(self._offset)
                data = fh.read()
        except FileNotFoundError:
            entries.clear()
            self._offset = 0
            return entries
        self._offset += data.rfind(b"\n") + 1
        for line in data.split(b"\n")[:-1]:              # a torn final line (no newline) is not counted
            try:
                e = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError):
                continue
            if not isinstance(e, dict) or not isinstance(e.get("id"), str) or not _finite_positive(e.get("usd")):
                continue
            slot = entries.setdefault(e["id"], {})
            slot[e.get("op")] = float(e["usd"])
        return entries

    def committed_usd(self) -> float:
        return sum(s.get("settle", s.get("reserve", 0.0)) for s in self._read().values())

    def settled_usd(self) -> float:
        return sum(s["settle"] for s in self._read().values() if "settle" in s)

    def _locked(self, fn: Callable[[], Any]) -> Any:
        fd = os.open(self.path.with_name(self.path.name + ".lock"),
                     os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            _lock(fd)
            try:
                return fn()
            finally:
                _unlock(fd)
        finally:
            os.close(fd)

    def _append(self, entry: Dict[str, Any]) -> None:
        """Called only under the ledger lock. A torn final line (an append interrupted before its newline) is
        terminated first, so the new entry starts on its own line and stays readable."""
        line = json.dumps(entry, sort_keys=True) + "\n"
        try:
            with open(self.path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                if fh.tell() > 0:
                    fh.seek(-1, os.SEEK_END)
                    if fh.read(1) != b"\n":
                        line = "\n" + line
        except FileNotFoundError:
            pass
        with open(self.path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def touch(self) -> None:
        """Create the (empty) ledger file, so a bundle that may spend always carries one."""
        self._locked(lambda: self.path.touch(exist_ok=True))

    def reserve(self, usd: float, rid: str, meta: Dict[str, Any]) -> None:
        def go():
            committed = self.committed_usd()
            if committed + usd > self.budget_usd + 1e-12:
                raise BudgetExhausted(self.scope, usd, committed, self.budget_usd)
            self._append({"op": "reserve", "id": rid, "usd": round(usd, 8), "utc": _utc(), **meta})
        self._locked(go)

    def settle(self, rid: str, usd: float, meta: Dict[str, Any]) -> None:
        self._locked(lambda: self._append({"op": "settle", "id": rid, "usd": round(max(0.0, usd), 8), "utc": _utc(),
                                           **meta}))


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Meter:
    """The budgets one episode's requests are reserved against: the run's ledger, an optional pilot ledger shared by
    several runs, and an optional per-episode cap (in memory). A reservation that does not fit any of them is
    released from the others and raises BudgetExhausted. `same_episode`: another desk's meter in the same episode (B4);
    the two count towards one cap."""

    def __init__(self, ledgers: Sequence[SpendLedger], episode_cap_usd: Optional[float], meta: Dict[str, Any],
                 same_episode: Optional["Meter"] = None):
        self.ledgers, self.episode_cap_usd, self.meta = list(ledgers), episode_cap_usd, dict(meta)
        self._who = {k: v for k, v in self.meta.items() if k == "role"}      # a team's settlements name the desk too
        self._episode = {"usd": 0.0} if same_episode is None else same_episode._episode
        self._open: Dict[str, float] = {}

    @property
    def episode_committed(self) -> float:
        return self._episode["usd"]

    @episode_committed.setter
    def episode_committed(self, usd: float) -> None:
        self._episode["usd"] = usd

    def reserve(self, usd: float) -> str:
        if self.episode_cap_usd is not None and self.episode_committed + usd > self.episode_cap_usd + 1e-12:
            raise BudgetExhausted("episode", usd, self.episode_committed, self.episode_cap_usd)
        rid = secrets.token_hex(8)
        done: List[SpendLedger] = []
        try:
            for ledger in self.ledgers:
                ledger.reserve(usd, rid, self.meta)
                done.append(ledger)
        except BaseException:
            for ledger in done:
                ledger.settle(rid, 0.0, {"basis": "released", **self._who})
            raise
        self._open[rid] = usd
        self.episode_committed += usd
        return rid

    def settle(self, rid: str, usd: float, detail: Dict[str, Any]) -> None:
        reserved = self._open.pop(rid, 0.0)
        self.episode_committed += usd - reserved
        for ledger in self.ledgers:
            ledger.settle(rid, usd, {**detail, **self._who})


class Transcript:
    """Per-attempt request and response records for one cell, appended as gzip members (readable with gzip.open)."""

    def __init__(self, path: Path, episode_attempt: str):
        self.path, self.episode_attempt = Path(path), episode_attempt
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def write(self, request: Dict[str, Any], **outcome: Any) -> None:
        self.n += 1
        line = {"utc": _utc(), "episode_attempt": self.episode_attempt, "request_n": self.n, "request": request,
                **outcome}
        with gzip.open(self.path, "at", encoding="utf-8") as fh:
            fh.write(json.dumps(line, sort_keys=True) + "\n")


# -- adapters -----------------------------------------------------------------------------------------------------
class Health:
    """Consecutive failed request attempts across a run (shared by every episode's adapter). A success resets it;
    MAX_CONSECUTIVE_PROVIDER_ERRORS failures in a row raise ProviderOutage, which stops the run resumably. So does the
    first one that is about the `account`: every other request would fail too, and each would cost an attempt."""

    def __init__(self, limit: int = MAX_CONSECUTIVE_PROVIDER_ERRORS):
        self.limit, self.consecutive = limit, 0

    def ok(self) -> None:
        self.consecutive = 0

    def failed(self, kind: str, account: bool = False) -> None:
        self.consecutive += 1
        if account or self.consecutive >= self.limit:
            raise ProviderOutage(self.consecutive, kind)


class _Metered:
    """Wraps each request attempt: reserve the worst case, send, settle at the reported cost, keep the transcript."""

    hosted: HostedProfile
    meter: Optional[Meter]
    transcript: Optional[Transcript]
    health: Optional[Health] = None
    last_served_model: Any = None
    last_data: Any = None
    # a hosted request is metered per attempt, so a dropped connection is retried like a 5xx (each attempt keeps its
    # own reservation); local runs keep the shared retry list
    RETRYABLE = m._RETRYABLE + ("transport",)

    def _output_limit(self, body: Dict[str, Any]) -> int:
        for k in ("max_tokens", "max_completion_tokens"):
            if isinstance(body.get(k), int):
                return body[k]
        return self.hosted.max_output_tokens

    def _post(self, body: Dict[str, Any]):
        if self.meter is None:
            raise HostedConfigError("a hosted adapter sends only with a spend meter (an approved, budgeted run)")
        reserve = worst_case_usd(self.hosted.prices, len(json.dumps(body).encode("utf-8")), self._output_limit(body))
        # the transcript copy of every request is redacted with the credential this request sends (replayed
        # provider blocks are sent unchanged, but never written to disk with the key in them)
        log_secret = m.resolve_credential(self.profile.credential_ref)
        try:
            rid = self.meter.reserve(reserve)
        except BudgetExhausted as e:
            if e.scope == "episode":
                raise EpisodeBudgetStop(f"the episode reached its cap of ${e.budget_usd:.4f}; the next request "
                                        f"(up to ${e.needed_usd:.4f}) was not sent") from None
            raise
        try:
            data, secret = super()._post(body)              # type: ignore[misc]
        except m.ModelError as e:
            unbilled = e.status is not None and 400 <= e.status < 500
            self.meter.settle(rid, 0.0 if unbilled else reserve,
                              {"basis": "http_4xx_unbilled" if unbilled else "failed_attempt_at_reservation",
                               "error_kind": e.kind, "status": e.status})
            if self.transcript is not None:
                self.transcript.write(m._redact_decoded(body, log_secret),
                                      error={"kind": e.kind, "status": e.status, "message": str(e)})
            e.health_counted = True                     # counted here, not again after classification
            if self.health is not None:
                # shortcut: an OpenRouter 403 can be a spent key limit, but also one flagged prompt, at which every
                # resume would stop again; stop at it too when the adapter keeps the reply's `limit_source`
                self.health.failed(e.kind, account=e.status in (401, 402)
                                   or (e.status == 403 and self.hosted.provider != "openrouter"))
            raise
        except BaseException as e:                     # e.g. Ctrl-C while waiting: the request may have been sent
            self.meter.settle(rid, reserve, {"basis": "interrupted_at_reservation"})
            if self.transcript is not None:
                self.transcript.write(m._redact_decoded(body, log_secret),
                                      error={"kind": "interrupted", "status": None, "message": type(e).__name__})
            raise
        norm = normalise_usage(self.hosted.wire, data.get("usage"))
        provider_cost = data.get("usage", {}).get("cost") if isinstance(data.get("usage"), dict) else None
        provider_cost = float(provider_cost) if _finite_positive(provider_cost) else None
        if norm is None and provider_cost is None:
            usd, basis = reserve, "no_usage_reported_at_reservation"
        else:
            listed = usage_cost_usd(self.hosted.prices, norm) if norm is not None else 0.0
            usd = max(listed, provider_cost or 0.0)
            basis = "provider_reported" if provider_cost is not None and provider_cost >= listed else "list_price"
        served = m._redact_decoded(data.get("model"), secret)
        self.last_served_model = served
        matches = served_model_matches(self.hosted.model_id, served, self.hosted.accepted_served_models)
        self.meter.settle(rid, usd, {"basis": basis, "usage": norm, "provider_cost_usd": provider_cost,
                                     "served_model": served, "served_model_matches": matches,
                                     "served_provider": m._redact_decoded(data.get("provider"), secret)})
        if self.transcript is not None:
            self.transcript.write(m._redact_decoded(body, secret), response=m._redact_decoded(data, secret),
                                  charged_usd=round(usd, 8))
        if not matches:
            err = ModelMismatchError(f"{self.hosted.id} asked for {self.hosted.model_id!r} but the provider says "
                                     f"{served!r} answered; the answer is not used (if that name is the same "
                                     "model, list it in the profile's accepted_served_models)")
            err.health_counted = True
            if self.health is not None:
                self.health.failed(ModelMismatchError.kind)
            raise err
        self.last_data = data
        # health is updated by _classified_complete, after the adapter has classified the reply (an HTTP 200 can
        # still be a provider refusal or a malformed response)
        return data, secret

    def _classified_complete(self, messages, tool_schemas, config):
        """complete(), then the run's provider-health streak: a provider-attributed failure that arrived with HTTP
        200 (a refusal, a malformed reply) counts toward MAX_CONSECUTIVE_PROVIDER_ERRORS; the agent's own invalid or
        truncated output does not (the provider answered); a usable reply resets the streak."""
        try:
            out = self.complete(messages, tool_schemas, config)    # type: ignore[attr-defined]
        except m.ModelError as e:
            if self.health is not None and not getattr(e, "health_counted", False):
                if e.origin == "provider":
                    self.health.failed(e.kind)
                elif e.origin == "model":
                    self.health.ok()
            raise
        if self.health is not None:
            self.health.ok()
        return out

    def as_model_fn(self):
        return self._classified_complete


class HostedOpenAIAdapter(_Metered, m.OpenAICompatibleAdapter):
    """An OpenAI-compatible hosted endpoint (OpenRouter, OpenAI, Gemini's compatibility endpoint, DeepSeek)."""

    def __init__(self, hosted: HostedProfile, *, meter: Optional[Meter], transcript: Optional[Transcript],
                 sleep: Callable[[float], None] = time.sleep):
        super().__init__(hosted.model_profile(), sleep=sleep)
        self.hosted, self.meter, self.transcript = hosted, meter, transcript
        # (calls, reasoning_content) of each tool-calling reply that carried reasoning (DeepSeek thinking mode)
        self._reasoning: List[Tuple[List[Dict[str, Any]], str]] = []

    def __repr__(self):
        return f"HostedOpenAIAdapter(profile={self.hosted.id!r}, model={self.hosted.model_id!r})"

    def complete(self, messages, tool_schemas, config):
        out = super().complete(messages, tool_schemas, config)
        msg = None
        try:
            msg = self.last_data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            pass
        rc = msg.get("reasoning_content") if isinstance(msg, dict) else None
        if isinstance(rc, str) and rc and "final" not in out:
            # kept only for the wire (DeepSeek requires it back on the assistant turn in later tool requests);
            # the runner's trace and exports never see it, and transcripts are redacted
            self._reasoning.append((copy.deepcopy(out["calls"] if "calls" in out else [out]), rc))
        return out

    def _attach_reasoning(self, api_messages: List[Dict[str, Any]]) -> None:
        """Put each stored reasoning text on the first assistant message of the reply it came with, while the
        history still matches the stored replies in order; at the first mismatch, stop (nothing is guessed)."""
        k = j = 0
        for msg in api_messages:
            if k >= len(self._reasoning):
                return
            if msg.get("role") != "assistant" or not msg.get("tool_calls"):
                continue
            calls, rc = self._reasoning[k]
            for tc in msg["tool_calls"]:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    return
                if j >= len(calls) or fn.get("name") != calls[j]["tool"] or args != (calls[j].get("arguments") or {}):
                    return
                if j == 0:
                    msg["reasoning_content"] = rc
                j += 1
                if j == len(calls):
                    k, j = k + 1, 0

    def _build_body(self, messages, tool_schemas, config):
        body = super()._build_body(messages, tool_schemas, config)
        if self._reasoning and tool_schemas:
            self._attach_reasoning(body["messages"])
        if self.hosted.temperature is None:
            body.pop("temperature", None)
        if "max_tokens" in body and self.hosted.token_limit_field != "max_tokens":
            body[self.hosted.token_limit_field] = body.pop("max_tokens")
        for k, v in self.hosted.extra_body.items():
            body[k] = copy.deepcopy(v)
        return body


class AnthropicAdapter(_Metered, m.OpenAICompatibleAdapter):
    """Anthropic's Messages API (stdlib HTTP, like the rest of the harness).

    - The request carries no temperature (the current API rejects it), `tool_choice: auto` (forced tool choice is
      rejected), top-level automatic prompt caching, and `output_config.effort` when the profile sets one. Thinking
      is left at the model's default (adaptive on current models).
    - **Thinking replay.** Thinking blocks are bound to the exact conversation that produced them. The runner keeps
      its own history (one assistant tool call per executed call, then the observation), so this adapter keeps each
      response's content blocks and replays them verbatim, with all of a response's tool results in one user message
      under the response's own tool_use ids. If the runner's history ever stops matching what was stored, the rest
      is rebuilt without thinking blocks (the API then reads the turn without them).
    - `stop_reason: "max_tokens"` is a truncation (the agent's failure); `"refusal"` is a provider-attributed
      RefusalError, with the category kept in the transcript. No server-side fallback model is enabled.
    One adapter serves one episode (`HostedAgent.model_fn` builds a new one per cell)."""

    ENDPOINT = "/messages"

    def __init__(self, hosted: HostedProfile, *, meter: Optional[Meter], transcript: Optional[Transcript],
                 sleep: Callable[[float], None] = time.sleep):
        super().__init__(hosted.model_profile(), sleep=sleep)
        self.hosted, self.meter, self.transcript = hosted, meter, transcript
        self._responses: List[Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]] = []

    def __repr__(self):
        return f"AnthropicAdapter(profile={self.hosted.id!r}, model={self.hosted.model_id!r})"

    def _headers(self, secret):
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "anthropic-version": ANTHROPIC_VERSION}
        if secret:
            headers["x-api-key"] = secret
        return headers

    @staticmethod
    def _is_call(msg: Dict[str, Any]) -> bool:
        return msg.get("role") == "assistant" and isinstance(msg.get("content"), dict) and "tool" in msg["content"]

    @staticmethod
    def _is_obs(msg: Dict[str, Any]) -> bool:
        return (msg.get("role") == "user" and isinstance(msg.get("content"), str)
                and msg["content"].startswith(_OBSERVATION_PREFIX))

    def _api_messages(self, messages: List[Dict[str, Any]]) -> Tuple[Optional[str], List[Dict[str, Any]]]:
        rest = list(messages)
        system = None
        if rest and rest[0].get("role") == "system":
            system = rest.pop(0).get("content")
        out: List[Dict[str, Any]] = []

        def push(role: str, content: Any) -> None:
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else list(content)
            if out and out[-1]["role"] == role:            # the API needs alternating roles: merge
                prev = out[-1]["content"]
                out[-1]["content"] = ([{"type": "text", "text": prev}] if isinstance(prev, str) else prev) + blocks
            else:
                out.append({"role": role, "content": content if isinstance(content, str) else blocks})

        stored = list(self._responses)
        replay_ok = True
        fallback_n = 0
        i = 0
        prefix = _OBSERVATION_PREFIX
        while i < len(rest):
            msg = rest[i]
            if not self._is_call(msg):
                push(msg.get("role", "user"), msg.get("content") if isinstance(msg.get("content"), str)
                     else json.dumps(msg.get("content")))
                i += 1
                continue
            if replay_ok and stored:
                blocks, calls = stored[0]
                pairs = []
                j = i
                for _ in calls:
                    if j < len(rest) and self._is_call(rest[j]):
                        obs = rest[j + 1] if j + 1 < len(rest) and self._is_obs(rest[j + 1]) else None
                        pairs.append((rest[j]["content"], obs))
                        j += 2 if obs is not None else 1
                if (len(pairs) == len(calls) and all(obs is not None for _, obs in pairs)
                        and all(p["tool"] == c["tool"] and (p.get("arguments") or {}) == c["arguments"]
                                for (p, _), c in zip(pairs, calls))):
                    stored.pop(0)
                    ids = [b["id"] for b in blocks if isinstance(b, dict) and b.get("type") == "tool_use"]
                    push("assistant", copy.deepcopy(blocks))
                    push("user", [{"type": "tool_result", "tool_use_id": tid, "content": obs["content"][len(prefix):]}
                                  for tid, (_, obs) in zip(ids, pairs)])
                    i = j
                    continue
                replay_ok = False                          # history no longer matches: rebuild the rest plainly
            call = msg["content"]
            obs = rest[i + 1] if i + 1 < len(rest) and self._is_obs(rest[i + 1]) else None
            tid = f"toolu_fb_{fallback_n}"
            fallback_n += 1
            push("assistant", [{"type": "tool_use", "id": tid, "name": call["tool"],
                                "input": call.get("arguments") or {}}])
            if obs is not None:
                push("user", [{"type": "tool_result", "tool_use_id": tid, "content": obs["content"][len(prefix):]}])
                i += 2
            else:
                i += 1
        return system, out

    def _build_body(self, messages, tool_schemas, config):
        system, api_messages = self._api_messages(messages)
        body: Dict[str, Any] = {"model": self.hosted.model_id,
                                "max_tokens": config.get("max_tokens") or self.hosted.max_output_tokens,
                                "messages": api_messages, "cache_control": {"type": "ephemeral"}}
        if system:
            body["system"] = [{"type": "text", "text": system}]
        if tool_schemas:
            body["tools"] = [{"name": t["function"]["name"], "description": t["function"]["description"],
                              "input_schema": t["function"]["parameters"]} for t in m.to_api_tools(tool_schemas)]
            body["tool_choice"] = {"type": "auto"}
        if self.hosted.effort:
            body["output_config"] = {"effort": self.hosted.effort}
        return body

    def complete(self, messages, tool_schemas, config):
        data, secret = self._request(self._build_body(messages, tool_schemas, config))
        content, stop = data.get("content"), data.get("stop_reason")
        if not isinstance(content, list) or not all(isinstance(b, dict) for b in content):
            raise m.MalformedResponseError(f"response from {self.profile.id} has no content blocks")
        text = "".join(b.get("text", "") for b in content if b.get("type") == "text" and isinstance(b.get("text"), str))
        text = m._redact(text, secret)
        norm = normalise_usage("anthropic", data.get("usage"))
        self.last_call.update(
            usage=None if norm is None else {**norm, "raw": m._redact_decoded(data.get("usage"), secret)},
            finish_reason=m._redact_decoded(stop, secret), system_fingerprint=None,
            assistant_text=text or None,
            reasoning_content_withheld=any(b.get("type") in ("thinking", "redacted_thinking") for b in content))
        if stop == "refusal":
            details = data.get("stop_details") if isinstance(data.get("stop_details"), dict) else {}
            self.last_call["refusal_category"] = m._redact_decoded(details.get("category"), secret)
            raise RefusalError(f"{self.profile.id} declined the request (category "
                               f"{self.last_call['refusal_category']!r})")
        if stop == "max_tokens":
            raise m.TruncatedResponseError(
                f"output from {self.profile.id} stopped at the length limit ({len(text)} characters of text; tool_use "
                f"{'present' if any(b.get('type') == 'tool_use' for b in content) else 'absent'})",
                partial_content=text[:2000])
        if stop not in ("end_turn", "tool_use", "stop_sequence"):
            raise m.MalformedResponseError(f"response from {self.profile.id} has stop_reason "
                                           f"{m._redact_decoded(stop, secret)!r}")
        uses = [b for b in content if b.get("type") == "tool_use"]
        if uses:
            parsed = []
            for b in uses:
                name, args, tid = b.get("name"), b.get("input"), b.get("id")
                if (not isinstance(name, str) or not isinstance(args, dict) or not isinstance(tid, str)
                        or m._too_deep(args, m.MAX_RESPONSE_DEPTH)):
                    raise m.InvalidToolCallError(f"invalid tool call from {self.profile.id}")
                if secret and (secret in name or m._echoes(args, secret)):
                    raise m.MalformedResponseError(f"tool calls from {self.profile.id} echo the credential; "
                                                   "not dispatched")
                parsed.append({"tool": name, "arguments": args})
            self._responses.append((copy.deepcopy(content), copy.deepcopy(parsed)))
            return parsed[0] if len(parsed) == 1 else {"calls": parsed}
        if stop == "tool_use":
            raise m.MalformedResponseError(f"response from {self.profile.id} ends with tool_use but carries none")
        return {"final": text}


def make_adapter(profile: HostedProfile, *, meter: Optional[Meter], transcript: Optional[Transcript],
                 sleep: Callable[[float], None] = time.sleep, health: Optional[Health] = None):
    cls = AnthropicAdapter if profile.wire == "anthropic" else HostedOpenAIAdapter
    adapter = cls(profile, meter=meter, transcript=transcript, sleep=sleep)
    adapter.health = health
    return adapter


# -- the agent a run uses -----------------------------------------------------------------------------------------
class HostedAgent:
    """`run` and `resume` use it like `ModelAgent` (model_fn, config, the sampling fields); `hosted = True` lifts the
    loopback rule, and the run calls `open_run(run_dir)` once and `begin_cell(index)` before each cell, so spend and
    transcripts land in the bundle. Requests are sent only when `approve_paid` is true."""

    hosted = True
    server = None
    make_model_fn = None

    def __init__(self, profile: HostedProfile, *, budget_usd: float, approve_paid: bool,
                 max_usd_per_episode: Optional[float] = None, pilot_ledger: Optional[Path] = None,
                 pilot_budget_usd: Optional[float] = None, admission_usd: Optional[Dict[int, float]] = None,
                 sleep: Callable[[float], None] = time.sleep):
        if not approve_paid:
            raise HostedConfigError("a hosted run spends money: it needs --approve-paid-run (or --dry-run to estimate)")
        if not _finite_positive(budget_usd, allow_zero=False):
            raise HostedConfigError("--budget-usd must be a positive number of US dollars")
        if max_usd_per_episode is not None and not _finite_positive(max_usd_per_episode, allow_zero=False):
            raise HostedConfigError("--max-usd-per-episode must be a positive number")
        if (pilot_ledger is None) != (pilot_budget_usd is None):
            raise HostedConfigError("--pilot-ledger and --pilot-budget-usd go together")
        if pilot_budget_usd is not None and not _finite_positive(pilot_budget_usd, allow_zero=False):
            raise HostedConfigError("--pilot-budget-usd must be a positive number of US dollars")
        self.profile = profile
        self.budget_usd, self.max_usd_per_episode = float(budget_usd), max_usd_per_episode
        self.pilot_ledger, self.pilot_budget_usd = pilot_ledger, pilot_budget_usd
        self.admission_usd = dict(admission_usd or {})
        self._sleep = sleep
        self._ledgers: Optional[List[SpendLedger]] = None
        self._run_dir: Optional[Path] = None
        self._index: Optional[int] = None
        self._attempt = 0
        self.health = Health()

    # the sampling fields `run` records and passes to the runner
    @property
    def model_id(self) -> str:
        return self.profile.model_id

    @property
    def base_url(self) -> str:
        return self.profile.api_base_url

    @property
    def temperature(self) -> Optional[float]:
        return self.profile.temperature

    @property
    def max_tokens(self) -> int:
        return self.profile.max_output_tokens

    @property
    def sampling_seed(self) -> Optional[int]:
        return self.profile.seed

    @property
    def timeout_s(self) -> float:
        return self.profile.timeout_s

    @property
    def interface(self) -> str:
        return INTERFACES[self.profile.wire]

    def config(self, env_version: str, grader_version: Optional[str] = None) -> Dict[str, Any]:
        mp = self.profile.model_profile()
        cfg = {"profile_id": mp.id, "kind": mp.kind, "base_url": mp.base_url, "model_id": mp.model_id,
               "scaffold": f"{r.runner_version(env_version, grader_version)} finish-tool",
               "temperature": self.temperature,
               "timeout_s": mp.timeout_s, "max_retries": mp.max_retries,
               "response_length_limit": self.profile.max_output_tokens}
        if self.sampling_seed is not None:
            cfg["sampling_seed"] = self.sampling_seed
        return cfg

    def manifest_fields(self) -> Dict[str, Any]:
        return {"hosting": "api", "provider": self.profile.provider, "interface": self.interface,
                "adapter_version": f"{m.ADAPTER_VERSION}; {HOSTED_ADAPTER_VERSION}",
                "profile": self.profile.public_dict(),
                "budget": {"run_usd": self.budget_usd, "max_usd_per_episode": self.max_usd_per_episode,
                           "pilot_budget_usd": self.pilot_budget_usd,
                           "pilot_ledger": None if self.pilot_ledger is None else "external (path not recorded)",
                           "pilot_ledger_id": self.pilot_ledger_id()}}

    def pilot_ledger_id(self) -> Optional[str]:
        """Identifies the shared pilot ledger without recording its path: a resumed run must keep charging it."""
        if self.pilot_ledger is None:
            return None
        import hashlib
        return hashlib.sha256(str(Path(self.pilot_ledger).expanduser().resolve()).encode("utf-8")).hexdigest()[:16]

    def open_run(self, run_dir: Path) -> None:
        self._run_dir = Path(run_dir)
        ledgers = [SpendLedger(self._run_dir / "spend.jsonl", self.budget_usd, "run")]
        if self.pilot_ledger is not None:
            ledgers.append(SpendLedger(Path(self.pilot_ledger), float(self.pilot_budget_usd), "pilot"))
        for ledger in ledgers:       # before any request: a run that may have spent always has its ledgers
            ledger.touch()
        self._ledgers = ledgers

    def spent_usd(self) -> Dict[str, float]:
        if not self._ledgers:
            return {}
        return {lg.scope: round(lg.committed_usd(), 6) for lg in self._ledgers}

    def _worst_case(self, index: int) -> float:
        need = self.admission_usd.get(index) or 0.0
        return need if self.max_usd_per_episode is None else min(need, self.max_usd_per_episode)

    def begin_cell(self, index: int, beside: Sequence[int] = ()) -> None:
        """Before each cell: stop cleanly (nothing sent) when the remaining budget cannot cover this cell's
        estimated worst case, so a run does not pay for an episode it cannot finish. `beside`: the cells other workers are
        playing now, whose worst cases must fit too."""
        if self._ledgers is None:
            raise HostedConfigError("open_run must be called before a cell runs")
        self._index = index
        need = self._worst_case(index)
        if need:
            need += sum(map(self._worst_case, beside))
            for ledger in self._ledgers:
                committed = ledger.committed_usd()
                if committed + need > ledger.budget_usd:
                    raise BudgetExhausted(ledger.scope, need, committed, ledger.budget_usd)

    def meter(self, desk: Optional[str] = None, same_episode: Optional[Meter] = None) -> Meter:
        """One episode's spending meter; `desk` (a team's member) is named in every ledger entry it writes."""
        if self._ledgers is None or self._run_dir is None or self._index is None:
            raise HostedConfigError("a hosted model is used only inside a run (open_run, then begin_cell)")
        return Meter(self._ledgers, self.max_usd_per_episode,
                     {"cell_index": self._index, "profile": self.profile.id, "model_id": self.profile.model_id,
                      **({"role": desk} if desk is not None else {})}, same_episode)

    def model_fn(self, desk: Optional[str] = None, meter: Optional[Meter] = None) -> Callable:
        meter = meter if meter is not None else self.meter(desk)
        self._attempt += 1
        tag = f"{self._index}-{self._attempt}-{secrets.token_hex(3)}"
        transcript = Transcript(self._run_dir / "transcripts"
                                / (f"{self._index:05d}" + (f"-{desk}" if desk is not None else "") + ".jsonl.gz"), tag)
        return make_adapter(self.profile, meter=meter, transcript=transcript, sleep=self._sleep,
                            health=self.health).as_model_fn()


def hosted_claims_notice() -> str:
    return HOSTED_CLAIMS_NOTICE


# -- estimate (no network) ----------------------------------------------------------------------------------------
class _Recorder:
    """A reference policy as the model, measuring the request body a hosted model would be sent each turn."""

    def __init__(self, inner: Callable, adapter: Any, max_tokens: int):
        self.inner, self.adapter, self.max_tokens = inner, adapter, max_tokens
        self.bodies: List[int] = []

    def __call__(self, messages, tool_schemas, config):
        cfg = dict(config, max_tokens=self.max_tokens)
        self.bodies.append(len(json.dumps(self.adapter._build_body(messages, tool_schemas, cfg)).encode("utf-8")))
        return self.inner(messages, tool_schemas, config)


def estimate_team(spec: Any, policy: str, seeds: Optional[Sequence[int]], profiles: Dict[str, HostedProfile],
                  repeats: Optional[int] = None) -> Dict[str, Any]:
    """`estimate_run` for a team (B4): `policy` is the team policy whose cells are run, `profiles` the hosted desks. Each
    desk is estimated as if the scripted team sat at every other desk. The high case gives every hosted desk the whole
    tick budget, which the desks in fact share."""
    replay = _replayer(spec, policy, profiles)
    desks = {role: estimate_run(spec, policy, seeds, profile, desk=role, replay=replay, repeats=repeats)
             for role, profile in profiles.items()}
    parts = list(desks.values())
    cells = {n: round(sum(e["admission_usd"][n] for e in parts), 6) for n in parts[0]["admission_usd"]}
    return {"spec_id": spec.spec_id, "policy": policy, "seeds": parts[0]["seeds"], "cells": parts[0]["cells"],
            "unreplayed_cells": max(e["unreplayed_cells"] for e in parts),
            "usd": {k: round(sum(e["usd"][k] for e in parts), 4) for k in parts[0]["usd"]},
            "max_cell_high_usd": round(max(cells.values()) if cells else 0.0, 4), "admission_usd": cells, "desks": desks}


def _replayer(spec: Any, policy: str, profiles: Dict[Optional[str], HostedProfile]) -> Callable[[Any], Dict[Any, Any]]:
    """-> f(cell): {desk (None: the one agent): the sizes of the requests that desk's hosted model would be sent}, from
    one replay of the cell by the scripted policy. None instead of the sizes: the policy could not replay the cell."""
    from . import reference
    from .team import reference_team
    pins, configuration = spec.pins, spec.configuration(policy)[1]
    if (None in profiles) != (configuration is None):
        raise HostedConfigError(f"policy {policy!r} is played by " + ("a team (use --team)" if configuration else "one agent"))
    adapters = {desk: make_adapter(p, meter=None, transcript=None) for desk, p in profiles.items()}
    any_profile = next(iter(profiles.values()))
    cfg = {"profile_id": "estimate", "kind": "api", "base_url": any_profile.api_base_url,
           "model_id": any_profile.model_id, "temperature": 0.0}
    seen: Dict[Tuple[str, str, int], Dict[Any, Any]] = {}

    def replay(cell: Any) -> Dict[Any, Any]:
        key = (cell.template_id, cell.world, cell.seed)
        if key not in seen:
            scripted = {None: reference.ReferenceAgent(policy)} if configuration is None else reference_team(policy)
            recorders = {desk: _Recorder(scripted[desk], adapters[desk], p.max_output_tokens)
                         for desk, p in profiles.items()}
            agents, failed = {**scripted, **recorders}, False
            try:
                r.run_episode(spec.template(cell.template_id).task, agents[None] if configuration is None else agents,
                              seed=cell.seed, fault_plan=spec.world_plan(cell.world), model_config=cfg,
                              repeat=cell.repeat, env_version=pins["env_version"],
                              benchmark_version=spec.benchmark_version, grader_version=pins["grader_version"],
                              fixture=spec.fixture_contents(), configuration=configuration)
            except Exception:  # noqa: BLE001 - a cell the reference cannot replay: estimated from its budget
                failed = True
            seen[key] = {desk: rec.bodies or (None if failed else []) for desk, rec in recorders.items()}
        return seen[key]
    return replay


def estimate_run(spec: Any, policy: str, seeds: Optional[Sequence[int]], profile: HostedProfile,
                 progress: Optional[Callable[[int, int], None]] = None, desk: Optional[str] = None,
                 replay: Optional[Callable[[Any], Dict[Any, Any]]] = None, repeats: Optional[int] = None) -> Dict[str, Any]:
    """A cost estimate for running `profile` on `policy`'s cells: low, expected and high, in USD. Sends nothing.
    `desk`: only the requests of that desk of a team policy (`replay`: its team's `_replayer`).

    Each cell is replayed with the scripted reference policy of the same name, measuring the exact request bodies the
    hosted adapter would build (system prompt, tools, history). Then:
    - low: the reference's turns; prompt bytes / 4 tokens, with prompt caching after the first turn; 100 output
      tokens a turn;
    - expected: the reference's turns; bytes / 3.5, cached as in low; the profile's typical_output_tokens a turn;
    - high: the tick budget + 1 turns (the runner's maximum; also one desk's, because a turn it spends resting follows a
      message that cost another desk a tick), prompts growing as in the replay; bytes / 3 plus overhead, uncached, at
      the highest input rate the meter can charge; the full output cap every turn.
    - admission (per cell): the high case with every turn retried the profile's max_retries times, each failed
      attempt kept at its reservation, as the meter charges them. A run starts a cell only if its remaining budget
      covers it. All of these are estimates: future prompt sizes are not known until the model answers.
    A cell the reference policy cannot replay is estimated from its tick budget alone (counted in `unreplayed`)."""
    from . import run as R
    cells = R.planned_cells(spec, policy, seeds, repeats)
    replay = replay if replay is not None else _replayer(spec, policy, {desk: profile})
    prices = profile.prices
    cached_price = prices.input if prices.cached_input is None else prices.cached_input
    per_cell: Dict[int, float] = {}
    totals = {"low": 0.0, "expected": 0.0, "high": 0.0}
    tokens = {"expected_prompt": 0, "expected_completion": 0, "high_prompt": 0, "high_completion": 0}
    unreplayed = 0
    for n, cell in enumerate(cells):
        max_turns = spec.template(cell.template_id).task.max_agent_ticks + 1
        sent = replay(cell)[desk]
        unreplayed += sent is None
        sent = [6000] if sent is None else sent          # [] = a desk the scripted team never woke in this cell
        bodies = sent or [6000]
        growth = (bodies[-1] - bodies[0]) / (len(bodies) - 1) if len(bodies) > 1 else 1200.0
        growth = max(growth, 300.0)

        def cost(prompt_tokens: List[float], out_per_turn: float, cached: bool,
                 input_price: float = prices.input) -> Tuple[float, float, float]:
            usd, p_total = 0.0, 0.0
            prev = 0.0
            for pt in prompt_tokens:
                hit = min(prev, pt) if cached else 0.0
                usd += ((pt - hit) * input_price + hit * cached_price + out_per_turn * prices.output) / 1e6
                p_total += pt
                prev = pt
            return usd, p_total, out_per_turn * len(prompt_tokens)

        low, _, _ = cost([b / 4.0 for b in sent], 100, True)
        exp, ep, ec = cost([b / 3.5 for b in sent], profile.typical_output_tokens, True)
        high_bodies = [bodies[k] if k < len(bodies) else bodies[-1] + (k - len(bodies) + 1) * growth
                       for k in range(max_turns)]
        high, hp, hc = cost([b / CHARS_PER_TOKEN_UPPER + REQUEST_OVERHEAD_TOKENS for b in high_bodies],
                            profile.max_output_tokens, False, attempt_input_price(prices))
        per_cell[n] = round(high * (1 + profile.max_retries), 6)
        totals["low"] += low
        totals["expected"] += exp
        totals["high"] += high
        tokens["expected_prompt"] += int(ep)
        tokens["expected_completion"] += int(ec)
        tokens["high_prompt"] += int(hp)
        tokens["high_completion"] += int(hc)
        if progress is not None:
            progress(n + 1, len(cells))
    return {"profile": profile.id, "model_id": profile.model_id, "provider": profile.provider,
            "spec_id": spec.spec_id, "policy": policy, "seeds": None if seeds is None else list(seeds),
            "cells": len(cells), "unreplayed_cells": unreplayed,
            "usd": {k: round(v, 4) for k, v in totals.items()}, "tokens": tokens,
            "max_cell_high_usd": round(max(per_cell.values()) if per_cell else 0.0, 4),
            "prices_checked": prices.checked, "admission_usd": per_cell}


# -- provider check ------------------------------------------------------------------------------------------------
PROBE_TOOLS = [{"name": "ping", "description": "Confirms that the tool connection works.",
                "params": {"ok": {"type": "boolean", "description": "Always true.", "required": True}}}]
PROBE_MESSAGES = [{"role": "system", "content": "You are checking a tool connection. Use the tool you are given."},
                  {"role": "user", "content": "Call the ping tool once, with ok set to true."}]


def probe(profile: HostedProfile, *, approve_paid: bool, budget_usd: float = 1.0,
          ledger_path: Path = DEFAULT_PROBE_LEDGER, transcript_path: Optional[Path] = None,
          sleep: Callable[[float], None] = time.sleep) -> Dict[str, Any]:
    """One small tool-call request: does the key work, does the model call a tool in this wire format, what did it
    cost? Spend is recorded in `ledger_path` against `budget_usd` (all probes together). Never raises ModelError."""
    if not approve_paid:
        raise HostedConfigError("a provider check sends one paid request: it needs --approve-paid-run")
    ledger = SpendLedger(ledger_path, budget_usd, "probe")
    meter = Meter([ledger], None, {"probe": profile.id, "model_id": profile.model_id})
    if transcript_path is None:                 # every paid request leaves a transcript, the probe's too
        transcript_path = Path(ledger_path).parent / PROBE_TRANSCRIPT_DIR / f"{profile.id}-{_utc().replace(':', '')}.jsonl.gz"
    transcript = Transcript(transcript_path, f"probe-{secrets.token_hex(3)}")
    # one paid attempt at most: a check must not retry into a second charge
    adapter = make_adapter(replace(profile, max_retries=0), meter=meter, transcript=transcript, sleep=sleep)
    out: Dict[str, Any] = {"profile": profile.id, "provider": profile.provider, "model_id": profile.model_id,
                           "ok": False}
    start = time.monotonic()
    try:
        res = adapter.complete(copy.deepcopy(PROBE_MESSAGES), PROBE_TOOLS,
                               {"max_tokens": min(profile.max_output_tokens, 4096),
                                **({"temperature": profile.temperature} if profile.temperature is not None else {}),
                                **({"seed": profile.seed} if profile.seed is not None else {})})
        called = isinstance(res, dict) and res.get("tool") == "ping"
        out.update(ok=called, result="tool_call" if called else "no_tool_call",
                   detail=None if called else "the model answered without calling the tool")
    except BudgetExhausted as e:
        out.update(result="budget", detail=str(e))
    except m.ModelError as e:
        out.update(result=e.kind, status=e.status, detail=str(e))
    out["latency_ms"] = round((time.monotonic() - start) * 1000, 1)
    out["usage"] = adapter.last_call.get("usage")
    out["served_model"] = adapter.last_served_model
    out["served_model_matches"] = served_model_matches(profile.model_id, adapter.last_served_model,
                                                       profile.accepted_served_models)
    out["probe_spend_usd"] = round(ledger.committed_usd(), 6)
    return out
