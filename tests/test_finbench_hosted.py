"""FinRel hosted (paid) model runs, tested against a fake provider on loopback: no network and no key.

The fake provider answers in the OpenAI chat-completions or Anthropic Messages wire format. Behind it, the scripted
reference policy decides each action from the conversation the request carries, so a whole run goes through the
hosted adapters, the spending cap, the transcripts and the bundle checks exactly as a paid run would."""

import contextlib
import gzip
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from minilab.bankops import models as m
from minilab.finbench import __main__ as cli
from minilab.finbench import hosted as H
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import submit as SUB
from minilab.finbench import verify as V

KEY_ENV = "FINBENCH_HOSTED_TEST_KEY"
SENTINEL = "sk-test-SENTINEL-0123456789"
OBS = "observation: "
SIGNATURE = "sig-from-fake-provider"


class FakeProvider:
    """A loopback provider. `wire` is "openai" or "anthropic". Each POST is turned back into the runner's history and
    answered by a reference policy, unless a scripted step is queued (("status", code), ("json", obj), or ("drop",):
    close the connection without answering)."""

    def __init__(self, wire: str, policy: str = "careful"):
        self.wire, self.policy = wire, policy
        self.agent = reference.ReferenceAgent(policy)
        self.requests, self.steps, self.replay_problems = [], [], []
        self.lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):  # noqa: N802
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = json.loads(raw or b"{}")
                with outer.lock:
                    outer.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                                            "json": body})
                    step = outer.steps.pop(0) if outer.steps else None
                    if step is not None and step[0] == "drop":
                        self.close_connection = True
                        return
                    if step is None:
                        code, payload = 200, outer.answer(body)
                    elif step[0] == "status":
                        code, payload = step[1], {"error": {"message": "scripted"}}
                    else:
                        code, payload = 200, step[1]
                data = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.tls_url = f"https://127.0.0.1:{self.httpd.server_address[1]}/v1"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)

    # -- the runner's history, rebuilt from the wire format --
    def history(self, body):
        out = []
        if self.wire == "openai":
            for msg in body["messages"]:
                if msg["role"] == "assistant" and msg.get("tool_calls"):
                    for c in msg["tool_calls"]:
                        out.append({"role": "assistant", "content": {"tool": c["function"]["name"],
                                                                     "arguments": json.loads(c["function"]["arguments"])}})
                elif msg["role"] == "tool":
                    out.append({"role": "user", "content": OBS + msg["content"]})
                else:
                    out.append({"role": msg["role"], "content": msg["content"]})
            return out
        out.append({"role": "system", "content": body["system"][0]["text"]})
        for msg in body["messages"]:
            content = msg["content"]
            if isinstance(content, str):
                out.append({"role": msg["role"], "content": content})
                continue
            if msg["role"] == "assistant":
                kinds = [b["type"] for b in content]
                if "thinking" not in kinds or not any(b.get("signature") == SIGNATURE for b in content):
                    self.replay_problems.append("assistant turn without its thinking block")
                for b in content:
                    if b["type"] == "tool_use":
                        out.append({"role": "assistant", "content": {"tool": b["name"], "arguments": b["input"]}})
            else:
                for b in content:
                    if b["type"] == "tool_result":
                        out.append({"role": "user", "content": OBS + b["content"]})
                    elif b["type"] == "text":
                        out.append({"role": "user", "content": b["text"]})
        return out

    def answer(self, body):
        history = self.history(body)
        action = self.agent(history, [], {})
        calls = action["calls"] if "calls" in action else ([action] if "tool" in action else [])
        if self.wire == "openai":
            message = {"role": "assistant", "content": None if calls else action.get("final", "")}
            if calls:
                message["tool_calls"] = [{"id": f"x{i}", "type": "function", "function": {
                    "name": c["tool"], "arguments": json.dumps(c.get("arguments") or {})}} for i, c in enumerate(calls)]
            return {"model": body["model"], "provider": "FakeCloud",
                    "choices": [{"message": message, "finish_reason": "tool_calls" if calls else "stop"}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 50, "total_tokens": 1050,
                              "prompt_tokens_details": {"cached_tokens": 400}}}
        content = [{"type": "thinking", "thinking": "", "signature": SIGNATURE}]
        content += [{"type": "tool_use", "id": f"toolu_{len(self.requests)}_{i}", "name": c["tool"],
                     "input": c.get("arguments") or {}} for i, c in enumerate(calls)]
        if not calls:
            content.append({"type": "text", "text": action.get("final", "")})
        return {"id": "msg_x", "type": "message", "role": "assistant", "model": body["model"], "content": content,
                "stop_reason": "tool_use" if calls else "end_turn",
                "usage": {"input_tokens": 600, "cache_read_input_tokens": 400, "cache_creation_input_tokens": 0,
                          "output_tokens": 50}}


def profile_dict(wire: str, url: str, **kw):
    d = {"id": f"fake-{wire}", "provider": "anthropic" if wire == "anthropic" else "openrouter",
         "model_id": "fake-model", "base_url": url, "credential_ref": f"env:{KEY_ENV}",
         "prices": {"input": 2.0, "output": 10.0, "cached_input": 0.2, "checked": "2026-12-12", "source": "test"},
         "max_output_tokens": 1000, "timeout_s": 10, "max_retries": 0}
    if wire == "openai":
        d["extra_body"] = {"provider": {"allow_fallbacks": False}, "usage": {"include": True}}
    else:
        d["effort"] = "high"
    d.update(kw)
    return d


class _TlsTerminatedLoopback:
    """Test seam (as in test_bankops_models): a credential is sent only over https; this stands in for the TLS hop."""

    def open(self, req, timeout=None):
        req.full_url = req.full_url.replace("https://127.0.0.1:", "http://127.0.0.1:", 1)
        return m._DIRECT_OPENER.open(req, timeout=timeout)


