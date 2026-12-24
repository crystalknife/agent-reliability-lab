"""notebooks/finrel_free_gpu.ipynb stays valid and pinned. It is not executed here: it needs a GPU and downloads gigabytes."""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from minilab.finbench import admission
from minilab.finbench import run as R
from minilab.finbench import submit
from minilab.finbench.spec import load_spec

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = json.loads((ROOT / "notebooks" / "finrel_free_gpu.ipynb").read_text(encoding="utf-8"))
CELLS = ["".join(c["source"]) for c in NOTEBOOK["cells"] if c["cell_type"] == "code"]
CODE = "\n".join(CELLS)
PINS = {name: digest for digest, name in re.findall(r'"([0-9a-f]{64})",\s*"([^"]+)"', CODE)}


def function(name, **names):
    """One function of the notebook, with stand-ins for what it uses."""
    node = next(n for c in CELLS for n in ast.parse(c).body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module([node], []), name, "exec"), names)
    return names[name]


class FreeGpuNotebook(unittest.TestCase):
    def test_it_is_a_notebook_of_python_cells_without_outputs(self):
        self.assertEqual(NOTEBOOK["nbformat"], 4)
        for n, cell in enumerate(NOTEBOOK["cells"], 1):
            self.assertIn(cell["cell_type"], ("code", "markdown"))
            if cell["cell_type"] == "code":
                self.assertEqual((cell["outputs"], cell["execution_count"]), ([], None), n)
                compile("".join(cell["source"]), f"cell {n}", "exec")

    def test_every_download_is_pinned(self):
        self.assertEqual({re.sub(r".*\.", "", name) for name in PINS}, {"whl", "gz", "gguf"})
        self.assertEqual(len(PINS), len(re.findall(r"[0-9a-f]{64}", CODE)), "a digest without its file name")
        for folder in re.findall(r"https://huggingface\.co/\S+?\"", CODE):
            self.assertRegex(folder, r"/resolve/[0-9a-f]{40}\"$")

    def test_the_pins_are_those_of_the_pilots(self):
        script = (ROOT / "scripts" / "gpu_pilot.sh").read_text(encoding="utf-8")
        script = script.replace("$LLAMA", re.search(r"^LLAMA=(\S+)", script, re.M).group(1))
        shared = [name for name in PINS if name in script]
        self.assertGreaterEqual(len(shared), 3, "the two files of llama.cpp and a model")
        for name in shared:
            self.assertIn(PINS[name], script, name)

    def test_it_plays_the_whole_suite_and_can_go_on(self):
        name, episodes = re.search(r'^SPEC, EPISODES, URL = "([^"]+)", (\d+),', CODE, re.M).groups()
        spec = load_spec(name)
        self.assertEqual(len(R.planned_cells(spec, admission._oracle_policy(spec), None, None)), int(episodes))
        play = next(c for c in CELLS if '"resume"' in c)
        self.assertIn('"--workers", "1"', play)
        for part in ("--seeds", "--cells"):          # a part of a suite is refused as a submission
            self.assertNotIn(part, play)

    @unittest.skipUnless(hasattr(hashlib, "file_digest"), "the notebook needs Python 3.11, as Kaggle and Colab have")
    def test_a_file_that_is_already_there_is_checked_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            curl = mock.Mock(side_effect=lambda cmd, check: Path(cmd[cmd.index("-o") + 1]).write_bytes(b"right"))
            fetch = function("fetch", WORK=Path(tmp), hashlib=hashlib, subprocess=SimpleNamespace(run=curl), print=lambda *a: None)
            pin = hashlib.sha256(b"right").hexdigest()
            (Path(tmp) / "model.gguf").write_bytes(b"wrong")
            for _ in range(2):                       # replaced once, then kept
                self.assertEqual(fetch("https://x", pin, "model.gguf").read_bytes(), b"right")
            self.assertEqual(curl.call_count, 1)
            with self.assertRaises(AssertionError):
                fetch("https://x", "0" * 64, "model.gguf")

    def test_a_copy_that_was_cut_off_does_not_replace_the_last_good_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp) / "finrel-m.saved"
            for code, kept in ((0, "0"), (1, "1"), (2, "1"), (-9, "1")):          # -9: tar was killed
                def tar(cmd, code=code):
                    Path(cmd[2]).write_text(str(code))
                    return SimpleNamespace(returncode=code)
                save = function("save", SAVED=saved, WORK=Path(tmp), NAME="m", subprocess=SimpleNamespace(run=tar))
                self.assertEqual((save(), saved.read_text()), ("saved" if code in (0, 1) else "NOT SAVED", kept))
            ran = mock.Mock(side_effect=tar)
            function("save", SAVED=saved, WORK=Path(tmp), NAME="m", subprocess=SimpleNamespace(run=ran))("--exclude=summary.json")
            self.assertIn("--exclude=summary.json", ran.call_args.args[0])

    def test_a_copy_of_a_run_that_still_plays_is_not_marked_as_finished(self):
        play = next(c for c in CELLS if '"resume"' in c)
        self.assertRegex(play, r'(?s)while play\.poll\(\) is None:.*save\("--exclude=summary\.json"\).*finally:.*save\(\)')

    def test_the_archive_holds_only_files_that_a_submission_may_have(self):
        packed = re.search(r'for name in \((.*?)\)\)', CELLS[-1], re.S).group(1)
        names = re.findall(r'"([^"]+)"', packed)
        self.assertEqual(len(names), 5)
        for name in names:
            self.assertTrue(submit.BUNDLE_FILE.fullmatch(name), name)

    def test_it_goes_on_from_whatever_has_the_most_episodes(self):
        copies = {"early": ({"r"}, 20), "late": ({"r"}, 80)}
        for here, expected in ((None, "late"), (79, "late"), (80, None), (96, None)):
            best = function("best", bundle=lambda: here is not None, played=lambda: here)
            self.assertEqual(best(copies), expected, here)
        self.assertIsNone(function("best", bundle=lambda: False)({}))

    @unittest.skipUnless(hasattr(tarfile, "data_filter"), "as in the Python of Kaggle and Colab")
    def test_it_takes_one_run_out_of_a_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            work, run = Path(tmp) / "work", "20261223T1-a"
            source = Path(tmp) / "m"
            (source / run).mkdir(parents=True)
            (source / run / "episodes.jsonl").write_bytes(b"{}\n{}\n{half")
            (source / f"{run}.lock").write_text("")
            (source / "other.txt").write_text("")
            with tarfile.open(Path(tmp) / "m.saved", "w:gz") as tar:
                tar.add(source, "m")
            self.assertEqual(function("look", tarfile=tarfile)(Path(tmp) / "m.saved"), ({run}, 2))
            (work / "runs" / "m" / run).mkdir(parents=True)
            (work / "runs" / "m" / run / "older").write_text("")
            restore = function("restore", tarfile=tarfile, shutil=shutil, time=time, WORK=work, RUNS=work / "runs" / "m", NAME="m")
            restore(Path(tmp) / "m.saved", run)
            self.assertEqual([p.name for p in (work / "runs" / "m").rglob("*")], [run, "episodes.jsonl"])
            self.assertEqual(len(list(work.glob(f"{run}.shorter-*/older"))), 1)          # set aside, not deleted

    @unittest.skipUnless(os.path.isdir("/proc/self"), "Linux only, as the notebook")
    def test_it_ends_only_a_process_that_names_its_folder(self):
        ours = function("ours", Path=Path, os=os, WORK=Path("/tmp/finrel"))
        for argument, expected in (("/tmp/finrel/runs/x", True), ("/tmp/finrel", True), ("/tmp/finrel-other/job.py", False)):
            with subprocess.Popen([sys.executable, "-c", "print(flush=True); input()", argument], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE) as other:
                try:
                    other.stdout.readline()          # a process that is only starting has no arguments in /proc yet
                    self.assertIs(ours(str(other.pid)), expected, argument)
                finally:
                    other.kill()
        self.assertFalse(ours("999999999"))


if __name__ == "__main__":
    unittest.main()
