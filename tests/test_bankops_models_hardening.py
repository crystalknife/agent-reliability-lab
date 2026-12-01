"""BankOps adapter hardening (CodeRabbit findings on PR #15): credentials never leave over cleartext, in a URL,
through a redirect, in a truncated error body or in recorded assistant text; malformed transport and tool-call
responses become typed errors. In-process fakes only: no socket, no network."""

import http.client
import io
import json
import os
import unittest
import urllib.error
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


if __name__ == "__main__":
    unittest.main()
