"""FinRel: a financial-agent reliability benchmark built on the Meridian banking environment.

"FinRel" is the public benchmark name. `minilab.finbench` is the internal package, and the `finbench-*`
schema identifiers (spec, run, summary) are internal format versions, versioned independently of the benchmark.

M1 (spec `finrel-0.1-dev`) is a harness-validation slice. It runs scripted reference policies only, and its
results are never evidence about language models or real-world financial safety. See README.md.
"""

BENCHMARK_NAME = "FinRel"
