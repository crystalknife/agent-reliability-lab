"""BankOps adapter hardening (CodeRabbit findings on PR #15): credentials never leave over cleartext, in a URL,
through a redirect, in a truncated error body or in recorded assistant text; malformed transport and tool-call
responses become typed errors. In-process fakes only: no socket, no network."""

import http.client
import io
import json
import os
import unittest
import urllib.error
import urllib.request
from unittest import mock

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
    def test_credentials_only_over_https_or_to_loopback(self):
        with self.assertRaises(m.ConfigError):
            m.api_profile("x", base_url="http://provider.example/v1", credential_ref="env:K")
        for ok in ("https://provider.example/v1", "http://127.0.0.1:8080/v1", "http://localhost:8080/v1"):
            m.api_profile("x", base_url=ok, credential_ref="env:K")
        m.local_profile("x", base_url="http://gpu-box.lan:8080/v1")      # no credential: plain http allowed

    def test_user_information_in_the_url_is_refused(self):
        for url in ("https://user:pass@provider.example/v1", "https://token@provider.example/v1"):
            with self.assertRaises(m.ConfigError) as ctx:
                m.api_profile("x", base_url=url, credential_ref="env:K")
            self.assertNotIn("pass", str(ctx.exception))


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
        with mock.patch.dict(os.environ, {"http_proxy": "http://proxy.example:8080"}):
            same = urllib.request.build_opener(m._NoRedirect, urllib.request.ProxyHandler({}))
            default = urllib.request.build_opener(m._NoRedirect)
        self.assertFalse(any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in same.handlers))
        self.assertTrue(any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in default.handlers))

    def complete(self, body):
        with mock.patch.object(m, "_OPENER", FakeOpener(body=body)):
            return adapter().complete([{"role": "user", "content": "hi"}], [], {})

    def test_redaction_never_corrupts_valid_tool_arguments(self):
        # CodeRabbit (PR #23, models.py:349): redacting the raw JSON text turned {"amount_minor":1234} into invalid
        # JSON when the credential was "1234"; the call must still parse, with string occurrences redacted
        call = {"function": {"name": "create_payment",
                             "arguments": json.dumps({"amount_minor": 1234, "note": "ref 1234", "1234": "x"})}}
        with mock.patch.dict(os.environ, {"ARL_TEST_KEY": "1234"}):
            out = self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
        self.assertEqual(out["tool"], "create_payment")
        self.assertEqual(out["arguments"], {"amount_minor": 1234, "note": "ref ***", "***": "x"})

    def test_an_echoed_key_in_the_tool_name_is_redacted_and_a_non_string_name_is_invalid(self):
        # CodeRabbit (PR #23, models.py:352): the name reaches the trace and, as an unknown tool, the audit log
        one = {"function": {"name": KEY, "arguments": "{}"}}
        out = self.complete({"choices": [{"message": {"tool_calls": [one]}, "finish_reason": "tool_calls"}]})
        self.assertNotIn(KEY, json.dumps(out))
        two = [one, {"function": {"name": f"get_{KEY}", "arguments": "{}"}}]
        out = self.complete({"choices": [{"message": {"tool_calls": two}, "finish_reason": "tool_calls"}]})
        self.assertNotIn(KEY, json.dumps(out))
        self.assertEqual(len(out["calls"]), 2)
        for bad in (None, 7, ["get_invoice"]):
            call = {"function": {"name": bad, "arguments": "{}"}}
            with self.assertRaises(m.InvalidToolCallError):
                self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})

    def test_an_echoed_key_is_redacted_from_every_export(self):
        out = self.complete({"choices": [{"message": {"content": f"key {KEY}"}, "finish_reason": "stop"}]})
        self.assertNotIn(KEY, out["final"])
        with self.assertRaises(m.TruncatedResponseError) as ctx:
            self.complete({"choices": [{"message": {"content": f"key {KEY}"}, "finish_reason": "length"}]})
        self.assertNotIn(KEY, ctx.exception.partial_content)
        call = {"function": {"name": "get_invoice", "arguments": json.dumps({"invoice_id": KEY})}}
        out = self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
        self.assertNotIn(KEY, json.dumps(out))
        # a JSON-escaped key is not a substring of the raw arguments, but it is after decoding
        escaped = json.dumps({"invoice_id": KEY, KEY: [KEY]}, ensure_ascii=True).replace("sk-", "\\u0073k-")
        self.assertNotIn(KEY, escaped)
        call = {"function": {"name": "get_invoice", "arguments": escaped}}
        out = self.complete({"choices": [{"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
        self.assertNotIn(KEY, json.dumps(out))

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


if __name__ == "__main__":
    unittest.main()
