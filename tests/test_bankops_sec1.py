"""SEC-1 (S1-S6): the security milestone required before any real-model call (FinRel M1 plan, section 6).
In-process fake transports only: no socket, no network, no real credential."""

import contextlib
import http.client
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from minilab.agent import run_agent
from minilab.bankops import cli
from minilab.bankops import grading as g
from minilab.bankops import models as m
from minilab.bankops import runner as r
from minilab.bankops.envs.meridian import ENV_VERSIONS
from minilab.env import MiniBankEnv
from minilab.finbench import spec as finbench_spec

KEY = "sk-sec1-" + "q" * 24 + "-tail"           # a fake key, built at runtime
REF = "env:ARL_SEC1_KEY"
T_PAY = g.load_suite()["tasks"]["MER-PAY-001"]
MODEL = {"profile_id": "api:test-model", "kind": "api", "base_url": "https://api.example.test/v1",
         "model_id": "test-model"}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    """Replays a list of bodies (dict -> JSON) or exceptions, one per request, and records every request."""

    def __init__(self, *steps):
        self.steps, self.requests = list(steps), []

    def open(self, req, timeout=None):
        self.requests.append(req)
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, BaseException):
            raise step
        return step if hasattr(step, "read") else FakeResponse(json.dumps(step).encode())


def tool_reply(name, args, raw=None):
    return {"choices": [{"message": {"tool_calls": [{"function": {
        "name": name, "arguments": raw if raw is not None else json.dumps(args)}}]}, "finish_reason": "tool_calls"}]}


def adapter(**kw):
    return m.OpenAICompatibleAdapter(m.api_profile("test-model", base_url="https://api.example.test/v1",
                                                   credential_ref=REF, **kw.pop("profile", {})), **kw)


def secret_parts(value):
    """Distinctive pieces of a credential: none may appear in any output."""
    return [value[:12], value[12:24], value[-8:]]


class S1CredentialCharacters(unittest.TestCase):
    BAD = {"newline": "\n", "carriage return": "\r", "tab": "\t", "NUL": "\x00", "DEL": "\x7f", "space": " ",
           "latin-1": "é", "non-latin-1": "€", "CJK": "中"}

    def environ(self, value):
        # os.environ cannot hold NUL on any platform; the adapter only reads it through os.environ.get
        return mock.patch.object(m.os, "environ", {"ARL_SEC1_KEY": value})

    def test_a_credential_outside_printable_ascii_is_refused_before_any_request(self):
        for name, bad in self.BAD.items():
            value = KEY[:16] + bad + KEY[16:]
            opener = FakeOpener(tool_reply("get_invoice", {"invoice_id": "INV-1001"}))
            with self.environ(value), mock.patch.object(m, "_OPENER", opener):
                with self.assertRaises(m.ConfigError, msg=name) as ctx:
                    adapter().complete([{"role": "user", "content": "hi"}], [], {})
            self.assertEqual(opener.requests, [], name)                          # nothing was sent
            text = str(ctx.exception) + repr(ctx.exception)
            self.assertIn(REF, text)
            for part in secret_parts(value):
                self.assertNotIn(part, text, name)

    def test_printable_ascii_credentials_still_work(self):
        opener = FakeOpener({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})
        with self.environ(KEY), mock.patch.object(m, "_OPENER", opener):
            self.assertEqual(adapter().complete([{"role": "user", "content": "hi"}], [], {}), {"final": "ok"})
        self.assertEqual(opener.requests[0].get_header("Authorization"), f"Bearer {KEY}")

    def test_the_legacy_agent_loop_records_no_credential(self):
        value = KEY[:16] + "\n" + KEY[16:]
        opener = FakeOpener({"choices": [{"message": {"content": "done"}, "finish_reason": "stop"}]})
        with self.environ(value), mock.patch.object(m, "_OPENER", opener):
            traj = run_agent("t", "Look up customer C101.", MiniBankEnv(), adapter().as_model_fn(), max_steps=2)
        self.assertEqual(opener.requests, [])
        recorded = json.dumps(traj, default=lambda o: getattr(o, "__dict__", str(o)))
        self.assertIn("model_error", recorded)
        for part in secret_parts(value):
            self.assertNotIn(part, recorded)

    def test_the_cli_refuses_and_writes_nothing(self):
        value = KEY[:16] + "\t" + KEY[16:]
        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with self.environ(value), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["run", "--profile", "api", "--model-id", "test-model", "--base-url",
                                 "https://api.example.test/v1", "--credential-ref", REF, "--tasks", "MER-PAY-001",
                                 "--approve-paid-run", "--out", str(Path(tmp) / "runs")])
            self.assertEqual(code, 2)
            self.assertFalse((Path(tmp) / "runs").exists())                    # no run directory, no file
        for part in secret_parts(value):
            self.assertNotIn(part, out.getvalue() + err.getvalue())
        self.assertIn("printable ASCII", err.getvalue())


