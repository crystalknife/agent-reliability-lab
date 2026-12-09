"""The staging stale-commit guard (scripts/ci/staging_head_guard.sh) fails closed.

A fake `git` (via the GIT override) controls the lookup's output and exit status exactly; one test uses a real
local repository. No network, GitHub or Cloudflare access is involved.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = (ROOT / "scripts" / "ci" / "staging_head_guard.sh").as_posix()
BASH = shutil.which("bash")
SHA = "a" * 40
OTHER = "b" * 40
FAKE_GIT = '#!/usr/bin/env bash\nprintf "%s" "$FAKE_OUT"\nexit "${FAKE_RC:-0}"\n'


@unittest.skipUnless(BASH, "needs bash")
class TestStagingHeadGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.fake = self.dir / "fake-git"
        self.fake.write_text(FAKE_GIT, encoding="utf-8", newline="\n")
        self.fake.chmod(0o755)
        self.output = self.dir / "github_output"

    def tearDown(self):
        self.tmp.cleanup()

    def guard(self, expected=SHA, out="", rc=0, git=None, url="https://example.invalid/repo.git"):
        env = {**os.environ, "GIT": git or self.fake.as_posix(), "FAKE_OUT": out, "FAKE_RC": str(rc),
               "GITHUB_OUTPUT": self.output.as_posix()}
        env.pop("GITHUB_STEP_SUMMARY", None)
        self.output.write_text("", encoding="utf-8")
        p = subprocess.run([BASH, GUARD, url, "main", expected], env=env, capture_output=True, text=True)
        return p.returncode, self.output.read_text(encoding="utf-8"), p.stdout + p.stderr

    # 1. lookup succeeds, SHA matches -> proceed
    def test_matching_head_proceeds(self):
        rc, out, _ = self.guard(out=f"{SHA}\trefs/heads/main\n")
        self.assertEqual((rc, out), (0, "stale=false\n"))

    # 2. lookup succeeds, SHA differs -> skip as stale
    def test_different_head_is_stale(self):
        rc, out, log = self.guard(out=f"{OTHER}\trefs/heads/main\n")
        self.assertEqual((rc, out), (0, "stale=true\n"))
        self.assertIn("is stale and will not be deployed", log)

    # 3. git ls-remote exits non-zero -> fail, no decision written
    def test_lookup_failure_fails_closed(self):
        for rc_git in (1, 2, 128):
            rc, out, log = self.guard(out=f"{OTHER}\trefs/heads/main\n", rc=rc_git)
            self.assertEqual((rc, out), (1, ""), rc_git)
            self.assertIn("::error", log)

    # 4. empty output -> fail
    def test_empty_output_fails_closed(self):
        for empty in ("", "\n", "\n\n"):
            self.assertEqual(self.guard(out=empty)[:2], (1, ""), repr(empty))

    # 5. malformed or unexpected output -> fail
    def test_malformed_output_fails_closed(self):
        cases = [
            "not-a-sha\trefs/heads/main",                          # malformed SHA
            f"{SHA[:39]}\trefs/heads/main",                          # 39 hex characters
            f"{SHA.upper()}\trefs/heads/main",                       # uppercase is not git's format
            f"{SHA} refs/heads/main",                                # space instead of tab
            SHA,                                                     # SHA only, no ref
            f"{SHA}\trefs/heads/other",                              # unexpected ref
            f"{SHA}\trefs/heads/main\n{OTHER}\trefs/heads/x/refs/heads/main",   # more than one ref
            "fatal: could not read Username for 'https://github.com'",          # error text on stdout
        ]
        for case in cases:
            self.assertEqual(self.guard(out=case)[:2], (1, ""), repr(case))

    def test_malformed_expected_sha_fails_closed(self):
        for expected in ("", "abc", SHA[:7], SHA + "0", "z" * 40):
            rc, out, _ = self.guard(expected=expected, out=f"{SHA}\trefs/heads/main\n")
            self.assertNotEqual(rc, 0, repr(expected))
            self.assertEqual(out, "", repr(expected))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_real_git_against_a_local_repository(self):
        repo = self.dir / "remote"
        run = lambda *a: subprocess.run(["git", "-C", repo.as_posix(), *a], check=True, capture_output=True, text=True)  # noqa: E731
        repo.mkdir()
        run("init", "-q", "-b", "main")
        run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c1")
        head = run("rev-parse", "HEAD").stdout.strip()
        git = shutil.which("git")
        self.assertEqual(self.guard(expected=head, git=git, url=repo.as_posix())[:2], (0, "stale=false\n"))
        self.assertEqual(self.guard(expected=OTHER, git=git, url=repo.as_posix())[:2], (0, "stale=true\n"))
        missing = (self.dir / "does-not-exist").as_posix()
        self.assertEqual(self.guard(expected=head, git=git, url=missing)[:2], (1, ""))      # lookup error
        run("branch", "-m", "main", "trunk")                                                  # no main ref
        self.assertEqual(self.guard(expected=head, git=git, url=repo.as_posix())[:2], (1, ""))


if __name__ == "__main__":
    unittest.main()
