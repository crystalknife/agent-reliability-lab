"""The deploy-artifact allowlist (scripts/ci/check_deploy_artifact.py) blocks unexpected and secret-bearing files."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_deploy_artifact", Path(__file__).resolve().parent.parent / "scripts" / "ci" / "check_deploy_artifact.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def site(files):
    d = tempfile.TemporaryDirectory()
    for rel, body in files.items():
        p = Path(d.name) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    return d


class TestDeployArtifact(unittest.TestCase):
    def test_expected_static_site_passes(self):
        with site({"index.html": b"<div id=root>", "version.json": b"{}", "assets/index-Ab1.js": b"x",
                   "assets/font.woff2": b"\0", "data/exp-001.json": b"[]",
                   "_headers": b"/*\n  X-Frame-Options: DENY\n",
                   "_worker.js": b"export default {}", "_routes.json": b"{}",
                   "review/index.html": b"<div id=root>", "review/assets/index-Ab1.js": b"x"}) as d:
            self.assertEqual(check.problems(Path(d)), [])

    def test_credential_in_headers_file_is_refused(self):
        with site({"index.html": b"", "_headers": b"/*\n  X-Key: ghp_" + b"a" * 30 + b"\n"}) as d:
            self.assertEqual(check.problems(Path(d)), ["credential-shaped string: _headers"])

    def test_credential_in_the_api_is_refused(self):
        with site({"index.html": b"", "_worker.js": b'const k = "ghp_' + b"a" * 30 + b'"'}) as d:
            self.assertEqual(check.problems(Path(d)), ["credential-shaped string: _worker.js"])

    def test_unexpected_files_are_refused(self):
        with site({"index.html": b"", "f0-review/notes.md": b"x", ".env": b"K=1", "assets/app.js.map": b"{}",
                   "assets/_worker.js.map": b"{}", "functions/api.js": b""}) as d:
            self.assertEqual(sorted(check.problems(Path(d))), [
                "not allowlisted: .env", "not allowlisted: assets/_worker.js.map", "not allowlisted: assets/app.js.map",
                "not allowlisted: f0-review/notes.md", "not allowlisted: functions/api.js"])

    def test_credential_shaped_strings_are_refused(self):
        with site({"index.html": b"", "assets/app.js": b'const k="sk-' + b"a" * 30 + b'"'}) as d:
            self.assertEqual(check.problems(Path(d)), ["credential-shaped string: assets/app.js"])

    def test_font_file_names_are_not_mistaken_for_keys(self):
        css = b"src:url(/assets/space-grotesk-vietnamese-wght-normal-AbCdEf12.woff2)"
        with site({"index.html": b"", "assets/index.css": css}) as d:
            self.assertEqual(check.problems(Path(d)), [])

    def test_missing_index_is_refused(self):
        with site({"assets/app.js": b"", "review/index.html": b""}) as d:
            self.assertEqual(check.problems(Path(d)), ["index.html missing"])


if __name__ == "__main__":
    unittest.main()
