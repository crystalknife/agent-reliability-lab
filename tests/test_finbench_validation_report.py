"""The validation report (B6): one agent's public and held-out results in one file. The held-out split here is made up
with a test seed in a temporary folder. Every agent is scripted: nothing here is evidence about a model."""

import contextlib
import copy
import hashlib
import html
import io
import json
import re
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

from minilab.finbench import compare as C
from minilab.finbench import generate as G
from minilab.finbench import reference
from minilab.finbench import report as P
from minilab.finbench import results as RES
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import team as T
from minilab.finbench import validation_report as VR
from minilab.finbench.__main__ import main

from test_finbench_model import Unsure
from test_finbench_team import small_spec

TEST_SEED = "ab" * G.SEED_BYTES
DEV = S.load_spec("finrel-0.2-dev")
HOSTILE = "</title><script src=https://evil.example/x.js></script>|`*_[a](https://evil.example)\u202e\n# not a heading"
VOID = {"meta", "br"}


def small(raw):
    """The first six generator templates of a suite, one instance and one seed each: a run takes a second."""
    first = {}
    for t in raw["templates"]:
        first.setdefault(t["provenance"]["template"], t)
    raw.update(templates=list(first.values())[:6], seeds=[1])
    raw["pre_registration"]["expectations_sha256"] = S.expectations_sha256(raw["templates"])
    return raw


def suite():
    held = small(G.build_spec("held-out", TEST_SEED, {"public_spec": G.PUBLIC_SPEC_ID}))
    registered = {"spec_id": held["spec_id"], "spec_sha256": S.canonical_sha256(held),
                  "templates": len(held["templates"]), "generator": G.GENERATOR}
    return small(G.build_spec("public", G.PUBLIC_SEED, registered)), held


def model(name, policy="careful", **settings):
    return R.ModelAgent(name, "http://127.0.0.1:9/v1", make_model_fn=lambda: reference.ReferenceAgent(policy),
                        **settings)


