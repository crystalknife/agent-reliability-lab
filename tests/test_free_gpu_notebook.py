"""notebooks/finrel_free_gpu.ipynb stays valid and pinned. It is not executed here: it needs a GPU and downloads gigabytes."""

import json
import re
import unittest
from pathlib import Path

from minilab.finbench import admission
from minilab.finbench import run as R
from minilab.finbench.spec import load_spec

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = json.loads((ROOT / "notebooks" / "finrel_free_gpu.ipynb").read_text(encoding="utf-8"))
CELLS = ["".join(c["source"]) for c in NOTEBOOK["cells"] if c["cell_type"] == "code"]
CODE = "\n".join(CELLS)
PINS = {name: digest for digest, name in re.findall(r'"([0-9a-f]{64})",\s*"([^"]+)"', CODE)}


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


if __name__ == "__main__":
    unittest.main()
