"""BankOps adapter hardening (CodeRabbit findings on PR #15): credentials never leave over cleartext, in a URL,
through a redirect, in a truncated error body or in recorded assistant text; malformed transport and tool-call
responses become typed errors. In-process fakes only: no socket, no network."""

import http.client
import io
import json
import os
import subprocess
import sys
import unittest
import urllib.error
import urllib.request
from unittest import mock

from minilab.bankops import cli
from minilab.bankops import models as m

KEY = "sk-hardening-" + "x" * 32          # a fake key, built at runtime


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    """Stands in for the adapter's opener: returns a body, or raises, and records the request."""

    def __init__(self, body=None, exc=None):
        self.body, self.exc, self.requests = body, exc, []

    def open(self, req, timeout=None):
        self.requests.append(req)
        if self.exc is not None:
            raise self.exc
        return FakeResponse(json.dumps(self.body).encode())


def adapter():
    return m.OpenAICompatibleAdapter(m.api_profile("test-model", base_url="https://api.example.test/v1",
                                                   credential_ref="env:ARL_TEST_KEY"))


class TestProfiles(unittest.TestCase):
    def test_credentials_only_over_https(self):
        # CodeRabbit (PR #15 full review, models.py:171): plain HTTP does not authenticate the recipient, not even
        # on loopback, where another local process may hold the configured port
        for bad in ("http://provider.example/v1", "http://127.0.0.1:8080/v1", "http://localhost:8080/v1",
                    "http://[::1]:8080/v1"):
            with self.assertRaises(m.ConfigError, msg=bad):
                m.api_profile("x", base_url=bad, credential_ref="env:K")
        for ok in ("https://provider.example/v1", "https://127.0.0.1:8443/v1"):
            m.api_profile("x", base_url=ok, credential_ref="env:K")
        m.local_profile("x", base_url="http://gpu-box.lan:8080/v1")      # no credential: plain http allowed
        m.local_profile("x", base_url="http://127.0.0.1:8081/v1")

    def test_user_information_in_the_url_is_refused(self):
        for url in ("https://user:pass@provider.example/v1", "https://token@provider.example/v1"):
            with self.assertRaises(m.ConfigError) as ctx:
                m.api_profile("x", base_url=url, credential_ref="env:K")
            self.assertNotIn("pass", str(ctx.exception))


    def test_an_empty_query_or_fragment_is_refused_too(self):
        # issue #25: "https://host/v1?" has an empty query, so the path would be appended behind the "?"
        for url in ("https://provider.example/v1?", "https://provider.example/v1#"):
            with self.assertRaises(m.ConfigError, msg=url):
                m.api_profile("x", base_url=url, credential_ref="env:K")


class TestServerProps(unittest.TestCase):
    def test_a_malformed_description_is_unavailable_and_stops_no_run(self):
        # issue #25: these raised AttributeError or RecursionError before the first episode
        class Raw:
            def __init__(self, raw):
                self.raw = raw

            def open(self, req, timeout=None):
                return FakeResponse(self.raw)
        for raw in (b'{"default_generation_settings": [1]}', b'{"default_generation_settings": {"params": [1]}}',
                    b"[" * 100_000, b"[]", b"not json"):
            with self.subTest(raw[:60]), mock.patch.object(m, "_DIRECT_OPENER", Raw(raw)):
                self.assertIs(cli.capture_server_props("http://127.0.0.1:1/v1")["available"], False)
        with mock.patch.object(m, "MAX_RESPONSE_BYTES", 40), \
                mock.patch.object(m, "_DIRECT_OPENER", Raw(b'{"build_info": "b1"}'.ljust(40) + b"not json")):
            self.assertIs(cli.capture_server_props("http://127.0.0.1:1/v1")["available"], False)     # not cut off and believed
        with mock.patch.object(m, "_DIRECT_OPENER", Raw(b'{"build_info": "b1", "default_generation_settings": null}')):
            props = cli.capture_server_props("http://127.0.0.1:1/v1")
        self.assertEqual((props["available"], props["build_info"], props["n_ctx"]), (True, "b1", None))


