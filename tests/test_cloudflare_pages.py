"""scripts/ci/cloudflare_pages.py against a local fake of the Cloudflare Pages API (no network, no account)."""

import importlib.util
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location(
    "cloudflare_pages", Path(__file__).resolve().parent.parent / "scripts" / "ci" / "cloudflare_pages.py")
cf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cf)

ACCOUNT = "0123456789abcdef0123456789abcdef"
DEP = "11111111-2222-3333-4444-555555555555"
SHA = "a" * 40
PROJECT_PATH = f"/accounts/{ACCOUNT}/pages/projects/arl"


class Fake(BaseHTTPRequestHandler):
    project = {}
    calls = []

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Fake.calls.append(("GET", self.path, self.headers.get("Authorization")))
        if self.path == PROJECT_PATH:
            return self._send(200, {"success": True, "result": Fake.project})
        self._send(404, {"success": False})

    def do_POST(self):
        Fake.calls.append(("POST", self.path, self.headers.get("Authorization")))
        if self.path == f"{PROJECT_PATH}/deployments/{DEP}/rollback":
            return self._send(200, {"success": True, "result": {"id": DEP}})
        self._send(403, {"success": False, "errors": [{"message": "token " + "x" * 10}]})

    def log_message(self, *args):
        pass


class TestCloudflarePages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Fake.calls = []
        Fake.project = {"subdomain": "arl-3ab.pages.dev", "canonical_deployment": {
            "id": DEP, "deployment_trigger": {"metadata": {"commit_hash": SHA}}}}
        env = {"CLOUDFLARE_API_TOKEN": "test-token", "CLOUDFLARE_ACCOUNT_ID": ACCOUNT, "CLOUDFLARE_PAGES_PROJECT": "arl",
               "CLOUDFLARE_API_BASE": f"http://127.0.0.1:{self.server.server_address[1]}"}
        patcher = mock.patch.dict(os.environ, env, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GITHUB_OUTPUT", None)

    def run_main(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cf.main(list(argv))
        return code, buf.getvalue()

    def test_current_reports_live_deployment_and_host(self):
        code, out = self.run_main("current")
        self.assertEqual(code, 0)
        self.assertEqual(out, f"id={DEP}\ncommit={SHA}\nhost=arl-3ab.pages.dev\n")
        self.assertEqual(Fake.calls, [("GET", PROJECT_PATH, "Bearer test-token")])

    def test_current_before_first_deployment_is_empty(self):
        Fake.project = {"subdomain": "arl.pages.dev", "canonical_deployment": None}
        self.assertEqual(self.run_main("current"), (0, "id=\ncommit=\nhost=arl.pages.dev\n"))

    def test_rollback_posts_to_the_deployment(self):
        self.assertEqual(self.run_main("rollback", DEP), (0, f"rolled_back_to={DEP}\n"))
        self.assertEqual(Fake.calls, [("POST", f"{PROJECT_PATH}/deployments/{DEP}/rollback", "Bearer test-token")])

    def test_api_failure_fails_without_echoing_the_body_or_token(self):
        code, out = self.run_main("rollback", DEP.replace("1", "9"))
        self.assertEqual(code, 1)
        self.assertIn("HTTP 403", out)
        self.assertNotIn("test-token", out)
        self.assertNotIn("xxxxxxxxxx", out)

    def test_malformed_inputs_are_refused_before_any_call(self):
        self.assertEqual(self.run_main("rollback", "../../accounts")[0], 1)
        with mock.patch.dict(os.environ, {"CLOUDFLARE_PAGES_PROJECT": "arl/../x"}):
            self.assertEqual(self.run_main("current")[0], 1)
        with mock.patch.dict(os.environ, {"CLOUDFLARE_API_BASE": "http://example.com"}):
            self.assertEqual(self.run_main("current")[0], 1)
        self.assertEqual(Fake.calls, [])

    def test_unexpected_host_is_refused(self):
        Fake.project["subdomain"] = "evil.example.com"
        self.assertEqual(self.run_main("current")[0], 1)

    def test_outputs_go_to_github_output(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out_file = Path(tmp.name) / "github_output"
        with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(out_file)}):
            self.assertEqual(self.run_main("current")[0], 0)
        self.assertIn(f"id={DEP}\n", out_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