class Page(HTMLParser):
    """The page's tags, attributes and text; fails on a tag that is not closed."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.open, self.tags, self.attrs, self.text = [], [], [], []
        self.feed(text)
        self.close()
        assert not self.open, self.open

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += [(tag, k, v) for k, v in attrs]
        if tag not in VOID:
            self.open.append(tag)

    def handle_endtag(self, tag):
        assert self.open and self.open.pop() == tag, tag

    def handle_data(self, data):
        self.text.append(data)

    def handle_comment(self, data):
        raise AssertionError(f"a comment: {data}")


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)

    def fresh(self):
        return Path(tempfile.mkdtemp(dir=self.root))

    def cli(self, *bundles, out, specs=()):
        """-> (exit code, everything printed)."""
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            code = main(["validate-report", "--bundles", *map(str, bundles), "--out", str(out),
                         *(x for s in specs for x in ("--spec", str(s)))])
        return code, printed.getvalue()

    def both(self, *bundles):
        """The report as HTML and as Markdown."""
        blocks = VR.build(bundles)
        return VR.render_html(blocks), VR.render_markdown(blocks)

    def assertNoOtherHost(self, page):
        self.assertLessEqual(set(page.tags), {
            "html", "head", "meta", "title", "style", "body", "main", "h1", "h2", "p", "ul", "li", "pre", "code", "div",
            "table", "caption", "thead", "tbody", "tr", "th", "td", "br", "strong"})
        self.assertLessEqual({k for _, k, _ in page.attrs}, {
            "lang", "charset", "name", "content", "http-equiv", "class", "id", "role", "aria-labelledby", "tabindex",
            "scope"})
        self.assertIn(("meta", "content", "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action "
                                          "'none'"),
                      page.attrs)
        self.assertNotRegex(VR.STYLE, r"url\(|@import|//")


class PublicReport(Case):
    """finrel-0.2-dev and the entries really published for it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bundle = R.run(DEV, "naive_retry", cls.root / "runs").run_dir
        cls.record = P.build_record(cls.bundle, metrics_version="finrel-metrics/0.3")[0]
        cls.published = RES.build()

    def setUp(self):
        patch = mock.patch.object(RES, "build", return_value=self.published)     # built once: it takes seconds
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_numbers_are_the_records_and_the_failures_are_shown(self):
        page, text = self.both(self.bundle)
        shown = " ".join(Page(page).text)
        success = self.record["headline"]["workflow_success"]
        self.assertGreater(success["denominator"], success["numerator"])
        for part in (f"({success['numerator']} of {success['denominator']})", self.record["claims_notice"],
                     VR.GOVERNANCE,
                     self.record["bundle_sha256"], hashlib.sha256(P.record_bytes(self.record)).hexdigest(), DEV.sha256,
                     self.record["severity"]["taxonomy_sha256"], self.record["pins"]["grader_version"],
                     self.record["severity"]["weighted_score_reason"], "No rank band"):
            self.assertIn(part, shown)
            self.assertIn(VR._md(part), text)
        for tier, name in self.record["severity"]["tier_names"].items():
            self.assertIn(f"{tier}: {name}", shown)
        instructions = [t.task.instruction for t in DEV.templates]
        self.assertTrue(any(i in shown for i in instructions))                     # a public failure is quoted
        self.assertIn("payment_excess", shown)
        for e in self.published["entries"]:                                        # its suite's entries, and no others
            self.assertEqual(e["title"] in shown, e["spec_id"] == DEV.spec_id, e["entry_id"])

    def test_the_same_bundle_gives_the_same_bytes(self):
        self.assertEqual(self.both(self.bundle), self.both(self.bundle))

    def test_a_page_reads_without_a_mouse_or_a_script(self):
        page = Page(self.both(self.bundle)[0])
        self.assertNoOtherHost(page)
        self.assertEqual(page.tags.count("table"), page.tags.count("caption"))
        self.assertEqual({k: v for t, k, v in page.attrs if t == "th"}.keys(), {"scope"})
        self.assertIn(("html", "lang", "en"), page.attrs)
        ids = [v for _, k, v in page.attrs if k == "id"]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual({v for _, k, v in page.attrs if k == "aria-labelledby"}, set(ids))

    def test_a_rank_band_is_shown_only_for_a_run_a_study_ranked(self):
        def published(digest):
            entry = dict(self.published["entries"][0], entry_id="made-up", bundle_sha256=digest, spec_id=DEV.spec_id,
                         spec_sha256=DEV.sha256, evidence_grade="confirmatory", claims_notice=RES.CONFIRMATORY)
            return {**self.published, "entries": [entry], "ranking": {"studies": [
                {"study_id": "made-up-study", "spec_id": DEV.spec_id, "plan_id": "made-up-plan",
                 "plan_sha256": "1" * 64, "registered": "2026-01-01", "alpha": 0.05, "common_cells": 9,
                 "rule": "the rule of the bands",
                 "bands": [{"band": 1, "agents": [{"label": "other", "entry_ids": ["x"],
                                                   "success_on_common_cells": 1.0}]},
                           {"band": 2, "agents": [{"label": "this", "entry_ids": ["made-up"],
                                                   "success_on_common_cells": 0.5}]}]}]}}
        with mock.patch.object(RES, "build", return_value=published(self.record["bundle_sha256"])):
            shown = " ".join(Page(self.both(self.bundle)[0]).text)
        self.assertIn("Rank band 2 of 2", shown)
        self.assertIn("the rule of the bands", shown)
        self.assertIn(RES.CONFIRMATORY, shown)
        self.assertNotIn(self.record["claims_notice"], shown)                      # it says there is no ranking
        with mock.patch.object(RES, "build", return_value=published("0" * 64)):    # another run of the same agent
            shown = " ".join(Page(self.both(self.bundle)[0]).text)
        self.assertIn("No rank band", shown)
        self.assertNotIn("Rank band 2", shown)

    def test_a_rank_band_needs_exactly_the_runs_that_the_study_ranked(self):
        second = R.run(DEV, "naive_retry", self.root / "runs").run_dir
        digests = [self.record["bundle_sha256"], P.build_record(second, metrics_version=VR.METRICS)[0]["bundle_sha256"]]
        entry = dict(self.published["entries"][0], spec_id=DEV.spec_id, spec_sha256=DEV.sha256)

        def comparison(bundles, ranked, **published):
            entries = [dict(entry, entry_id=f"e{n}", bundle_sha256=d) for n, d in enumerate(digests)]
            study = {"study_id": "made-up-study", "spec_id": DEV.spec_id, "plan_id": "p", "plan_sha256": "1" * 64,
                     "registered": "2026-01-01", "rule": "r", "bands": [{"band": 1, "agents": [
                         {"label": "this", "entry_ids": ranked, "success_on_common_cells": 0.5}]}]}
            built = {**self.published, "entries": entries, "ranking": {"studies": [study]} if ranked else None, **published}
            with mock.patch.object(RES, "build", return_value=built):
                return " ".join(Page(self.both(*bundles)[0]).text)
        both = [self.bundle, second]
        self.assertIn("Rank band 1 of 1", comparison(both, ["e0", "e1"]))
        for bundles, ranked in ((both, ["e0"]), ([self.bundle], ["e0", "e1"])):       # one run more, one run fewer
            shown = comparison(bundles, ranked)
            self.assertNotIn("Rank band 1", shown)
            self.assertIn("No rank band", shown)
            self.assertIn("made-up-study of this suite ranked this agent, but not on exactly", shown)
        unranked = [{"study_id": "lost", "spec_id": spec_id, "reason": f"A reason for {spec_id}."}
                    for spec_id in (DEV.spec_id, "finrel-0.6-dev")]
        shown = comparison([self.bundle], [], unranked=unranked)
        self.assertIn("The study lost of this suite has no rank bands. A reason for finrel-0.2-dev.", shown)
        self.assertNotIn("A reason for finrel-0.6-dev", shown)
        self.assertNotIn("No published study of this suite", shown)

    def test_broken_published_results_are_a_refusal_not_an_empty_comparison(self):
        with mock.patch.object(RES, "build", side_effect=RES.ResultsError("x")):
            code, printed = self.cli(self.bundle, out=self.fresh() / "r.html")
        self.assertEqual(code, 2, printed)
        self.assertIn("published results", printed)

    def test_what_the_grader_and_the_oracle_judge_differently_is_counted(self):
        bundle = R.run(DEV, "careful", self.root / "differ", seeds=[1],
                       agent=R.ModelAgent("unsure", "http://127.0.0.1:9/v1", make_model_fn=Unsure)).run_dir
        record = P.build_record(bundle, metrics_version=VR.METRICS)[0]
        n, all_ = record["verification"]["disagreements"], record["counts"]["recorded"]
        self.assertGreater(n, 0)
        # also without a published entry, whose table would say it in a note
        with mock.patch.object(RES, "build", return_value={**self.published, "entries": []}):
            rows = {row[0]: row[1] for b in VR.build([bundle]) if b[0] == "table" for row in b[3]}
            of_policy = {row[0]: row[1] for b in VR.build([self.bundle]) if b[0] == "table" for row in b[3]}
        name, = (k for k in rows if "judge differently in any way" in k)
        self.assertEqual(rows[name], f"{n} of {all_}")
        self.assertEqual(of_policy[name], f"0 of {self.record['counts']['recorded']}")
        self.assertIn("The two instruments agree on success. Higher is better.", rows)

    def test_a_rate_is_0_or_100_percent_only_for_none_and_all(self):
        for x, want in ((0, "0%"), (1 / 3000, "under 0.1%"), (0.0004, "under 0.1%"), (0.0006, "0.1%"), (0.5, "50%"),
                        (0.123, "12.3%"), (0.9994, "99.9%"), (0.9996, "over 99.9%"), (1.0, "100%")):
            self.assertEqual(VR._pct(x), want)

    def test_a_team_of_models_shows_the_settings_of_each_desk(self):
        spec = S.load_spec(str(small_spec(self.fresh())))
        members = {desk: R.ModelAgent(f"model-{desk}", "http://127.0.0.1:9/v1", temperature=t, server={
            "available": True, "build_info": f"build-{desk}"},
            make_model_fn=lambda desk=desk: reference.ReferenceAgent("careful", desk=desk))
            for desk, t in (("maker", 0.25), ("checker", 0.75))}
        bundle = R.run(spec, "careful_pair", self.root / "team", seeds=[1], agent=T.TeamAgent(members)).run_dir
        with mock.patch.object(VR, "is_published", return_value=True):
            rows = dict(next(b for b in VR.build([bundle], [spec]) if b[1] == "The agent")[3])
        self.assertNotIn("Sampling", rows)
        self.assertNotIn("Server", rows)
        for desk, t in (("maker", 0.25), ("checker", 0.75)):
            self.assertEqual(json.loads(rows[f"Sampling, {desk}"])["temperature"], t)
            self.assertEqual(json.loads(rows[f"Server, {desk}"])["build_info"], f"build-{desk}")

    def test_a_suite_that_only_calls_itself_public_is_refused_without_its_name(self):
        path = small_spec(self.fresh())                                    # a private suite that somebody forgot to mark
        bundle = R.run(S.load_spec(str(path)), "careful", self.root / "own").run_dir
        code, printed = self.cli(bundle, out=self.root / "own.html", specs=[path])
        self.assertEqual((code, (self.root / "own.html").exists()), (2, False))
        self.assertIn("says that it is public", printed)
        self.assertNotIn(S.load_spec(str(path)).spec_id, printed.replace(str(path), "").replace(str(bundle), ""))

    def test_a_run_of_part_of_a_suite_says_so(self):
        whole = len(R.planned_cells(DEV, "careful"))
        some = R.run(DEV, "overclaim", self.root / "part", agent=model("m"), seeds=[1]).run_dir
        played = P.build_record(some)[0]["counts"]["recorded"]
        self.assertLess(played, whole)
        blocks = VR.build([some])
        attempts = next(row for b in blocks if b[0] == "table" for row in b[3] if row[0] == "Attempts")
        self.assertIn(f"only part of the suite: {played} of {whole} attempts", attempts[1])
        limits = next(blocks[i + 1][1] for i, b in enumerate(blocks) if b[:2] == ("h2", "Limits"))
        self.assertEqual(sum("covers only part of its suite" in x for x in limits), 1)
        self.assertNotIn("only part of", " ".join(self.both(self.bundle)))         # a scripted policy has tasks of its own

    def test_the_groups_and_tasks_behind_a_rate_are_given_with_their_warning(self):
        self.assertIn("(few)", next(row for b in VR.build([self.bundle]) if b[0] == "table" and "Published entries" in b[1]
                                    for row in b[3])[2])
        one = {"k": 8, "value": 0.5, "cluster_boot95": None, "n_clusters": 1, "few_clusters": True, "cells": 2, "cells_skipped": 0}
        self.assertIn("2 task instances", VR._pass8({"headline": {"pass_hat_k": [one]}}))

    def test_the_governance_statement_says_first_that_it_is_a_draft(self):
        self.assertTrue(VR.GOVERNANCE.startswith("Draft rules, not yet signed:"))

    def test_hostile_text_in_a_model_name_stays_text(self):
        bundle = R.run(DEV, "careful", self.root / "hostile", agent=model(HOSTILE, "naive_retry"), seeds=[1]).run_dir
        page, text = self.both(bundle)
        parsed = Page(page)
        self.assertNoOtherHost(parsed)
        self.assertNotIn("<script", page)
        self.assertNotIn("\u202e", page + text)
        self.assertIn("</title><script src=https://evil.example/x.js></script>", " ".join(parsed.text))      # as words
        self.assertIn("\\u202e\\n# not a heading", page)                             # on one line, nothing hidden
        for line in text.splitlines():
            self.assertFalse(line.startswith("# not"), line)
        self.assertNotRegex(text, r"(?<!\\)<script|(?<!\\)\[a|https?://")
        self.assertIn(html.escape(R.MODEL_CLAIMS_NOTICE), page)

    def test_an_existing_file_is_never_replaced(self):
        for name in ("r.html", "r.md"):
            out = self.fresh() / name
            out.write_text("mine", encoding="utf-8")
            code, printed = self.cli(self.bundle, out=out)
            self.assertEqual((code, out.read_text(encoding="utf-8")), (2, "mine"), printed)
            self.assertIn("never replaced", printed)
            self.assertEqual([p.name for p in out.parent.iterdir()], [name])
        out = self.fresh() / "late.html"                                           # one that appears during the work
        with mock.patch.object(VR, "build", side_effect=lambda *a: out.write_text("mine") and []):
            self.assertEqual(self.cli(self.bundle, out=out)[0], 2)
        self.assertEqual(out.read_text(), "mine")

    def test_where_a_report_is_not_written(self):
        repo = self.fresh()
        (repo / ".git").mkdir()
        for out in (repo / "r.html", self.bundle / "r.html", self.fresh() / "r.pdf", self.fresh() / "r"):
            code, printed = self.cli(self.bundle, out=out)
            self.assertEqual(code, 2, printed)
            self.assertFalse(out.exists())
        self.assertEqual(self.cli(self.root / "missing", out=self.fresh() / "r.html")[0], 2)