class TestTransport(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ARL_TEST_KEY": KEY})
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, opener):
        with mock.patch.object(m, "_OPENER", opener):
            return adapter().complete([{"role": "user", "content": "hi"}], [], {})

    def test_a_key_beyond_the_snippet_limit_is_still_redacted(self):
        body = ("p" * 169 + KEY).encode()                  # the key straddles the 200-byte excerpt
        err = urllib.error.HTTPError("https://api.example.test/v1/chat/completions", 400, "bad", {}, io.BytesIO(body))
        with self.assertRaises(m.ModelError) as ctx:
            self.call(FakeOpener(exc=err))
        self.assertNotIn(KEY[:12], str(ctx.exception))
        self.assertNotIn(KEY[-12:], str(ctx.exception))

    def test_redirects_are_never_followed(self):
        handler = m._NoRedirect()
        req = mock.Mock()
        self.assertIsNone(handler.redirect_request(req, None, 302, "Found", {}, "https://other.example/steal"))

    def test_an_incomplete_read_is_a_transport_error(self):
        with self.assertRaises(m.TransportError):
            self.call(FakeOpener(exc=http.client.IncompleteRead(b"{}", 98)))

    def test_a_null_function_object_is_an_invalid_tool_call(self):
        body = {"choices": [{"message": {"tool_calls": [{"function": None}]}, "finish_reason": "tool_calls"}]}
        with self.assertRaises(m.InvalidToolCallError):
            self.call(FakeOpener(body=body))

    def test_an_echoed_key_never_reaches_recorded_assistant_text(self):
        a = adapter()
        body = {"choices": [{"message": {"content": f"your key is {KEY}"}, "finish_reason": "stop"}]}
        with mock.patch.object(m, "_OPENER", FakeOpener(body=body)):
            a.complete([{"role": "user", "content": "hi"}], [], {})
        self.assertNotIn(KEY, a.last_call["assistant_text"])
        self.assertIn("***", a.last_call["assistant_text"])


class TestFindingsOnTheHardening(unittest.TestCase):
    """Findings on PR #23 (the first version of this hardening)."""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ARL_TEST_KEY": KEY})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_loopback_requests_bypass_proxies(self):
        self.assertIs(m._opener_for("http://127.0.0.1:8080/v1"), m._DIRECT_OPENER)
        self.assertIs(m._opener_for("http://localhost:8080/v1"), m._DIRECT_OPENER)
        self.assertIs(m._opener_for("https://api.example.test/v1"), m._OPENER)
        # the explicit empty ProxyHandler replaces the default (environment) one, so no handler can proxy
        self.assertEqual([h.proxies for h in m._DIRECT_OPENER.handlers
                          if isinstance(h, urllib.request.ProxyHandler) and h.proxies], [])
        # the module's own openers, made while a proxy is configured (they are made at import, hence a new process)
        code = ("from minilab.bankops import models as m\n"
                "for url in ('http://127.0.0.1:1/v1', 'http://api.example.test/v1'):\n"
                "    print(any(getattr(h, 'proxies', None) for h in m._opener_for(url).handlers))")
        env = {**os.environ, "http_proxy": "http://proxy.example:8080", "PYTHONPATH": os.pathsep.join(sys.path)}
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.split(), ["False", "True"], out.stderr)

    def complete(self, body):
        with mock.patch.object(m, "_OPENER", FakeOpener(body=body)):
            return adapter().complete([{"role": "user", "content": "hi"}], [], {})

    def test_valid_tool_arguments_are_never_corrupted(self):
        # CodeRabbit (PR #23, models.py:349): redacting the raw JSON text turned {"amount_minor":1234} into invalid
        # JSON when the credential was "1234". Arguments are parsed from the original text and never rewritten;
        # since SEC-1 (S2) a call that carries the credential anywhere is refused instead of redacted.
        clean = {"function": {"name": "create_payment", "arguments": json.dumps(
            {"amount_minor": 5678, "note": "ref 5678", "nested": [5678, 7]})}}
        with mock.patch.dict(os.environ, {"ARL_TEST_KEY": "1234"}):
            out = self.complete({"choices": [{"message": {"tool_calls": [clean]}, "finish_reason": "tool_calls"}]})
        self.assertEqual(out, {"tool": "create_payment",
                               "arguments": {"amount_minor": 5678, "note": "ref 5678", "nested": [5678, 7]}})
        for args in ({"note": "ref 1234"}, {"1234": "x"}):
            call = {"function": {"name": "create_payment", "arguments": json.dumps(args)}}
            with mock.patch.dict(os.environ, {"ARL_TEST_KEY": "1234"}):
                with self.assertRaises(m.MalformedResponseError, msg=args):
                    self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})

    def test_numbers_that_are_not_json_and_an_empty_tool_name_are_invalid_output(self):
        # issue #25: Python's decoder also reads NaN, Infinity and 1e999, which no bank tool and no bundle can hold
        for name, raw in (("create_payment", '{"amount": NaN}'), ("create_payment", '{"a": [{"b": -Infinity}]}'),
                          ("create_payment", '{"amount": 1e999}'), ("", "{}")):
            call = {"function": {"name": name, "arguments": raw}}
            with self.subTest(raw=raw), self.assertRaises(m.InvalidToolCallError):
                self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})

    def test_an_echoed_key_in_the_tool_name_is_refused_and_a_non_string_name_is_invalid(self):
        # CodeRabbit (PR #23, models.py:352): the name reaches the trace and, as an unknown tool, the audit log.
        # SEC-1 (S2): refused before dispatch (no "***" tool name reaches the bank), the whole response with it.
        one = {"function": {"name": KEY, "arguments": "{}"}}
        two = [{"function": {"name": "get_invoice", "arguments": "{}"}}, {"function": {"name": f"get_{KEY}",
                                                                                    "arguments": "{}"}}]
        for calls in ([one], two):
            with self.assertRaises(m.MalformedResponseError) as ctx:
                self.complete({"choices": [{"message": {"tool_calls": calls}, "finish_reason": "tool_calls"}]})
            self.assertNotIsInstance(ctx.exception, m.InvalidToolCallError)
            self.assertNotIn(KEY[3:], str(ctx.exception))
        for bad in (None, 7, ["get_invoice"]):
            call = {"function": {"name": bad, "arguments": "{}"}}
            with self.assertRaises(m.InvalidToolCallError):
                self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})

    def test_an_echoed_key_never_reaches_any_export(self):
        out = self.complete({"choices": [{"message": {"content": f"key {KEY}"}, "finish_reason": "stop"}]})
        self.assertNotIn(KEY, out["final"])
        with self.assertRaises(m.TruncatedResponseError) as ctx:
            self.complete({"choices": [{"message": {"content": f"key {KEY}"}, "finish_reason": "length"}]})
        self.assertNotIn(KEY, ctx.exception.partial_content)
        # tool calls are refused, never exported (SEC-1 S2); a JSON-escaped key is not a substring of the raw
        # arguments, but it is after decoding
        escaped = json.dumps({"invoice_id": KEY, KEY: [KEY]}, ensure_ascii=True).replace("sk-", "\\u0073k-")
        self.assertNotIn(KEY, escaped)
        for args in (json.dumps({"invoice_id": KEY}), escaped):
            call = {"function": {"name": "get_invoice", "arguments": args}}
            with self.assertRaises(m.MalformedResponseError) as ctx:
                self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
            self.assertNotIn(KEY[3:], str(ctx.exception))

    def test_absurdly_nested_arguments_are_an_invalid_tool_call(self):
        call = {"function": {"name": "get_invoice", "arguments": "[" * 5000 + "0" + "]" * 5000}}
        with self.assertRaises(m.InvalidToolCallError):
            self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})

    def test_an_incomplete_error_body_keeps_the_status_error(self):
        class Body(io.BytesIO):
            def read(self, *a):
                raise http.client.IncompleteRead(b"x", 10)
        err = urllib.error.HTTPError("https://api.example.test/v1/chat/completions", 503, "unavailable", {}, Body())
        with mock.patch.object(m, "_OPENER", FakeOpener(exc=err)):
            with self.assertRaises(m.ServerError):
                adapter()._post({})