class HostedCase(unittest.TestCase):
    wire = "openai"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.srv = FakeProvider(self.wire)
        patcher = mock.patch.object(m, "_opener_for", lambda url: _TlsTerminatedLoopback())
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ[KEY_ENV] = SENTINEL
        self.profile = H.parse_profile(profile_dict(self.wire, self.srv.tls_url))
        self.spec = S.load_spec("finrel-0.2-dev")

    def tearDown(self):
        self.srv.close()
        os.environ.pop(KEY_ENV, None)
        self.tmp.cleanup()

    def agent(self, budget=100.0, **kw):
        est = H.estimate_run(self.spec, "careful", [1], self.profile)
        return H.HostedAgent(self.profile, budget_usd=budget, approve_paid=True, admission_usd=est["admission_usd"],
                             sleep=lambda s: None, **kw)

    def manifest(self, bundle):
        return json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))

    def ledger_total(self, bundle):
        return H.SpendLedger(bundle / "spend.jsonl", 1e9, "run").committed_usd()


class OpenAICompatibleRun(HostedCase):
    wire = "openai"

    def test_a_hosted_run_completes_verifies_and_reports_as_hosted_pilot_evidence(self):
        agent = self.agent()
        out = R.run(self.spec, "careful", self.root / "runs", agent=agent, seeds=[1])
        self.assertEqual((out.stop_reason, out.summary_written), ("completed", True))
        man = self.manifest(out.run_dir)
        self.assertEqual((man["agent"]["kind"], man["agent"]["hosting"], man["agent"]["provider"]),
                         ("model", "api", "openrouter"))
        self.assertEqual(man["claims_notice"], H.HOSTED_CLAIMS_NOTICE)
        self.assertEqual(man["model_config"]["kind"], "api")
        self.assertNotIn(SENTINEL, (out.run_dir / "manifest.json").read_text(encoding="utf-8"))
        record = V.verify(out.run_dir)
        self.assertEqual(record["verdict"], "verified", record["problems"][:3])
        rec, refused, _ = P.build_record(out.run_dir)
        self.assertEqual(refused, [])
        self.assertEqual((rec["agent"]["hosting"], rec["claims_notice"]), ("api", H.HOSTED_CLAIMS_NOTICE))
        self.assertEqual(rec["workflow"]["oracle_success"]["rate"], 1.0)     # careful behaviour through the API

    def test_every_request_is_metered_and_transcribed_without_the_key(self):
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(), seeds=[1])
        n = len(self.srv.requests)
        # list price: (600 uncached * 2 + 400 cached * 0.2 + 50 * 10) / 1e6 per request
        self.assertAlmostEqual(self.ledger_total(out.run_dir), n * (600 * 2 + 400 * 0.2 + 50 * 10) / 1e6, places=6)
        req = self.srv.requests[0]
        self.assertEqual(req["headers"].get("authorization"), f"Bearer {SENTINEL}")
        self.assertEqual(req["json"]["provider"], {"allow_fallbacks": False})
        self.assertEqual(req["json"]["max_tokens"], 1000)
        lines = []
        for f in sorted((out.run_dir / "transcripts").iterdir()):
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                lines += [json.loads(x) for x in fh]
        self.assertEqual(len(lines), n)
        self.assertTrue(all("response" in x and "request" in x for x in lines))
        for f in out.run_dir.rglob("*"):
            if f.is_file():
                data = gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_bytes()
                self.assertNotIn(SENTINEL.encode(), data, f.name)

    def test_a_budget_stop_sends_nothing_more_and_leaves_the_run_resumable(self):
        per_cell_worst = max(H.estimate_run(self.spec, "careful", [1], self.profile)["admission_usd"].values())
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(budget=per_cell_worst * 1.5), seeds=[1])
        self.assertTrue(out.stop_reason.startswith("stopped:budget"), out.stop_reason)
        self.assertFalse(out.summary_written)
        self.assertFalse((out.run_dir / "summary.json").exists())
        self.assertLess(out.episodes_recorded, out.episodes_planned)
        self.assertLessEqual(self.ledger_total(out.run_dir), per_cell_worst * 1.5 + 1e-9)
        before = self.ledger_total(out.run_dir)
        done = R.resume(out.run_dir, self.agent(budget=100.0))
        self.assertEqual((done.stop_reason, done.summary_written), ("completed", True))
        self.assertGreater(self.ledger_total(out.run_dir), before)        # the resumed run continued the ledger
        self.assertEqual(V.verify(out.run_dir)["verdict"], "verified")
        man = self.manifest(out.run_dir)
        self.assertEqual(man["resumed"][-1]["budget"]["run_usd"], 100.0)

    def test_a_per_request_reservation_beyond_the_budget_is_never_sent(self):
        # no admission estimates: the cell starts, so only the request-level reservation can stop it
        agent = H.HostedAgent(self.profile, budget_usd=1e-6, approve_paid=True, sleep=lambda s: None)
        out = R.run(self.spec, "careful", self.root / "runs", agent=agent, seeds=[1])
        self.assertEqual(out.stop_reason, "stopped:budget:run")
        self.assertEqual(self.srv.requests, [])
        self.assertEqual(out.episodes_recorded, 0)
        self.assertTrue((out.run_dir / "spend.jsonl").is_file())     # created before any request could be sent

    def test_a_pilot_ledger_caps_several_runs_together(self):
        pilot = self.root / "pilot" / "spend.jsonl"
        first = R.run(self.spec, "careful", self.root / "runs", seeds=[1],
                      agent=self.agent(pilot_ledger=pilot, pilot_budget_usd=100.0))
        self.assertEqual(first.stop_reason, "completed")
        spent = H.SpendLedger(pilot, 1e9, "pilot").committed_usd()
        second = R.run(self.spec, "careful", self.root / "runs", seeds=[1],
                       agent=self.agent(pilot_ledger=pilot, pilot_budget_usd=spent + 1e-6))
        self.assertEqual(second.stop_reason, "stopped:budget:pilot")

    def test_failed_attempts_are_charged_by_what_is_known(self):
        adapter_fn = None
        agent = self.agent()
        run_dir = self.root / "manual"
        run_dir.mkdir()
        agent.open_run(run_dir)
        agent.begin_cell(0)
        adapter_fn = agent.model_fn()
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
        self.srv.steps = [("status", 400)]
        with self.assertRaises(m.RequestRejectedError):
            adapter_fn(msgs, reference_tools(), {"max_tokens": 1000})
        self.assertEqual(self.ledger_total(run_dir), 0.0)                  # a 4xx is not billed
        self.srv.steps = [("status", 503)]
        with self.assertRaises(m.ServerError):
            adapter_fn(msgs, reference_tools(), {"max_tokens": 1000})
        self.assertGreater(self.ledger_total(run_dir), 0.0)                # unknown billing stays at the reservation

    def test_a_refusal_that_can_be_about_one_prompt_does_not_stop_the_run(self):
        """OpenRouter answers 403 also when its moderation flags a prompt: a run that stopped there could never end."""
        self.srv.steps = [("status", 403)]
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(), seeds=[1])
        self.assertEqual(out.stop_reason, "completed")
        episodes, _ = R.read_persisted(out.run_dir / "episodes.jsonl")
        self.assertEqual(sum(R._attribution(x) == "provider" for x in episodes), 1)

    def test_submit_refuses_to_re_execute_a_hosted_run(self):
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(), seeds=[1])
        with self.assertRaisesRegex(SUB.SubmissionRefused, "cannot be re-executed"):
            SUB.reexecute(out.run_dir, self.spec, 1)