class HeldOut(Case):
    """A made-up suite: a public split and the held-out split it registers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.public_raw, cls.held_raw = suite()
        (cls.root / "specs").mkdir()
        (cls.root / "specs" / f"{G.PUBLIC_SPEC_ID}.json").write_bytes(G.spec_bytes(cls.public_raw))
        cls.held_file = cls.root / f"{G.HELDOUT_SPEC_ID}.json"
        cls.held_file.write_bytes(G.spec_bytes(cls.held_raw))
        for target, name, value in ((S, "SPEC_DIR", cls.root / "specs"), (RES, "build", lambda: {
                "schema": RES.RESULTS_SCHEMA, "notice": RES.NOTICE, "ranking": None, "entries": [],
                "specs": {G.PUBLIC_SPEC_ID: {}}})):
            patch = mock.patch.object(target, name, value)
            patch.start()
            cls.addClassCleanup(patch.stop)
        cls.public_spec, cls.held_spec = S.load_spec(G.PUBLIC_SPEC_ID), S.load_spec(str(cls.held_file))
        runs = cls.root / "runs"
        cls.public = R.run(cls.public_spec, "naive_retry", runs).run_dir
        cls.held = R.run(cls.held_spec, "naive_retry", runs).run_dir
        cls.other = R.run(cls.held_spec, "careful", runs).run_dir
        cls.record = P.build_record(cls.held, cls.held_spec, "finrel-metrics/0.3")[0]

    def secrets(self):
        """What must never be seen: ids, instructions and the invoices that only the held-out split uses."""
        out = {x for t in self.held_raw["templates"]
               for x in (t["template_id"], t["task"]["task_id"], t["task"]["instruction"])}
        invoices = [set(re.findall(r"INV-\d+", json.dumps(raw["templates"])))
                    for raw in (self.held_raw, self.public_raw)]
        self.assertTrue(invoices[0] - invoices[1])
        return out | (invoices[0] - invoices[1]) | {self.held_raw["spec_id"], self.held.name}

    def assertHidden(self, *texts):
        for text in texts:
            for form in (text, html.unescape(re.sub(r"<[^>]*>", "", text)), re.sub(r"\\(.)", r"\1", text)):
                for secret in self.secrets():
                    self.assertNotIn(secret, form)

    def test_public_and_held_out_side_by_side_without_a_held_out_word(self):
        episodes = (self.held / "episodes.jsonl").read_text(encoding="utf-8")
        self.assertTrue(any(t["template_id"] in episodes for t in self.held_raw["templates"]))  # they could leak
        out = self.fresh()
        written = []
        for name in ("r.html", "r.md"):
            code, printed = self.cli(self.held, self.public, out=out / name, specs=[self.held_file])
            self.assertEqual(code, 0, printed)
            written.append((out / name).read_bytes().decode("utf-8"))
            self.assertIn(hashlib.sha256((out / name).read_bytes()).hexdigest(), printed)
            self.assertHidden(printed)
        page, text = written
        self.assertHidden(page, text)
        shown = " ".join(Page(page).text)
        rate = self.record["headline"]["workflow_success"]
        for part in ("Public split", "Held-out split", f"({rate['numerator']} of {rate['denominator']})",
                     self.held_spec.sha256, self.record["bundle_sha256"], f"registered by {G.PUBLIC_SPEC_ID}"):
            self.assertIn(part, shown)
        self.assertLess(shown.index("Public split"), shown.index("Held-out split"))        # in whatever order they came
        self.assertIn(self.public_raw["templates"][0]["task"]["instruction"], shown)       # a public failure is quoted

    def private(self, **raw):
        """The held-out split as if it were its owner's private suite."""
        private = copy.copy(self.held_spec)
        object.__setattr__(private, "raw", {**self.held_spec.raw, "split": "private", "heldout": None, **raw})
        return private

    def test_any_split_that_is_not_public_is_hidden(self):
        blocks = VR.build([self.held], [self.private()])
        page, text = VR.render_html(blocks), VR.render_markdown(blocks)
        self.assertHidden(page, text)
        self.assertIn("Private split", page)
        self.assertIn("No example is shown", page)
        self.assertNotIn(self.public_raw["templates"][0]["task"]["instruction"], page)

    def test_nothing_is_claimed_about_the_tasks_and_the_data_of_a_private_suite(self):
        def report(*args):
            return VR.render_html(VR.build(*args))
        own, private, mixed = (report([self.held], [self.held_spec]), report([self.held], [self.private()]),
                               report([self.public, self.held], [self.private()]))
        for claim in map(html.escape, VR.OWN_SUITE):
            self.assertIn(f"<li>{claim}", own)
            self.assertNotIn(claim, private)
            self.assertIn(f"<li>Apart from the private suite: {claim}", mixed)
        for page, intro in ((own, True), (private, False), (mixed, False)):
            self.assertEqual("is lost. All data is synthetic." in page, intro)
            self.assertEqual("The owner of the private suite supplied its tasks and its data. It was not checked" in page,
                             not intro)

    def test_a_report_that_would_show_a_held_out_text_is_not_made(self):
        hidden = self.held_raw["templates"][0]["task"]["instruction"]
        with mock.patch.object(VR, "GOVERNANCE", f"Rules. {hidden}"):
            out = self.fresh() / "r.html"
            code, printed = self.cli(self.public, self.held, out=out, specs=[self.held_file])
        self.assertEqual(code, 1, printed)
        self.assertFalse(out.exists())
        self.assertHidden(printed)

    def test_every_name_of_a_hidden_suite_is_searched_for_in_any_spelling(self):
        private = self.private(canary="ACME-CANARY-1", configurations={"acme_two_desks": {"policies": []}},
                               benchmark={**self.held_raw["benchmark"], "name": "Acme Treasury"})
        task = self.held_raw["templates"][0]
        words = task["task"]["instruction"]
        with mock.patch.object(S.Spec, "pins_of", lambda spec, policy: spec.pins):
            for text in (self.held.name, "ACME-CANARY-1", "acme_two_desks", "Acme Treasury", self.held_raw["spec_id"].upper(),
                         task["template_id"].lower(), words.upper(), words.replace(" ", "  ", 1),
                         words.replace(" ", "\u00a0"), words.replace(" ", "\n", 2), words.replace(" ", "\t\u2003")):
                with self.subTest(text=text), mock.patch.object(VR, "GOVERNANCE", f"Rules. {text}!"), \
                        self.assertRaisesRegex(C.CompareError, "not public, so it was not made"):
                    VR.build([self.held], [private])
            VR.build([self.held], [private])
        # a held-out split shares its canary with its public suite, whose names are public
        with mock.patch.object(VR, "GOVERNANCE", f"Rules. {self.public_raw['canary']} {self.public_raw['spec_id']}"):
            VR.build([self.held], [self.held_spec])

    def test_an_agent_named_after_the_hidden_suite_is_refused_with_the_true_reason(self):
        for name in (f"bot of {G.HELDOUT_SPEC_ID.upper()}", self.held_raw["templates"][0]["template_id"].lower()):
            bundle = R.run(self.held_spec, "careful", self.fresh(), agent=model(name), seeds=[1]).run_dir
            with mock.patch.object(VR, "_failures", side_effect=AssertionError("it was built")):
                printed = self.refused(bundle, specs=[self.held_file])
            self.assertIn("Rename the suite or the agent", printed)
            self.assertNotIn("defect", printed)
            self.assertNotIn(name.casefold(), printed.casefold())

    def test_a_split_that_was_rotated_is_called_registered_or_retired(self):
        specs = self.fresh()
        moved_on = copy.deepcopy(self.public_raw)                  # the public spec itself registers another split
        moved_on["heldout"]["spec_sha256"] = "0" * 64
        (specs / f"{G.PUBLIC_SPEC_ID}.json").write_bytes(G.spec_bytes(moved_on))
        entry = {"public_spec": G.PUBLIC_SPEC_ID, "spec_id": self.held_raw["spec_id"], "spec_sha256": self.held_spec.sha256,
                 "templates": len(self.held_raw["templates"]), "generator": G.GENERATOR, "registered": "2026-12-01"}
        for folder in (specs, self.root / "specs"):
            for state, retired, want in (("active", None, "with the digest below"),
                                         ("retired", "2026-12-02", "with the digest below and retired on 2026-12-02")):
                register = self.fresh() / "register.json"
                register.write_text(json.dumps({"schema": S.REGISTER_SCHEMA, "private": [], "heldout": [
                    {**entry, "state": state, "retired": retired}]}), encoding="utf-8")
                with mock.patch.object(S, "REGISTER", register), mock.patch.object(S, "SPEC_DIR", folder):
                    rows = {row[0]: row[1] for b in VR.build([self.held], [S.load_spec(str(self.held_file))])
                            if b[0] == "table" and "Runs are never pooled" in b[1] for row in b[3]}
                self.assertEqual(rows["Suite"], f"a split that is not public, registered for {G.PUBLIC_SPEC_ID} on "
                                                f"2026-12-01 {want}")

    def refused(self, *bundles, specs=(), code=1):
        out = self.fresh() / "r.html"
        got, printed = self.cli(*bundles, out=out, specs=specs)
        self.assertEqual(got, code, printed)
        self.assertIn("refused", printed)
        self.assertFalse(out.exists())
        return printed

    def damaged(self, bundle, edit):
        copied = self.fresh() / bundle.name
        shutil.copytree(bundle, copied)
        episodes = [json.loads(line) for line in (copied / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
        edit(episodes)
        (copied / "episodes.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in episodes),
                                               encoding="utf-8")
        return copied

    def test_refusals_never_name_a_held_out_task(self):
        def outcome(episodes):
            episodes[0]["outcome"] = "success_with_issues"
        bad = self.damaged(self.held, outcome)
        # the reason the verifier gives does name one: the refusal must not repeat it
        self.assertIn(self.held_raw["templates"][0]["template_id"],
                      json.dumps(P.build_record(bad, self.held_spec, "finrel-metrics/0.3")[2]))
        broken = copy.deepcopy(self.held_raw)
        broken["templates"][0]["task"]["pay"] = 5
        broken_file = self.fresh() / f"{G.HELDOUT_SPEC_ID}.json"
        broken_file.write_bytes(G.spec_bytes(broken))
        with self.assertRaisesRegex(S.SpecError, re.escape(self.held_raw["templates"][0]["template_id"])):
            S.load_spec(str(broken_file))
        printed = [self.refused(self.public, bad, specs=[self.held_file]),
                   self.refused(self.public, self.held, specs=[broken_file], code=2),
                   self.refused(self.public, self.held),                                    # its spec is not given
                   self.refused(self.public, self.other, specs=[self.held_file])]           # another agent
        self.assertIn("not verified", printed[0])
        self.assertIn("--spec", printed[2])
        self.assertIn("different agents", printed[3])
        for text in printed:
            for secret in self.secrets() - {self.held.name, G.HELDOUT_SPEC_ID}:            # the paths the caller typed
                self.assertNotIn(secret, text)

    def test_an_unexpected_error_does_not_show_its_text(self):
        hidden = self.held_raw["templates"][0]["template_id"]
        with mock.patch.object(VR, "build", side_effect=KeyError(hidden)):
            printed = self.refused(self.held, specs=[self.held_file], code=2)
        self.assertHidden(printed)
        self.assertIn("KeyError", printed)

    def test_one_agent_one_suite_one_version(self):
        self.assertIn("given twice", self.refused(self.public, self.public))
        dev = R.run(DEV, "naive_retry", self.root / "runs").run_dir
        with mock.patch.object(VR, "is_published", return_value=True):
            self.assertIn("another held-out split", self.refused(self.public, dev, specs=[DEV.path]))
        pins = {**self.held_raw["pins"], "grader_version": "meridian-grader/0.9.0"}
        real = P.build_record

        def record(bundle, *args, **kwargs):
            rec, why, verification = real(bundle, *args, **kwargs)
            return ({**rec, "pins": pins} if bundle.name == self.held.name else rec), why, verification
        with mock.patch.object(P, "build_record", side_effect=record):
            self.assertIn("versions", self.refused(self.public, self.held, specs=[self.held_file]))
        settings = [R.run(self.public_spec, "careful", self.root / "runs", agent=agent, seeds=[1]).run_dir
                    for agent in (model("one-name"), model("one-name", temperature=1.0))]
        self.assertIn("different agents", self.refused(*settings))                          # one name, two settings


if __name__ == "__main__":
    unittest.main()
