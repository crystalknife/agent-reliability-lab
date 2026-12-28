"""One model-adapter contract for BankOps, over the OpenAI-compatible chat-completions protocol.

Standard-library HTTP only (decision D4): explicit timeouts, no hidden SDK retries, errors typed at
the HTTP boundary. One adapter serves hosted OpenAI-compatible APIs and local servers (Ollama,
vLLM, llama-server). It returns exactly the `run_agent` contract (src/minilab/agent.py:117):
{"tool", "arguments"} | {"calls", [...]} | {"final"}.

Credentials are references ("env:NAME"), resolved only when a request is sent; the value never
appears in a profile, error, health result or call record.
"""

from __future__ import annotations

import copy
import http.client
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from minilab.models.local import to_api_messages  # same message translation as the legacy local adapter

_ENV_REF = re.compile(r"^env:([A-Z_][A-Z0-9_]*)$")
_RETRYABLE = ("rate_limited", "server", "timeout")
MAX_BODY_SNIPPET = 200
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
# 0.2.0 (SEC-1): credentials outside printable ASCII are refused; a tool call that carries the credential anywhere is
# refused before dispatch (it was redacted to "***"); bounded Retry-After, response size and nesting. 0.1.0 = the
# unversioned adapter before SEC-1. Recorded in the CLI manifest; environment, grader and runner are unchanged.
# 0.3.0 (M2, V3): a response that ends with finish_reason "tool_calls" but carries no tool call, or whose content
# is not a string, is a provider-attributed MalformedResponseError instead of an (empty) final report.
# 0.4.0 (B5): the `reasoning_content` a server returns with tool calls goes back to it on the same turn, within one
# conversation. gpt-oss (llama.cpp issue 32964) and DeepSeek need it between tool calls. It is still never recorded.
# 0.5.0 (issue #25): a tool call with no name, or with a number JSON does not have (NaN, Infinity, 1e999), is invalid
# model output, never dispatched.
# 0.6.0: the first request of a conversation on a local server says `cache_prompt: false` (llama-server's field), so an
# episode does not depend on what the one before it left in the server's prompt cache. Later turns may use the cache.
ADAPTER_VERSION = "bankops-adapter/0.6.0"
MAX_RETRY_AFTER_S = 60.0                  # a server-supplied delay above this is clamped to it
MAX_RESPONSE_BYTES = 4 * 1024 * 1024      # a chat completion is far smaller; a larger body is refused unread
MAX_RESPONSE_DEPTH = 64                   # JSON nesting a chat completion never needs
_ASCII_DIGITS = re.compile(r"[0-9]+")     # str.isdigit() also accepts "²", which float() rejects


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: urllib would resend the Authorization header to the new location, which may
    be another origin. A 3xx surfaces as an HTTPError (RequestRejectedError) instead."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)
# Loopback requests never go through a proxy: a configured http_proxy would otherwise carry a loopback
# request (and its Authorization header) over the network in cleartext.
_DIRECT_OPENER = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))


def is_loopback(url: str) -> bool:
    """Is the URL's host this machine (127.0.0.1, localhost or ::1)?"""
    return urllib.parse.urlsplit(url).hostname in LOOPBACK_HOSTS


def _opener_for(url: str):
    return _DIRECT_OPENER if is_loopback(url) else _OPENER


def _redact(text: str, secret: Optional[str]) -> str:
    return text.replace(secret, "***") if secret else text


def _redact_decoded(value: Any, secret: Optional[str]) -> Any:
    """Redact every string (keys and values) of decoded JSON: a JSON-escaped key ("\\u0073k-...") is not a
    substring of the raw text, but it is after decoding."""
    if isinstance(value, str):
        return _redact(value, secret)
    if (value is None or isinstance(value, (bool, int, float))) and secret and secret in json.dumps(value):
        return "***"      # a scalar whose JSON text (a number, true, false, null) holds the credential is withheld
    if isinstance(value, dict):
        return {_redact_decoded(k, secret): _redact_decoded(v, secret) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_decoded(v, secret) for v in value]
    return value