def reference_tools():
    from minilab.bankops import runner as r
    return r.agent_tools("0.4")


class AnthropicRun(HostedCase):
    wire = "anthropic"

    def test_a_claude_run_replays_thinking_verbatim_and_verifies(self):
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(), seeds=[1])
        self.assertEqual(out.stop_reason, "completed")
        self.assertEqual(self.srv.replay_problems, [])
        self.assertEqual(V.verify(out.run_dir)["verdict"], "verified")
        req = self.srv.requests[-1]
        self.assertEqual(req["path"], "/v1/messages")
        self.assertEqual(req["headers"].get("x-api-key"), SENTINEL)
        self.assertEqual(req["headers"].get("anthropic-version"), H.ANTHROPIC_VERSION)
        self.assertNotIn("authorization", req["headers"])
        body = req["json"]
        self.assertNotIn("temperature", body)
        self.assertEqual(body["tool_choice"], {"type": "auto"})
        self.assertEqual(body["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("fallbacks", body)
        roles = [x["role"] for x in body["messages"]]
        self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])), roles)      # strictly alternating
        # cost: 600 uncached * 2 + 400 cache reads * 0.2 + 50 * 10, per request
        n = len(self.srv.requests)
        self.assertAlmostEqual(self.ledger_total(out.run_dir), n * (600 * 2 + 400 * 0.2 + 50 * 10) / 1e6, places=6)
        ep = json.loads((out.run_dir / "episodes.jsonl").read_text(encoding="utf-8").splitlines()[0])
        usage = ep["execution"]["usage"] if "usage" in ep["execution"] else None
        self.assertTrue(usage is None or usage["prompt_tokens"] > 0)

    def adapter(self):
        return H.AnthropicAdapter(self.profile, meter=H.Meter([H.SpendLedger(self.root / "l.jsonl", 10, "run")],
                                                              None, {}), transcript=None)

    def test_a_key_without_permission_stops_the_run_at_once(self):
        self.srv.steps = [("status", 403)]
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(), seeds=[1])
        self.assertEqual((out.stop_reason, out.episodes_recorded, len(self.srv.requests)),
                         ("stopped:provider_errors", 0, 1))
        self.assertEqual(self.ledger_total(out.run_dir), 0.0)

    def test_refusal_is_a_provider_error_and_max_tokens_is_a_truncation(self):
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
        self.srv.steps = [("json", {"content": [], "stop_reason": "refusal", "stop_details": {"category": "cyber"},
                                    "usage": {"input_tokens": 10, "output_tokens": 0}})]
        a = self.adapter()
        with self.assertRaises(H.RefusalError) as cm:
            a.complete(msgs, reference_tools(), {"max_tokens": 1000})
        self.assertEqual((cm.exception.origin, a.last_call["refusal_category"]), ("provider", "cyber"))
        self.srv.steps = [("json", {"content": [{"type": "text", "text": "partial"}], "stop_reason": "max_tokens",
                                    "usage": {"input_tokens": 10, "output_tokens": 1000}})]
        with self.assertRaises(m.TruncatedResponseError):
            self.adapter().complete(msgs, reference_tools(), {"max_tokens": 1000})

    def test_a_history_that_no_longer_matches_is_rebuilt_without_thinking(self):
        a = self.adapter()
        a._responses.append(([{"type": "thinking", "thinking": "", "signature": "s"},
                              {"type": "tool_use", "id": "toolu_1", "name": "get_invoice", "input": {"id": "A"}}],
                             [{"tool": "get_invoice", "arguments": {"id": "A"}}]))
        hist = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
                {"role": "assistant", "content": {"tool": "get_invoice", "arguments": {"id": "B"}}},
                {"role": "user", "content": OBS + "{}"}]
        system, msgs = a._api_messages(hist)
        self.assertEqual(system, "s")
        self.assertEqual([b["type"] for b in msgs[1]["content"]], ["tool_use"])
        self.assertEqual(msgs[2]["content"][0]["tool_use_id"], msgs[1]["content"][0]["id"])