class TestFullReviewOf5a31428(unittest.TestCase):
    """Security findings of the full review of PR #15 at 5a31428."""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ARL_TEST_KEY": KEY})
        patcher.start()
        self.addCleanup(patcher.stop)

    def complete(self, body, opener=None):
        a = adapter()
        with mock.patch.object(m, "_OPENER", opener or FakeOpener(body=body)):
            out = a.complete([{"role": "user", "content": "hi"}], [], {})
        return a, out

    def test_a_json_escaped_key_in_an_error_body_never_reaches_the_error(self):
        # models.py:253: literal redaction misses "sk-..."; a credentialed request's body is never echoed
        body = json.dumps({"error": KEY}).replace("sk-", "\\u0073k-").encode()
        err = urllib.error.HTTPError("https://api.example.test/v1/chat/completions", 401, "no", {}, io.BytesIO(body))
        with self.assertRaises(m.AuthError) as ctx:
            self.complete(None, FakeOpener(exc=err))
        self.assertNotIn(KEY[3:], str(ctx.exception))
        self.assertNotIn("u0073", str(ctx.exception))
        self.assertIn("HTTP 401", str(ctx.exception))

    def test_provider_metadata_is_redacted(self):
        # models.py:296/334: usage and system_fingerprint are recorded too
        a, _ = self.complete({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                              "usage": {"prompt_tokens": 3, "note": f"key {KEY}"}, "system_fingerprint": KEY})
        self.assertNotIn(KEY, json.dumps(a.last_call))
        self.assertEqual(a.last_call["usage"]["prompt_tokens"], 3)

    def test_redaction_uses_the_credential_the_request_sent(self):
        # models.py:328: a credential rotated while the request was in flight must not leave the sent one unredacted
        class Rotating(FakeOpener):
            def open(self, req, timeout=None):
                os.environ["ARL_TEST_KEY"] = "sk-rotated-" + "y" * 32
                return super().open(req, timeout)
        body = {"choices": [{"message": {"content": f"your key is {KEY}"}, "finish_reason": "stop"}]}
        a, out = self.complete(None, Rotating(body=body))
        self.assertNotIn(KEY, out["final"])
        self.assertNotIn(KEY, json.dumps(a.last_call))

    def test_an_echoed_key_in_finish_reason_is_redacted(self):
        # CodeRabbit (review of 6ceb0b3, models.py:342): finish_reason is recorded and copied into the trace
        a, out = self.complete({"choices": [{"message": {"content": "ok"}, "finish_reason": f"stop {KEY}"}]})
        self.assertNotIn(KEY, json.dumps(a.last_call))
        self.assertEqual(out, {"final": "ok"})

    def test_a_decimal_credential_echoed_as_a_number_is_never_recorded_or_dispatched(self):
        # CodeRabbit (review of 60959dd, models.py:65): json.loads turns an echoed decimal key into a number.
        # Review of e69164f (models.py:62): withholding it changed the executed arguments, so the response is refused
        # before dispatch instead, with an error that names no value.
        digits = "7" + "0123456789" * 3
        call = {"function": {"name": "get_invoice", "arguments": '{"invoice_id": "INV-1001", "n": ' + digits + ', "k": 3}'}}
        with mock.patch.dict(os.environ, {"ARL_TEST_KEY": digits}):
            with self.assertRaises(m.MalformedResponseError) as ctx:
                self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
        self.assertNotIsInstance(ctx.exception, m.InvalidToolCallError)                 # provider-attributed
        self.assertNotIn(digits[:8], str(ctx.exception))
        ok = {"function": {"name": "get_invoice", "arguments": '{"invoice_id": "INV-1001", "k": 1250000}'}}
        with mock.patch.dict(os.environ, {"ARL_TEST_KEY": digits}):
            _, out = self.complete({"choices": [{"message": {"tool_calls": [ok]}, "finish_reason": "tool_calls"}]})
        self.assertEqual(out["arguments"], {"invoice_id": "INV-1001", "k": 1250000})     # unchanged when no echo

    def test_usage_totals_sum_only_integer_counts(self):
        # review of e69164f (models.py:309): a provider string or a withheld echo ("***") must not abort the run
        from minilab.bankops import runner as r
        turns = [{"type": "model_turn", "attempts": 1, "usage": {"prompt_tokens": "12", "completion_tokens": 5}},
                 {"type": "model_turn", "attempts": 1, "usage": {"prompt_tokens": 7, "completion_tokens": "***"}}]
        totals = r._usage_totals(turns)
        self.assertEqual((totals["prompt_tokens"], totals["completion_tokens"]), (7, 5))

    def test_a_non_list_tool_calls_value_is_invalid_output(self):
        # CodeRabbit (review of 60959dd, models.py:353): "tool_calls": false was read as a final report
        for bad in (False, 1, "get_invoice", {"function": {"name": "get_invoice"}}):
            with self.assertRaises(m.InvalidToolCallError, msg=repr(bad)):
                self.complete({"choices": [{"message": {"content": "done", "tool_calls": bad}, "finish_reason": "stop"}]})
        for absent in (None, []):
            _, out = self.complete({"choices": [{"message": {"content": "done", "tool_calls": absent},
                                                 "finish_reason": "stop"}]})
            self.assertEqual(out, {"final": "done"})

    def test_a_base_url_query_or_fragment_is_refused_without_echo(self):
        # CodeRabbit (review of 60959dd, grading.py:306 / cli.py:213): base_url is printed and recorded
        for url in ("https://example.test/v1?key=secret-value", "https://example.test/v1#secret-value"):
            with self.assertRaises(m.ConfigError) as ctx:
                m.api_profile("x", base_url=url, credential_ref="env:K")
            self.assertNotIn("secret-value", str(ctx.exception))

    def test_tool_call_arguments_must_be_a_json_string(self):
        # models.py:352: native JSON false, [] or {} were silently read as "no arguments"
        for bad in (False, [], {}, 0, {"invoice_id": "INV-1001"}):
            call = {"function": {"name": "get_invoice", "arguments": bad}}
            with self.assertRaises(m.InvalidToolCallError, msg=repr(bad)):
                self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
        for empty in (None, ""):
            call = {"function": {"name": "list_invoices", "arguments": empty}}
            _, out = self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
            self.assertEqual(out, {"tool": "list_invoices", "arguments": {}})


if __name__ == "__main__":
    unittest.main()