def _echoes(value: Any, secret: Optional[str]) -> bool:
    """Does decoded JSON carry the credential anywhere: in a string (key or value; a JSON-escaped echo is decoded
    by now), or in the JSON text of a scalar (a number, true, false or null)?"""
    if not secret:
        return False
    if isinstance(value, dict):
        return any(_echoes(k, secret) or _echoes(v, secret) for k, v in value.items())
    if isinstance(value, list):
        return any(_echoes(v, secret) for v in value)
    return secret in (value if isinstance(value, str) else json.dumps(value))


def _too_deep(value: Any, limit: int) -> bool:
    """Is decoded JSON nested deeper than `limit` (iterative: never recurses itself)?"""
    stack = [(value, 1)]
    while stack:
        v, depth = stack.pop()
        if isinstance(v, (dict, list)):
            if depth > limit:
                return True
            stack.extend((x, depth + 1) for x in (v.values() if isinstance(v, dict) else v))
    return False


# -- typed errors ------------------------------------------------------------
class ModelError(Exception):
    """Base error. `origin` says where the failure arose: config | provider | transport | adapter."""
    kind, origin = "error", "adapter"

    def __init__(self, message: str, *, status: Optional[int] = None, retry_after: Optional[float] = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class ConfigError(ModelError):
    kind, origin = "config", "config"


class AuthError(ModelError):
    kind, origin = "auth", "provider"


class NotFoundError(ModelError):
    kind, origin = "not_found", "provider"


class RequestRejectedError(ModelError):
    kind, origin = "rejected", "provider"


class RateLimitError(ModelError):
    kind, origin = "rate_limited", "provider"


class ServerError(ModelError):
    kind, origin = "server", "provider"


class ModelTimeoutError(ModelError):
    kind, origin = "timeout", "transport"


class TransportError(ModelError):
    kind, origin = "transport", "transport"


class MalformedResponseError(ModelError):
    kind, origin = "malformed", "provider"


class InvalidToolCallError(MalformedResponseError):
    """A well-formed response whose *model-generated* tool call is unusable (no name, arguments that
    are not a JSON object). Attributed to the model (an agent failure), not to the provider."""
    kind, origin = "invalid_tool_call", "model"


class TruncatedResponseError(InvalidToolCallError):
    """The model's output was cut off at the output-length limit (`finish_reason == "length"`).

    Verified against llama.cpp llama-server b11435: a tool call cut off this way arrives with NO
    `tool_calls` and the partial call as plain `content` (e.g. '<tool_call>\\n{"name": "'), so it must
    never be read as a deliberate final answer. Attributed to the model; usage is still recorded."""
    kind, origin = "truncated", "model"

    def __init__(self, message: str, *, partial_content: str = "", **kw):
        super().__init__(message, **kw)
        self.partial_content = partial_content


def _error_for_status(status: int) -> type:
    if status in (401, 403):
        return AuthError
    if status == 404:
        return NotFoundError
    if status == 429:
        return RateLimitError
    if status >= 500:
        return ServerError
    return RequestRejectedError


# -- profiles and credentials ---------------------------------------------------
@dataclass(frozen=True)
class ModelProfile:
    id: str
    kind: str                      # "api" | "local"
    base_url: str                  # OpenAI-compatible root, e.g. https://host/v1
    model_id: str                  # always explicit; no built-in catalogue
    credential_ref: Optional[str] = None   # "env:NAME" or None (local servers only)
    timeout_s: float = 60.0
    max_retries: int = 0

    def __post_init__(self):
        if self.kind not in ("api", "local"):
            raise ConfigError(f"profile {self.id!r}: kind must be 'api' or 'local'")
        if not re.match(r"^https?://[^\s]+$", self.base_url or ""):
            raise ConfigError(f"profile {self.id!r}: base_url must be an http(s) URL")
        try:
            url = urllib.parse.urlsplit(self.base_url)
            url.port                                           # validates the port as well (raises ValueError)
        except ValueError:
            # never echo the URL: it may hold a pasted credential
            raise ConfigError(f"profile {self.id!r}: base_url is not a valid URL") from None
        if url.username is not None or url.password is not None:
            # userinfo is a credential inside the URL, and base_url is recorded in every result: refuse it
            raise ConfigError(f"profile {self.id!r}: base_url must not contain user information")
        if "?" in self.base_url or "#" in self.base_url:       # an empty query or fragment too: the path is appended
            # a query (?key=...) can carry a credential too, and base_url is printed and recorded: refuse it
            raise ConfigError(f"profile {self.id!r}: base_url must not contain a query or fragment")
        if self.credential_ref is not None and url.scheme != "https":
            # plain HTTP never authenticates the recipient, not even on loopback (another local process may hold
            # the port): a credential is sent only over https. Credential-free local profiles keep plain HTTP.
            raise ConfigError(f"profile {self.id!r}: a credential is sent only over https")
        if not self.model_id:
            raise ConfigError(f"profile {self.id!r}: model_id is required")
        if self.credential_ref is not None and not _ENV_REF.match(self.credential_ref):
            # never echo the value: it may be a pasted secret
            raise ConfigError(f"profile {self.id!r}: credential_ref must be 'env:NAME' (a reference, not a secret)")
        if self.kind == "api" and self.credential_ref is None:
            raise ConfigError(f"profile {self.id!r}: an api profile needs a credential_ref")
        if not (0 < self.timeout_s <= 600):
            raise ConfigError(f"profile {self.id!r}: timeout_s must be in (0, 600]")
        if not (isinstance(self.max_retries, int) and 0 <= self.max_retries <= 5):
            raise ConfigError(f"profile {self.id!r}: max_retries must be an int in [0, 5]")


def api_profile(model_id: str, *, base_url: str = "https://openrouter.ai/api/v1",
                credential_ref: str = "env:OPENROUTER_API_KEY", **kw) -> ModelProfile:
    """Hosted OpenAI-compatible API profile (OpenRouter by default; any compatible base_url works)."""
    return ModelProfile(id=kw.pop("id", f"api:{model_id}"), kind="api", base_url=base_url,
                        model_id=model_id, credential_ref=credential_ref, **kw)


def local_profile(model_id: str, *, base_url: str = "http://127.0.0.1:11434/v1", **kw) -> ModelProfile:
    """Local inference profile. Default is Ollama; vLLM and llama-server differ only in base_url."""
    return ModelProfile(id=kw.pop("id", f"local:{model_id}"), kind="local", base_url=base_url,
                        model_id=model_id, **kw)


def resolve_credential(ref: Optional[str]) -> Optional[str]:
    if ref is None:
        return None
    m = _ENV_REF.match(ref)
    if not m:
        raise ConfigError("credential_ref must be 'env:NAME'")
    value = os.environ.get(m.group(1))
    if not value:
        raise ConfigError(f"credential {ref} is not set in the environment")
    if not all("\x21" <= c <= "\x7e" for c in value):
        # a newline, tab, NUL, DEL, space or non-ASCII character would reach the Authorization header, where
        # http.client's error message quotes the whole header value: refuse it before any request, naming only ref
        raise ConfigError(f"credential {ref} contains characters outside printable ASCII (0x21-0x7E); refused")
    return value


# -- tool-schema translation (same shape as the legacy local adapter) ------------------
def to_api_tools(tool_schemas: List[Dict]) -> List[Dict]:
    tools = []
    for tool in tool_schemas:
        if "parameters" in tool:                              # it is written as a JSON schema already (casework)
            tools.append({"type": "function", "function": tool})
            continue
        properties: Dict[str, Any] = {}
        required: List[str] = []
        for name, spec in tool.get("params", {}).items():
            prop: Dict[str, Any] = {"type": spec.get("type", "string")}
            for key in ("description", "items"):
                if key in spec:
                    prop[key] = spec[key]
            properties[name] = prop
            if spec.get("required"):
                required.append(name)
        tools.append({"type": "function", "function": {
            "name": tool["name"], "description": tool.get("description", ""),
            "parameters": {"type": "object", "properties": properties, "required": required}}})
    return tools


# -- adapter ---------------------------------------------------------------------------
class OpenAICompatibleAdapter:
    RETRYABLE = _RETRYABLE                # error kinds _request retries (the hosted adapter adds transport)
    """ModelAdapter for any OpenAI-compatible /chat/completions endpoint."""

    def __init__(self, profile: ModelProfile, *, sleep: Callable[[float], None] = time.sleep):
        self.profile = profile
        self._sleep = sleep
        self.last_call: Dict[str, Any] = {}
        # (calls, reasoning_content or None) of each tool-calling reply of this conversation: kept only for the wire
        self._reasoning: List[Tuple[List[Dict[str, Any]], Optional[str]]] = []

    def __repr__(self):
        return f"OpenAICompatibleAdapter(profile={self.profile.id!r}, model={self.profile.model_id!r})"

    # the request path under base_url; a subclass for another wire protocol (e.g. Anthropic's /messages) overrides it
    ENDPOINT = "/chat/completions"

    def _headers(self, secret: Optional[str]) -> Dict[str, str]:
        """The request headers for one attempt. A subclass for another provider overrides how the credential is
        sent; the value only ever reaches a header, never a profile, error or record."""
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if secret:
            headers["Authorization"] = f"Bearer {secret}"
        return headers

    def _post(self, body: Dict[str, Any]):
        """One attempt -> (response JSON, the credential this attempt sent). The caller redacts with exactly that
        credential (a rotated environment variable must not leave the sent one unredacted)."""
        secret = resolve_credential(self.profile.credential_ref)
        headers = self._headers(secret)
        req = urllib.request.Request(self.profile.base_url.rstrip("/") + self.ENDPOINT,
                                     data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")

        def snippet(raw: bytes) -> str:
            if secret:
                # an untrusted body of a credentialed request may echo the key in a form literal redaction
                # misses (JSON escapes): never include it; the status and error class remain
                return "(response body withheld: credentialed request)"
            return raw.decode("utf-8", "replace")[:MAX_BODY_SNIPPET]

        try:
            with _opener_for(self.profile.base_url).open(req, timeout=self.profile.timeout_s) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES + 1)          # never reads past the cap
                # read(n), unlike read(), returns a short body WITHOUT IncompleteRead when the server stops before
                # its declared Content-Length (http.client keeps the undelivered count in `length`)
                truncated = len(raw) <= MAX_RESPONSE_BYTES and bool(getattr(resp, "length", None))
        except urllib.error.HTTPError as e:
            retry_after = None
            ra = e.headers.get("Retry-After") if e.headers else None
            if ra and _ASCII_DIGITS.fullmatch(ra.strip()):
                retry_after = min(float(ra.strip()), MAX_RETRY_AFTER_S)   # "86400" must not stall a run for a day
            cls = _error_for_status(e.code)
            try:
                detail = snippet(e.read(4 * MAX_BODY_SNIPPET))   # only an excerpt is ever used
            except (OSError, http.client.HTTPException):   # e.g. IncompleteRead: keep the status-based error
                detail = ""
            raise cls(f"HTTP {e.code} from {self.profile.id}: {detail}", status=e.code,
                      retry_after=retry_after) from None
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise ModelTimeoutError(f"timed out after {self.profile.timeout_s}s ({self.profile.id})") from None
            raise TransportError(f"transport failure ({self.profile.id}): {type(e.reason).__name__}") from None
        except (socket.timeout, TimeoutError):
            raise ModelTimeoutError(f"timed out after {self.profile.timeout_s}s ({self.profile.id})") from None
        except http.client.HTTPException as e:   # e.g. IncompleteRead: not an OSError
            raise TransportError(f"transport failure ({self.profile.id}): {type(e).__name__}") from None
        except OSError as e:  # connection reset, remote disconnect while reading
            raise TransportError(f"transport failure ({self.profile.id}): {type(e).__name__}") from None
        if truncated:                                           # never parsed, so never dispatched
            raise TransportError(f"transport failure ({self.profile.id}): IncompleteRead")
        if len(raw) > MAX_RESPONSE_BYTES:
            raise MalformedResponseError(f"response from {self.profile.id} exceeds {MAX_RESPONSE_BYTES} bytes")
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            raise MalformedResponseError(f"non-JSON response from {self.profile.id}: {snippet(raw)!r}") from None
        if not isinstance(data, dict):
            raise MalformedResponseError(f"response from {self.profile.id} is not a JSON object")
        if _too_deep(data, MAX_RESPONSE_DEPTH):
            # every later step (redaction, echo checks) walks the response recursively
            raise MalformedResponseError(f"response from {self.profile.id} is nested deeper than {MAX_RESPONSE_DEPTH}")
        return data, secret

    def _request(self, body: Dict[str, Any]):
        """POST with the profile's retry policy (retries only rate limits, 5xx and timeouts)."""
        attempt = 0
        while True:
            start = time.monotonic()
            try:
                data, secret = self._post(body)
                # provider metadata is recorded too: redact every string in it with the credential just sent
                self.last_call = {"latency_ms": round((time.monotonic() - start) * 1000, 1),
                                  "attempts": attempt + 1, "usage": _redact_decoded(data.get("usage"), secret)}
                return data, secret
            except ModelError as e:
                if e.kind not in self.RETRYABLE or attempt >= self.profile.max_retries:
                    self.last_call = {"attempts": attempt + 1, "error_kind": e.kind, "status": e.status}
                    raise
                delay = e.retry_after if e.retry_after is not None else min(8.0, 0.5 * 2 ** attempt)
                self._sleep(delay)
                attempt += 1

    def _build_body(self, messages: List[Dict], tool_schemas: List[Dict], config: Dict) -> Dict[str, Any]:
        """The request body for one turn (no network). A subclass for a hosted provider adjusts it (the name of the
        output-length field, provider routing options); the estimator measures prompts with it."""
        body: Dict[str, Any] = {"model": self.profile.model_id, "messages": to_api_messages(messages),
                                "temperature": config.get("temperature", 0.0)}
        for key in ("max_tokens", "seed"):
            if config.get(key) is not None:
                body[key] = config[key]
        if tool_schemas:
            body["tools"] = to_api_tools(tool_schemas)
            body["tool_choice"] = "auto"
            self._attach_reasoning(body["messages"])
        if self.profile.kind == "local" and not any(x.get("role") == "assistant" for x in messages):
            body["cache_prompt"] = False
        return body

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
                if j == 0 and rc:
                    msg["reasoning_content"] = rc
                j += 1
                if j == len(calls):
                    k, j = k + 1, 0

    def complete(self, messages: List[Dict], tool_schemas: List[Dict], config: Dict) -> Dict[str, Any]:
        """config: temperature (default 0.0); optional max_tokens (per-response output cap) and seed
        (sampling seed). Optional fields are sent only when given, so earlier request bodies are unchanged."""
        if not any(x.get("role") == "assistant" for x in messages):
            self._reasoning = []                      # a new conversation
        data, secret = self._request(self._build_body(messages, tool_schemas, config))
        try:
            choice = data["choices"][0]
            message = choice["message"]
            if not isinstance(message, dict):
                raise TypeError
        except (KeyError, IndexError, TypeError):
            raise MalformedResponseError(f"response from {self.profile.id} has no choices[0].message") from None
        finish_reason = choice.get("finish_reason")
        # A provider that echoes the key must not put it into any recorded export: assistant_text, the final
        # text, partial content and tool-call arguments all come from this one redacted message (redacted with
        # the credential this request actually sent).
        visible = message.get("content")
        visible = _redact(visible, secret) if isinstance(visible, str) else visible
        # Model-visible assistant text (also the text that accompanies tool calls). A separate
        # `reasoning_content` field (hidden chain-of-thought on some servers) is never recorded; only
        # the fact that one was present and withheld.
        # recorded (and copied into the trace) redacted; the raw value only drives the length check below
        self.last_call.update(finish_reason=_redact_decoded(finish_reason, secret),
                              system_fingerprint=_redact_decoded(data.get("system_fingerprint"), secret),
                              assistant_text=visible if isinstance(visible, str) and visible else None,
                              reasoning_content_withheld=bool(message.get("reasoning_content")
                                                              or message.get("reasoning")))
        if visible is not None and not isinstance(visible, str):
            # 0.3.0 (V3): checked before any tool call is returned, so it is never dispatched with malformed content
            raise MalformedResponseError(f"response from {self.profile.id} has non-string content")
        if finish_reason == "length":
            partial = visible if isinstance(visible, str) else ""
            raise TruncatedResponseError(
                f"output from {self.profile.id} stopped at the length limit ({len(partial)} characters of "
                f"partial content; tool_calls {'present' if message.get('tool_calls') else 'absent'})",
                partial_content=partial[:2000])
        calls = message.get("tool_calls")
        if calls is None:
            calls = []
        elif not isinstance(calls, list):
            # e.g. "tool_calls": false or 1: malformed output, never read as a final report
            raise InvalidToolCallError(f"invalid tool_calls from {self.profile.id}")
        if calls:
            parsed = []
            for call in calls:
                try:
                    fn = call["function"]
                    # parse the ORIGINAL text: an escaped key ("\\u0073k-...") only matches after decoding
                    raw_args = fn.get("arguments")
                    if raw_args is None or raw_args == "":
                        raw_args = "{}"                      # a call with no arguments
                    elif not isinstance(raw_args, str):
                        raise ValueError                     # JSON false, [] or {} natively: not a valid call
                    args = json.loads(raw_args)
                    if not isinstance(args, dict) or not isinstance(fn["name"], str) or not fn["name"]:
                        raise ValueError                     # a tool call needs a name and object arguments
                    if _too_deep(args, MAX_RESPONSE_DEPTH):
                        raise ValueError                     # the runner deep-copies arguments: bound them here
                    json.dumps(args, allow_nan=False)        # ValueError for NaN and Infinity, which json.loads accepts
                    echoed = bool(secret) and (secret in fn["name"] or _echoes(args, secret))
                except (KeyError, TypeError, ValueError, AttributeError, RecursionError):   # "function": null; absurd nesting
                    raise InvalidToolCallError(f"invalid tool call from {self.profile.id}") from None
                if echoed:
                    # the credential in the name, a key, a value or any JSON scalar: substituting "***" would change
                    # what the bank executes (and put the substitute in its audit log), so no call of this response
                    # is dispatched (the error names no value)
                    raise MalformedResponseError(f"tool calls from {self.profile.id} echo the credential; "
                                                 "not dispatched")
                parsed.append({"tool": fn["name"], "arguments": args})
            rc = message.get("reasoning_content")
            self._reasoning.append((copy.deepcopy(parsed), rc if isinstance(rc, str) and rc else None))
            return parsed[0] if len(parsed) == 1 else {"calls": parsed}
        # 0.3.0 (V3): a provider malformation is the provider's, never an agent's final report
        if finish_reason == "tool_calls":
            raise MalformedResponseError(f"response from {self.profile.id} ends with tool_calls but carries none")
        return {"final": visible if isinstance(visible, str) else ""}

    def as_model_fn(self):
        """The callable `run_agent` expects: model_fn(messages, tool_schemas, config)."""
        return self.complete


def health_check(profile: ModelProfile, *, adapter_cls=OpenAICompatibleAdapter) -> Dict[str, Any]:
    """One minimal request. Never raises; returns {ok, kind, latency_ms, status, profile}."""
    start = time.monotonic()
    out: Dict[str, Any] = {"profile": profile.id, "ok": False, "kind": None, "status": None}
    try:
        adapter = adapter_cls(profile)
        adapter._request({"model": profile.model_id, "max_tokens": 1,
                          "messages": [{"role": "user", "content": "ping"}]})
        out.update(ok=True, kind="ok")
    except ModelError as e:
        out.update(kind=e.kind, status=e.status)
    out["latency_ms"] = round((time.monotonic() - start) * 1000, 1)
    return out