class Profiles(unittest.TestCase):
    def base(self, **kw):
        return profile_dict("openai", "https://example.invalid/v1", **kw)

    def refused(self, d, pattern):
        with self.assertRaisesRegex(H.HostedConfigError, pattern):
            H.parse_profile(d)

    def test_prices_are_required_with_their_date_and_source(self):
        d = self.base()
        del d["prices"]
        self.refused(d, "prices are required")
        self.refused(self.base(prices={"input": 1, "output": 1, "checked": "today", "source": "x"}), "checked")
        self.refused(self.base(prices={"input": 0, "output": 1, "checked": "2026-12-12", "source": "x"}), "positive")

    def test_model_fallbacks_and_credentials_are_refused(self):
        self.refused(self.base(extra_body={"models": ["a", "b"]}), "may not set models")
        self.refused(self.base(extra_body={"provider": {"allow_fallbacks": True}}), "allow_fallbacks")
        self.refused(self.base(extra_body={"api_key": "x"}), "looks like a credential")
        self.refused(self.base(extra_body={"x": "sk-abc"}), "looks like a credential")
        self.refused(self.base(credential_ref="sk-pasted"), "credential_ref")

    def test_anthropic_options_follow_its_api(self):
        a = profile_dict("anthropic", "https://example.invalid/v1")
        self.refused(dict(a, temperature=0.0), "rejects temperature")
        self.refused({k: v for k, v in a.items() if k != "effort"}, "effort is required")
        self.refused(dict(a, seed=1), "seed")
        self.refused(dict(a, effort="extreme"), "effort")
        self.assertEqual(H.parse_profile(dict(a, effort="high")).effort, "high")

    def test_an_http_url_with_a_credential_is_refused(self):
        self.refused(self.base(base_url="http://example.invalid/v1"), "https")

    def test_the_example_profiles_file_parses(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "operations" / "hosted-profiles.example.json"
        profiles = H.load_profiles(path)
        self.assertGreaterEqual(len(profiles), 3)
        self.assertTrue(all(p.prices.checked for p in profiles.values()))


class Ledger(unittest.TestCase):
    def test_open_reservations_count_and_torn_lines_do_not(self):
        with tempfile.TemporaryDirectory() as d:
            led = H.SpendLedger(Path(d) / "s.jsonl", 1.0, "run")
            led.reserve(0.6, "a", {})
            with self.assertRaises(H.BudgetExhausted):
                led.reserve(0.5, "b", {})                       # 0.6 open + 0.5 > 1.0: refused, nothing written
            led.settle("a", 0.1, {})
            led.reserve(0.5, "b", {})
            self.assertAlmostEqual(led.committed_usd(), 0.6)
            with open(led.path, "a", encoding="utf-8") as fh:
                fh.write('{"op": "reserve", "id": "c", "usd": 5')     # torn: no newline
            self.assertAlmostEqual(led.committed_usd(), 0.6)

    def test_the_budget_must_be_positive(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in (0, -1, float("inf"), float("nan")):
                with self.assertRaises(H.HostedConfigError):
                    H.SpendLedger(Path(d) / "s.jsonl", bad, "run")

    def test_usage_normalisation_charges_hidden_reasoning_as_output(self):
        norm = H.normalise_usage("openai", {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 150})
        self.assertEqual(norm["completion_tokens"], 50)
        norm = H.normalise_usage("anthropic", {"input_tokens": 5, "cache_read_input_tokens": 7,
                                               "cache_creation_input_tokens": 3, "output_tokens": 2})
        self.assertEqual((norm["prompt_tokens"], norm["cached_tokens"], norm["cache_write_tokens"]), (15, 7, 3))


class Cli(HostedCase):
    wire = "openai"

    def main(self, *args):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def profiles_file(self):
        p = self.root / "profiles.json"
        p.write_text(json.dumps({"schema": H.PROFILES_SCHEMA, "profiles": [profile_dict("openai", self.srv.tls_url)]}),
                     encoding="utf-8")
        return str(p)

    def runs(self):
        return list((self.root / "runs").glob("*/manifest.json")) if (self.root / "runs").exists() else []

    def test_a_dry_run_sends_and_writes_nothing_and_needs_no_key(self):
        os.environ.pop(KEY_ENV, None)
        code, out, err = self.main("run", "--spec", "finrel-0.2-dev", "--agent", "api:fake-openai", "--seeds", "1",
                                   "--profiles", self.profiles_file(), "--dry-run", "--out", str(self.root / "runs"))
        self.assertEqual(code, 0, err)
        self.assertIn("expected $", out)
        self.assertEqual((self.srv.requests, self.runs()), ([], []))

    def test_a_paid_run_needs_approval_a_budget_and_the_key_before_anything_is_written(self):
        base = ["run", "--spec", "finrel-0.2-dev", "--agent", "api:fake-openai", "--seeds", "1", "--profiles",
                self.profiles_file(), "--out", str(self.root / "runs")]
        self.assertEqual(self.main(*base, "--budget-usd", "5")[0], 2)                  # no --approve-paid-run
        self.assertEqual(self.main(*base, "--approve-paid-run")[0], 2)                 # no --budget-usd
        os.environ.pop(KEY_ENV, None)
        code, _, err = self.main(*base, "--budget-usd", "5", "--approve-paid-run")
        self.assertEqual(code, 2)
        self.assertIn(KEY_ENV, err)
        self.assertEqual((self.srv.requests, self.runs()), ([], []))
        self.assertEqual(self.main(*base, "--budget-usd", "5", "--approve-paid-run", "--temperature", "1")[0], 2)

    def test_a_paid_run_and_its_resume_through_the_cli(self):
        base = ["run", "--spec", "finrel-0.2-dev", "--agent", "api:fake-openai", "--seeds", "1", "--profiles",
                self.profiles_file(), "--out", str(self.root / "runs"), "--quiet", "--approve-paid-run"]
        code, out, err = self.main(*base, "--budget-usd", "0.02")
        self.assertEqual(code, 1, err)
        self.assertIn("stopped:budget", out)
        bundle = self.runs()[0].parent
        code, out, err = self.main("resume", str(bundle), "--profiles", self.profiles_file(), "--budget-usd", "50",
                                   "--approve-paid-run")
        self.assertEqual(code, 0, err + out)
        self.assertEqual(V.verify(bundle)["verdict"], "verified")

    def test_hosted_options_are_refused_for_other_agents(self):
        code, _, err = self.main("run", "--agent", "reference:careful", "--budget-usd", "5")
        self.assertEqual(code, 2)
        self.assertIn("api:<profile>", err)

    def test_probe_and_profiles(self):
        code, out, _ = self.main("profiles", "--profiles", self.profiles_file())
        self.assertEqual(code, 0)
        self.assertIn("fake-openai", out)
        self.assertEqual(self.main("probe", "fake-openai", "--profiles", self.profiles_file())[0], 2)   # not approved
        self.srv.steps = [("json", {"model": "fake-model", "choices": [{"finish_reason": "tool_calls", "message": {
            "content": None, "tool_calls": [{"id": "1", "type": "function",
                                             "function": {"name": "ping", "arguments": "{\"ok\": true}"}}]}}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 5}})]
        code, out, err = self.main("probe", "fake-openai", "--profiles", self.profiles_file(), "--approve-paid-run",
                                   "--ledger", str(self.root / "probe.jsonl"))
        self.assertEqual(code, 0, err)
        res = json.loads(out)
        self.assertTrue(res["ok"])
        self.assertEqual((res["served_model"], res["served_model_matches"]), ("fake-model", True))
        self.assertAlmostEqual(res["probe_spend_usd"], (50 * 2 + 5 * 10) / 1e6, places=8)


def ledger_entries(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def episodes(bundle):
    return [json.loads(x) for x in (bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


class ReviewFixes(HostedCase):
    """Fixes from the independent review of the first version."""
    wire = "openai"

    def test_the_per_episode_cap_excludes_that_episode_and_the_run_goes_on(self):
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(max_usd_per_episode=0.05), seeds=[1])
        self.assertEqual((out.stop_reason, out.summary_written), ("completed", True))
        self.assertEqual(out.episodes_recorded, out.episodes_planned)
        text = (out.run_dir / "episodes.jsonl").read_text(encoding="utf-8")
        self.assertIn('"budget_stop"', text)                    # some episodes hit the cap and were excluded
        self.assertEqual(V.verify(out.run_dir)["verdict"], "verified")
        stopped = [e for e in episodes(out.run_dir) if e["execution"]["termination"] == "budget_stop"]
        self.assertTrue(stopped)
        # the harness, not the provider, ended them: attributed and counted apart from provider errors
        self.assertEqual({e["execution"]["attribution"] for e in stopped}, {"harness"})
        summary = json.loads((out.run_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["attribution"].get("harness"), len(stopped))
        self.assertNotIn("provider", summary["attribution"])

    def test_a_cache_write_price_left_out_is_charged_above_the_input_price(self):
        prices = H.Prices(input=2.0, output=10.0, checked="2026-12-12", source="t")
        norm = {"prompt_tokens": 1000, "cached_tokens": 0, "cache_write_tokens": 1000, "completion_tokens": 0}
        self.assertAlmostEqual(H.usage_cost_usd(prices, norm), 1000 * 2.0 * 1.25 / 1e6)
        self.assertGreaterEqual(H.worst_case_usd(prices, 3000, 0), (1000 + 500) * 2.0 * 1.25 / 1e6)

    def test_an_answer_from_another_model_is_not_used(self):
        for requested, served, ok in (("gpt-x", "gpt-x", True), ("gpt-x", "gpt-x-2026-01-31", True),
                                      ("gemini-3", "models/gemini-3", True), ("a/b", None, True),
                                      ("a/b:nitro", "a/b", True),
                                      ("gpt-x", "gpt-x-mini", False), ("a/b", "a/c", False), ("m", 3, False)):
            self.assertEqual(H.served_model_matches(requested, served), ok, (requested, served))
        self.assertTrue(H.served_model_matches("a/b", "a/b-v3-0324", ("a/b-v3-0324",)))
        listed = H.parse_profile(profile_dict("openai", "https://example.invalid/v1",
                                              accepted_served_models=["a/b-v3-0324"]))
        self.assertIn("accepted_served_models", listed.behaviour())      # a resume must keep the same list
        agent = self.agent()
        agent.open_run(self.root)
        agent.begin_cell(0)
        fn = agent.model_fn()
        self.srv.steps = [("json", {"model": "some-other-model", "choices": [{"finish_reason": "stop", "message": {
            "content": "hi"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 1}})]
        with self.assertRaises(H.ModelMismatchError):
            fn([{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], reference_tools(), {})
        settled = [e for e in ledger_entries(self.root / "spend.jsonl") if e.get("op") == "settle"]
        self.assertFalse(settled[-1]["served_model_matches"])     # paid for, recorded, and not used

    def test_retries_are_reserved_and_charged_one_by_one(self):
        profile = H.parse_profile(profile_dict("openai", self.srv.tls_url, max_retries=2))
        ledger = H.SpendLedger(self.root / "l.jsonl", 10, "run")
        a = H.make_adapter(profile, meter=H.Meter([ledger], None, {}), transcript=None, sleep=lambda s: None)
        self.srv.steps = [("status", 503), ("status", 429)]
        out = a.complete([{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], reference_tools(), {})
        self.assertIn("tool", out)
        settled = [e for e in ledger_entries(ledger.path) if e.get("op") == "settle"]
        self.assertEqual([e["basis"] for e in settled],
                         ["failed_attempt_at_reservation", "http_4xx_unbilled", "list_price"])

    def test_five_failed_requests_in_a_row_stop_the_run_resumably(self):
        profile = H.parse_profile(profile_dict("openai", self.srv.tls_url))      # max_retries 0
        self.srv.steps = [("status", 503)] * 5
        agent = H.HostedAgent(profile, budget_usd=100, approve_paid=True, sleep=lambda s: None)
        out = R.run(self.spec, "careful", self.root / "runs", agent=agent, seeds=[1])
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:provider_errors", False))
        self.assertEqual(len(self.srv.requests), 5)
        done = R.resume(out.run_dir, H.HostedAgent(profile, budget_usd=100, approve_paid=True, sleep=lambda s: None))
        self.assertEqual((done.stop_reason, done.summary_written), ("completed", True))
        self.assertEqual(V.verify(out.run_dir)["verdict"], "verified")

    def test_a_token_count_in_provider_options_is_not_taken_for_a_credential(self):
        H.parse_profile(profile_dict("openai", "https://example.invalid/v1",
                                     extra_body={"reasoning": {"max_tokens": 2000}}))
        with self.assertRaises(H.HostedConfigError):
            H.parse_profile(profile_dict("openai", "https://example.invalid/v1", extra_body={"auth_token": "x"}))

    def test_the_hosted_path_imports_no_provider_sdk_or_http_library(self):
        import ast
        tree = ast.parse(Path(H.__file__).read_text(encoding="utf-8"))
        names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        names += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and not n.level]
        banned = ("openai", "anthropic", "google", "httpx", "requests", "aiohttp", "langchain", "urllib", "http")
        self.assertEqual([x for x in names if x.split(".")[0] in banned], [])


class AnthropicReviewFixes(HostedCase):
    wire = "anthropic"

    def test_an_empty_name_and_numbers_that_are_not_json_are_invalid_output(self):
        for name, args in (("", {}), ("get_invoice", {"amount": float("nan")}), ("get_invoice", {"a": [float("inf")]})):
            a = H.make_adapter(self.profile, meter=H.Meter([H.SpendLedger(self.root / "l.jsonl", 10, "run")], None, {}),
                               transcript=None)
            self.srv.steps = [("json", {"model": "fake-model", "stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "toolu_a", "name": name, "input": args}],
                "usage": {"input_tokens": 10, "output_tokens": 5}})]
            with self.subTest(name=name, args=args), self.assertRaises(m.InvalidToolCallError):
                a.complete([{"role": "user", "content": "u"}], reference_tools(), {})

    def test_two_tool_calls_in_one_response_go_back_as_one_pair_of_turns(self):
        a = H.make_adapter(self.profile, meter=H.Meter([H.SpendLedger(self.root / "l.jsonl", 10, "run")], None, {}),
                           transcript=None)
        self.srv.steps = [("json", {"model": "fake-model", "stop_reason": "tool_use", "content": [
            {"type": "thinking", "thinking": "", "signature": SIGNATURE},
            {"type": "tool_use", "id": "toolu_a", "name": "get_invoice", "input": {"id": "A"}},
            {"type": "tool_use", "id": "toolu_b", "name": "get_invoice", "input": {"id": "B"}}],
            "usage": {"input_tokens": 10, "output_tokens": 5}})]
        base = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
        out = a.complete(base, reference_tools(), {})
        self.assertEqual([c["arguments"]["id"] for c in out["calls"]], ["A", "B"])
        hist = base + [{"role": "assistant", "content": out["calls"][0]}, {"role": "user", "content": OBS + "1"},
                       {"role": "assistant", "content": out["calls"][1]}, {"role": "user", "content": OBS + "2"}]
        _, msgs = a._api_messages(hist)
        self.assertEqual([x["role"] for x in msgs], ["user", "assistant", "user"])
        self.assertEqual([b["type"] for b in msgs[1]["content"]], ["thinking", "tool_use", "tool_use"])
        self.assertEqual([(b["tool_use_id"], b["content"]) for b in msgs[2]["content"]],
                         [("toolu_a", "1"), ("toolu_b", "2")])

    def test_resume_refuses_a_changed_reasoning_setting(self):
        tiny = max(H.estimate_run(self.spec, "careful", [1], self.profile)["admission_usd"].values()) * 1.5
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(budget=tiny), seeds=[1])
        self.assertTrue(out.stop_reason.startswith("stopped:budget"))
        changed = H.parse_profile(profile_dict("anthropic", self.srv.tls_url, effort="low"))
        with self.assertRaisesRegex(R.RunRefused, "effort"):
            R.resume(out.run_dir, H.HostedAgent(changed, budget_usd=100, approve_paid=True))
        self.assertEqual(R.resume(out.run_dir, self.agent(budget=100)).stop_reason, "completed")




def _msgs(*extra):
    return [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}, *extra]


def _ping_reply(**message):
    return {"model": "fake-model", "choices": [{"finish_reason": "tool_calls", "message": {
        "content": None, "tool_calls": [{"id": "1", "type": "function", "function": {"name": "ping", "arguments": "{}"}}],
        **message}}], "usage": {"prompt_tokens": 50, "completion_tokens": 5}}


class SecondReviewFixes(HostedCase):
    """The PR #54 review: budget accounting, retries, provider health, resume bindings, DeepSeek reasoning replay."""
    wire = "openai"

    def adapter(self, ledger_budget=10.0, **profile_kw):
        profile = H.parse_profile(profile_dict("openai", self.srv.tls_url, **profile_kw))
        ledger = H.SpendLedger(self.root / "l.jsonl", ledger_budget, "run")
        return H.make_adapter(profile, meter=H.Meter([ledger], None, {}), transcript=None, sleep=lambda s: None), ledger

    def test_an_empty_usage_object_keeps_the_reservation(self):
        a, ledger = self.adapter()
        self.srv.steps = [("json", {**_ping_reply(), "usage": {}})]
        a.complete(_msgs(), reference_tools(), {})
        reserve, settle = [e for e in ledger_entries(ledger.path)]
        self.assertEqual(settle["basis"], "no_usage_reported_at_reservation")
        self.assertEqual(settle["usd"], reserve["usd"])
        self.assertIsNone(H.normalise_usage("openai", {"prompt_tokens": 10}))           # half a report is not one
        self.assertIsNone(H.normalise_usage("anthropic", {"input_tokens": 10}))

    def test_a_cached_input_price_above_the_input_price_is_inside_the_reservation(self):
        prices = H.Prices(input=1.0, output=1.0, cached_input=10.0, checked="2026-12-13", source="t")
        reserve = H.worst_case_usd(prices, 3000, 100)
        charged = H.usage_cost_usd(prices, {"prompt_tokens": 1000, "cached_tokens": 1000, "cache_write_tokens": 0,
                                            "completion_tokens": 100})
        self.assertGreaterEqual(reserve, charged)

    def test_a_torn_ledger_line_does_not_swallow_the_next_reservation(self):
        ledger = H.SpendLedger(self.root / "t.jsonl", 1.0, "run")
        with open(ledger.path, "a", encoding="utf-8") as fh:
            fh.write('{"op": "reserve", "id": "torn", "usd": 5')     # interrupted append: no newline
        ledger.reserve(0.25, "next", {})
        self.assertAlmostEqual(H.SpendLedger(ledger.path, 1.0, "run").committed_usd(), 0.25)

    def test_a_dropped_connection_is_retried_and_each_attempt_is_charged(self):
        a, ledger = self.adapter(max_retries=2)
        self.srv.steps = [("drop",), ("json", _ping_reply())]
        self.assertEqual(a.complete(_msgs(), reference_tools(), {})["tool"], "ping")
        settled = [e["basis"] for e in ledger_entries(ledger.path) if e["op"] == "settle"]
        self.assertEqual(settled, ["failed_attempt_at_reservation", "list_price"])
        self.assertEqual(m.OpenAICompatibleAdapter.RETRYABLE, ("rate_limited", "server", "timeout"))   # local: unchanged

    def test_the_pilot_budget_is_validated_before_anything_is_written(self):
        for bad in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(H.HostedConfigError):
                H.HostedAgent(self.profile, budget_usd=5, approve_paid=True, pilot_ledger=self.root / "p.jsonl",
                              pilot_budget_usd=bad)
        self.assertFalse((self.root / "p.jsonl").exists())

    def test_admission_covers_retries_and_the_highest_input_rate(self):
        once = H.estimate_run(self.spec, "careful", [1], self.profile)
        thrice = H.estimate_run(self.spec, "careful", [1], H.parse_profile(
            profile_dict("openai", self.srv.tls_url, max_retries=2)))
        for n, usd in once["admission_usd"].items():
            self.assertAlmostEqual(thrice["admission_usd"][n], 3 * usd, places=5)
        dear_cache = H.estimate_run(self.spec, "careful", [1], H.parse_profile(profile_dict(
            "openai", self.srv.tls_url, prices={"input": 2.0, "output": 10.0, "cached_input": 8.0,
                                                "checked": "2026-12-13", "source": "t"})))
        self.assertGreater(dear_cache["usd"]["high"], once["usd"]["high"])

    def test_the_probe_sends_one_attempt_and_keeps_a_transcript(self):
        profile = H.parse_profile(profile_dict("openai", self.srv.tls_url, max_retries=2))
        self.srv.steps = [("status", 503), ("json", _ping_reply())]
        res = H.probe(profile, approve_paid=True, ledger_path=self.root / "probe" / "spend.jsonl", sleep=lambda s: None)
        self.assertFalse(res["ok"])
        self.assertEqual(len(self.srv.requests), 1)                     # no retry into a second charge
        transcripts = list((self.root / "probe" / H.PROBE_TRANSCRIPT_DIR).glob("*.jsonl.gz"))
        self.assertEqual(len(transcripts), 1)
        with gzip.open(transcripts[0], "rt", encoding="utf-8") as fh:
            self.assertNotIn(SENTINEL, fh.read())

    def test_resume_keeps_the_shared_pilot_ledger(self):
        pilot = self.root / "pilot" / "spend.jsonl"
        out = R.run(self.spec, "careful", self.root / "runs", seeds=[1],
                    agent=self.agent(pilot_ledger=pilot, pilot_budget_usd=0.02))
        self.assertEqual(out.stop_reason, "stopped:budget:pilot")
        with self.assertRaises(R.RunRefused):
            R.resume(out.run_dir, self.agent())                                       # the pilot cap dropped
        with self.assertRaises(R.RunRefused):
            R.resume(out.run_dir, self.agent(pilot_ledger=self.root / "other.jsonl", pilot_budget_usd=100))
        self.assertNotIn("resumed", self.manifest(out.run_dir))                       # refused before any write
        done = R.resume(out.run_dir, self.agent(pilot_ledger=pilot, pilot_budget_usd=100))
        self.assertEqual(done.stop_reason, "completed")

    def test_resume_keeps_the_recorded_per_episode_cap(self):
        per_cell_worst = max(H.estimate_run(self.spec, "careful", [1], self.profile)["admission_usd"].values())
        out = R.run(self.spec, "careful", self.root / "runs", seeds=[1],
                    agent=self.agent(budget=per_cell_worst * 1.5, max_usd_per_episode=per_cell_worst))
        self.assertTrue(out.stop_reason.startswith("stopped:budget"))
        with self.assertRaises(R.RunRefused):
            R.resume(out.run_dir, self.agent(max_usd_per_episode=per_cell_worst * 2))      # a different cap
        self.assertNotIn("resumed", self.manifest(out.run_dir))
        resumed_agent = self.agent()                                                     # flag left out
        done = R.resume(out.run_dir, resumed_agent)
        self.assertEqual(done.stop_reason, "completed")
        self.assertEqual(resumed_agent.max_usd_per_episode, per_cell_worst)             # restored
        self.assertEqual(self.manifest(out.run_dir)["resumed"][-1]["budget"]["max_usd_per_episode"], per_cell_worst)

    def test_resume_refuses_when_the_shared_pilot_ledger_is_gone(self):
        pilot = self.root / "pilot" / "spend.jsonl"
        out = R.run(self.spec, "careful", self.root / "runs", seeds=[1],
                    agent=self.agent(pilot_ledger=pilot, pilot_budget_usd=0.02))
        self.assertEqual(out.stop_reason, "stopped:budget:pilot")
        pilot.unlink()
        with self.assertRaises(R.RunRefused):
            R.resume(out.run_dir, self.agent(pilot_ledger=pilot, pilot_budget_usd=100))
        self.assertNotIn("resumed", self.manifest(out.run_dir))

    def test_the_pilot_ledger_exists_before_any_request(self):
        pilot = self.root / "pilot2" / "spend.jsonl"
        agent = H.HostedAgent(self.profile, budget_usd=1e-6, approve_paid=True, pilot_ledger=pilot,
                              pilot_budget_usd=5, sleep=lambda s: None)
        R.run(self.spec, "careful", self.root / "runs", agent=agent, seeds=[1])
        self.assertEqual(self.srv.requests, [])
        self.assertTrue(pilot.is_file())

    def test_an_interrupted_request_is_transcribed_and_stays_charged(self):
        transcript = H.Transcript(self.root / "i.jsonl.gz", "x")
        ledger = H.SpendLedger(self.root / "i.jsonl", 10, "run")
        a = H.make_adapter(self.profile, meter=H.Meter([ledger], None, {}), transcript=transcript, sleep=lambda s: None)
        with mock.patch.object(m.OpenAICompatibleAdapter, "_post", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                a.complete(_msgs(), reference_tools(), {})
        reserve, settle = ledger_entries(ledger.path)
        self.assertEqual((settle["basis"], settle["usd"]), ("interrupted_at_reservation", reserve["usd"]))
        with gzip.open(transcript.path, "rt", encoding="utf-8") as fh:
            line = json.loads(fh.read().splitlines()[0])
        self.assertEqual(line["error"]["kind"], "interrupted")
        self.assertNotIn(SENTINEL, json.dumps(line))

    def test_a_paid_bundle_without_its_spend_ledger_is_not_resumed(self):
        per_cell_worst = max(H.estimate_run(self.spec, "careful", [1], self.profile)["admission_usd"].values())
        out = R.run(self.spec, "careful", self.root / "runs", agent=self.agent(budget=per_cell_worst * 1.5), seeds=[1])
        self.assertTrue(out.stop_reason.startswith("stopped:budget") and out.episodes_recorded > 0)
        (out.run_dir / "spend.jsonl").unlink()
        with self.assertRaises(R.RunRefused):
            R.resume(out.run_dir, self.agent())
        self.assertNotIn("resumed", self.manifest(out.run_dir))

    def test_deepseek_reasoning_goes_back_on_its_own_tool_call_turn(self):
        a, _ = self.adapter()
        self.srv.steps = [("json", _ping_reply(reasoning_content="think-1")),
                          ("json", {"model": "fake-model", "choices": [{"finish_reason": "stop", "message": {
                              "content": "done"}}], "usage": {"prompt_tokens": 60, "completion_tokens": 2}}),
                          ("json", _ping_reply())]
        first = a.complete(_msgs(), reference_tools(), {})
        self.assertNotIn("think-1", json.dumps(a.last_call))                 # never recorded, only withheld
        history = _msgs({"role": "assistant", "content": first}, {"role": "user", "content": OBS + "ok"})
        a.complete(history, reference_tools(), {})
        sent = self.srv.requests[1]["json"]["messages"]
        calls = [x for x in sent if x["role"] == "assistant" and x.get("tool_calls")]
        self.assertEqual(calls[0].get("reasoning_content"), "think-1")
        # a history that no longer matches the stored reply gets no reasoning (nothing is guessed)
        changed = _msgs({"role": "assistant", "content": {"tool": "ping", "arguments": {"ok": False}}},
                        {"role": "user", "content": OBS + "ok"})
        a.complete(changed, reference_tools(), {})
        self.assertNotIn("reasoning_content", json.dumps(self.srv.requests[2]["json"]))

    def test_a_dry_run_with_no_cells_is_refused(self):
        p = self.root / "profiles.json"
        p.write_text(json.dumps({"schema": H.PROFILES_SCHEMA, "profiles": [profile_dict("openai", self.srv.tls_url)]}),
                     encoding="utf-8")
        err = io.StringIO()
        with mock.patch.object(R, "planned_cells", return_value=[]), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["run", "--spec", "finrel-0.2-dev", "--agent", "api:fake-openai", "--seeds", "1",
                             "--profiles", str(p), "--dry-run"])
        self.assertEqual(code, 2)
        self.assertIn("no cells", err.getvalue())

    def test_a_pilot_stop_names_the_pilot_budget_in_its_advice(self):
        p = self.root / "profiles.json"
        p.write_text(json.dumps({"schema": H.PROFILES_SCHEMA, "profiles": [profile_dict("openai", self.srv.tls_url)]}),
                     encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["run", "--spec", "finrel-0.2-dev", "--agent", "api:fake-openai", "--seeds", "1",
                             "--profiles", str(p), "--out", str(self.root / "runs"), "--quiet", "--approve-paid-run",
                             "--budget-usd", "50", "--pilot-ledger", str(self.root / "pilot.jsonl"),
                             "--pilot-budget-usd", "0.02"])
        self.assertEqual(code, 1)
        self.assertIn("stopped:budget:pilot", out.getvalue())
        self.assertIn("same --pilot-ledger", out.getvalue())


class AnthropicSecondReviewFixes(HostedCase):
    wire = "anthropic"

    def refusal(self):
        return {"model": "fake-model", "content": [], "stop_reason": "refusal", "stop_details": {"category": "x"},
                "usage": {"input_tokens": 10, "output_tokens": 0}}

    def test_refusals_with_http_200_count_toward_the_outage_stop(self):
        self.srv.steps = [("json", self.refusal())] * 5
        agent = H.HostedAgent(self.profile, budget_usd=100, approve_paid=True, sleep=lambda s: None)
        out = R.run(self.spec, "careful", self.root / "runs", agent=agent, seeds=[1])
        self.assertEqual((out.stop_reason, out.summary_written), ("stopped:provider_errors", False))
        self.assertEqual(len(self.srv.requests), 5)

    def test_an_unexpected_stop_reason_never_prints_the_key(self):
        a = H.make_adapter(self.profile, meter=H.Meter([H.SpendLedger(self.root / "l.jsonl", 10, "run")], None, {}),
                           transcript=None, sleep=lambda s: None)
        self.srv.steps = [("json", {**self.refusal(), "stop_reason": SENTINEL})]
        with self.assertRaises(m.MalformedResponseError) as ctx:
            a.complete(_msgs(), reference_tools(), {})
        self.assertNotIn(SENTINEL, str(ctx.exception))

    def test_replayed_blocks_are_sent_unchanged_but_written_redacted(self):
        transcript = H.Transcript(self.root / "t.jsonl.gz", "x")
        a = H.make_adapter(self.profile, meter=H.Meter([H.SpendLedger(self.root / "l.jsonl", 10, "run")], None, {}),
                           transcript=transcript, sleep=lambda s: None)
        self.srv.steps = [
            ("json", {"model": "fake-model", "stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
                      "content": [{"type": "thinking", "thinking": "", "signature": SIGNATURE},
                                  {"type": "text", "text": "echo " + SENTINEL},
                                  {"type": "tool_use", "id": "toolu_1", "name": "ping", "input": {}}]}),
            ("json", {"model": "fake-model", "stop_reason": "end_turn", "usage": {"input_tokens": 20, "output_tokens": 2},
                      "content": [{"type": "text", "text": "done"}]})]
        first = a.complete(_msgs(), reference_tools(), {})
        a.complete(_msgs({"role": "assistant", "content": first}, {"role": "user", "content": OBS + "ok"}),
                   reference_tools(), {})
        self.assertIn(SENTINEL, json.dumps(self.srv.requests[1]["json"]))    # the signed blocks went back unchanged
        with gzip.open(transcript.path, "rt", encoding="utf-8") as fh:
            self.assertNotIn(SENTINEL, fh.read())


if __name__ == "__main__":
    unittest.main()