class S2S3EchoedCredentialInToolCalls(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ARL_SEC1_KEY": KEY})
        patcher.start()
        self.addCleanup(patcher.stop)

    def refused(self, body, key=KEY):
        with mock.patch.dict(os.environ, {"ARL_SEC1_KEY": key}), mock.patch.object(m, "_OPENER", FakeOpener(body)):
            with self.assertRaises(m.MalformedResponseError) as ctx:
                adapter().complete([{"role": "user", "content": "hi"}], [], {})
        self.assertNotIsInstance(ctx.exception, m.InvalidToolCallError)       # provider-attributed, as numeric echo
        self.assertIn("not dispatched", str(ctx.exception))
        for part in secret_parts(key) if len(key) > 8 else [key]:
            self.assertNotIn(part, str(ctx.exception))

    def test_every_form_of_an_echo_is_refused(self):
        escaped = json.dumps({"order_id": "PO-1", "client_ref": KEY}).replace("sk-", "\\u0073k-")
        self.assertNotIn(KEY, escaped)
        for body in (tool_reply("release_payment", {"order_id": "PO-1", "client_ref": KEY}),       # a value
                     tool_reply("release_payment", {"order_id": "PO-1", KEY: "r-1"}),             # a key
                     tool_reply(KEY, {}),                                                          # the tool name
                     tool_reply(f"get_{KEY}", {}),
                     tool_reply("release_payment", None, raw=escaped),                             # \\u-escaped
                     tool_reply("release_payment", {"refs": [{"deep": [KEY]}]})):
            self.refused(body)

    def test_an_echo_in_any_json_scalar_is_refused(self):
        # S3: a credential occurring in true, false or null (contrived, but printable ASCII allows it)
        for key, args in (("true", {"flag": True}), ("alse", {"flag": False}), ("null", {"x": None}),
                          ("12345678", {"amount_cents": 12345678})):
            self.refused(tool_reply("create_payment", args), key=key)

    def test_a_scalar_echo_in_provider_metadata_is_withheld(self):
        body = {"choices": [{"message": {"content": "ok"}, "finish_reason": None}],
                "usage": {"prompt_tokens": 3, "cached": True}, "system_fingerprint": None}
        for key, field in (("true", ("usage", "cached")), ("null", ("finish_reason",))):
            a = adapter()
            with mock.patch.dict(os.environ, {"ARL_SEC1_KEY": key}), mock.patch.object(m, "_OPENER", FakeOpener(body)):
                a.complete([{"role": "user", "content": "hi"}], [], {})
            value = a.last_call
            for k in field:
                value = value[k]
            self.assertEqual(value, "***", key)
        self.assertEqual(a.last_call["usage"]["prompt_tokens"], 3)

    def test_a_refused_turn_never_reaches_the_bank(self):
        def episode(key, reply):
            with mock.patch.dict(os.environ, {"ARL_SEC1_KEY": key}), mock.patch.object(m, "_OPENER", FakeOpener(reply)):
                return r.run_episode(T_PAY, adapter().as_model_fn(), seed=11, model_config=MODEL, max_model_turns=3)
        echo = episode(KEY, tool_reply("create_payment", {"invoice_id": "INV-1001", "payee_id": "PY-01",
                                                          "amount_cents": 180000, "client_ref": KEY}))
        digits = "7" + "0123456789" * 3                          # the existing numeric-echo path, for comparison
        numeric = episode(digits, tool_reply("create_payment", {"invoice_id": "INV-1001", "payee_id": "PY-01",
                                                                "amount_cents": int(digits)}))
        for res in (echo, numeric):
            self.assertEqual([e for e in res["trace"]["events"] if e["type"] == "tool_call"], [])  # no request
            self.assertEqual(res["execution"]["termination"], "model_error")
        self.assertEqual((echo["execution"]["termination"], echo["execution"]["attribution"]),
                         (numeric["execution"]["termination"], numeric["execution"]["attribution"]))
        recorded = json.dumps(echo)
        self.assertNotIn(KEY, recorded)
        self.assertNotIn("***", json.dumps(echo["trace"]["events"]))         # no substituted call was recorded


class S4ModelConfigURL(unittest.TestCase):
    def test_bad_urls_are_refused_without_echo(self):
        for url in ("https://user:pw-value@api.example.test/v1", "https://tok-value@api.example.test/v1",
                    "https://api.example.test/v1?key=q-value", "https://api.example.test/v1?",
                    "https://api.example.test/v1#", "https://api.example.test/v1#f-value",
                    "https://api.example.test:99999/v1", "https://api.example.test:port-value/v1"):
            with self.assertRaises(g.GradingError, msg=url) as ctx:
                g.sanitize_model_config({**MODEL, "base_url": url})
            self.assertNotIn("value", str(ctx.exception), url)

    def test_valid_and_absent_urls_pass(self):
        for url in (None, "https://openrouter.ai/api/v1", "http://127.0.0.1:8081/v1", "http://[::1]:8080/v1",
                    "https://api.example.test/v1"):
            self.assertEqual(g.sanitize_model_config({**MODEL, "base_url": url})["base_url"], url)


class S5OperationalLimits(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ARL_SEC1_KEY": KEY})
        patcher.start()
        self.addCleanup(patcher.stop)

    def http_error(self, code, retry_after):
        return urllib.error.HTTPError("https://api.example.test/v1/chat/completions", code, "x",
                                      {"Retry-After": retry_after}, io.BytesIO(b"{}"))

    def test_retry_after_is_clamped(self):
        slept = []
        ok = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
        a = adapter(profile={"max_retries": 1}, sleep=slept.append)
        with mock.patch.object(m, "_OPENER", FakeOpener(self.http_error(429, "86400"), ok)):
            self.assertEqual(a.complete([{"role": "user", "content": "hi"}], [], {}), {"final": "ok"})
        self.assertEqual(slept, [m.MAX_RETRY_AFTER_S])

    def test_a_non_ascii_retry_after_keeps_the_status_error(self):
        for value in ("²", "٣", "1.5", "-3"):
            with mock.patch.object(m, "_OPENER", FakeOpener(self.http_error(429, value))):
                with self.assertRaises(m.RateLimitError, msg=value) as ctx:
                    adapter().complete([{"role": "user", "content": "hi"}], [], {})
            self.assertIsNone(ctx.exception.retry_after)

    def test_an_oversize_body_is_refused_without_reading_past_the_cap(self):
        reads = []

        class Endless(FakeResponse):
            def read(self, n=-1):
                if n is None or n < 0:
                    raise AssertionError("an uncapped read")
                reads.append(n)
                return b" " * n
        with mock.patch.object(m, "MAX_RESPONSE_BYTES", 1000), mock.patch.object(m, "_OPENER", FakeOpener(Endless())):
            with self.assertRaises(m.MalformedResponseError) as ctx:
                adapter().complete([{"role": "user", "content": "hi"}], [], {})
        self.assertEqual(reads, [1001])
        self.assertIn("exceeds 1000 bytes", str(ctx.exception))

    def test_a_body_shorter_than_its_content_length_is_never_parsed(self):
        class Sock:                                        # a real http.client response over an in-memory socket
            def __init__(self, data):
                self.data = data

            def makefile(self, *a, **kw):
                return io.BytesIO(self.data)

        def response(declared, body):
            resp = http.client.HTTPResponse(Sock(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % declared + body))
            resp.begin()
            return resp
        body = json.dumps(tool_reply("release_payment", {"order_id": "PO-1", "client_ref": "r-1"})).encode()
        with mock.patch.object(m, "_OPENER", FakeOpener(response(len(body) + 40, body))):
            with self.assertRaises(m.TransportError) as ctx:     # valid JSON, but not the whole response
                adapter().complete([{"role": "user", "content": "hi"}], [], {})
        self.assertIn("IncompleteRead", str(ctx.exception))
        with mock.patch.object(m, "_OPENER", FakeOpener(response(len(body), body))):
            out = adapter().complete([{"role": "user", "content": "hi"}], [], {})
        self.assertEqual(out["tool"], "release_payment")

    def test_deep_tool_arguments_are_invalid_output_without_a_credential(self):
        deep = '{"x":' * 600 + "0" + "}" * 600                # parses, but the runner would deep-copy it
        local = m.OpenAICompatibleAdapter(m.local_profile("m", base_url="http://gpu-box.lan:8080/v1"))
        with mock.patch.object(m, "_OPENER", FakeOpener(tool_reply("get_invoice", None, raw=deep))):
            with self.assertRaises(m.InvalidToolCallError):
                local.complete([{"role": "user", "content": "hi"}], [], {})
            res = r.run_episode(T_PAY, local.as_model_fn(), seed=11, max_model_turns=2,
                                model_config={**MODEL, "kind": "local", "base_url": "http://gpu-box.lan:8080/v1"})
        self.assertEqual((res["execution"]["termination"], res["execution"]["attribution"]),
                         ("invalid_model_output", "agent"))

    def test_pathological_nesting_is_a_typed_error(self):
        deep = FakeResponse(b'{"choices": ' + b"[" * 100_000 + b"]" * 100_000 + b"}")
        nested = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {}}
        node = nested["usage"]
        for _ in range(m.MAX_RESPONSE_DEPTH):
            node["x"] = {}
            node = node["x"]
        for body in (deep, nested):
            with mock.patch.object(m, "_OPENER", FakeOpener(body)):
                with self.assertRaises(m.MalformedResponseError):
                    adapter().complete([{"role": "user", "content": "hi"}], [], {})


class S6CliLimits(unittest.TestCase):
    def test_the_default_output_is_resolved_only_when_a_run_needs_it(self):
        # M3 (CLI 0.4.0): the home directory is looked up only for a real run without --out
        with mock.patch.object(Path, "home", side_effect=RuntimeError("no home")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["run", "--profile", "local", "--model-id", "m", "--tasks", "MER-PAY-001",
                                       "--dry-run"]), 0)
            self.assertIsNone(cli.build_parser().parse_args(["run", "--profile", "local", "--model-id", "m"]).out)
        with mock.patch.object(Path, "home", return_value=Path("/fixed-home")):        # deterministic, offline
            self.assertEqual(cli.default_out(), Path("/fixed-home") / ".arl" / "bankops" / "runs")

    def test_nonpositive_limits_exit_2_and_create_nothing(self):
        for flag in ("--max-episodes", "--max-total-tokens"):
            for value in ("0", "-1"):
                with tempfile.TemporaryDirectory() as tmp:
                    out = Path(tmp) / "runs"
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as ctx:
                            cli.main(["run", "--profile", "local", "--model-id", "m", "--tasks", "MER-PAY-001",
                                      flag, value, "--out", str(out)])
                    self.assertEqual(ctx.exception.code, 2, (flag, value))
                    self.assertFalse(out.exists(), (flag, value))

    def test_a_run_records_the_adapter_and_cli_versions(self):
        finish = tool_reply("finish", {"status": "failed", "payments": []})
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(m, "_DIRECT_OPENER", FakeOpener(finish)), \
                mock.patch.object(cli, "capture_server_props", return_value={"available": False}), \
                contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["run", "--profile", "local", "--model-id", "m", "--base-url", "http://127.0.0.1:9/v1",
                             "--tasks", "MER-PAY-001", "--max-episodes", "1", "--max-total-tokens", "1",
                             "--out", str(Path(tmp) / "runs")])
            manifest = json.loads(next((Path(tmp) / "runs").iterdir()).joinpath("manifest.json").read_text("utf-8"))
        self.assertEqual(code, 0)
        # SEC-1 introduced adapter 0.2.0 and CLI 0.3.0; M2 moved the adapter on to 0.3.0 (V3)
        self.assertEqual((manifest["adapter_version"], manifest["cli_version"]), (m.ADAPTER_VERSION, cli.CLI_VERSION))
        self.assertEqual(cli.CLI_VERSION, "bankops-cli/0.4.0")      # 0.3.0 was SEC-1; M3 moved the default output


class Acceptance(unittest.TestCase):
    def test_runner_grader_and_environment_versions_are_unchanged(self):
        # what SEC-1 must not change: every historical version (M2 adds environment 0.6 and grader 0.8.0 beside them)
        self.assertEqual(r.RUNNER_VERSION, "meridian-runner/0.6.0")
        self.assertEqual([r.runner_version(v) for v in ("0.1", "0.2", "0.3", "0.4", "0.5")],
                         ["meridian-runner/0.6.0"] * 5)
        self.assertEqual(g.GRADER_VERSION, "meridian-grader/0.7.0")
        self.assertEqual(ENV_VERSIONS[:5], ("0.1", "0.2", "0.3", "0.4", "0.5"))

    def test_the_finrel_spec_still_passes_its_pin_check(self):
        self.assertEqual(finbench_spec.load_spec("finrel-0.1-dev").pin_mismatches, ())


if __name__ == "__main__":
    unittest.main()
