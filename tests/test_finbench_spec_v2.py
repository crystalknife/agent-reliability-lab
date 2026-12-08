"""finbench-spec/0.2 (M4-1): a FinRel-owned fixture with the canary, generated templates, and the held-out split
(decision R4). Every 0.1 behaviour is covered by test_finbench_spec.py, which runs unchanged."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from minilab.bankops.envs.meridian import FIXTURES, MeridianEnv
from minilab.finbench import spec as S

BASE = json.loads((S.SPEC_DIR / "finrel-0.2-dev.json").read_text(encoding="utf-8"))


def v2(spec_id="test-public", split="public"):
    """finrel-0.2-dev as a finbench-spec/0.2 spec with another id (the new templates' origin follows the id)."""
    raw = copy.deepcopy(BASE)
    raw.update(schema=S.SPEC_SCHEMA_V2, spec_id=spec_id, split=split)
    for t in raw["templates"]:
        if t["provenance"]["kind"] == "new":
            t["provenance"]["origin"] = spec_id
    return raw


def write(directory: Path, raw) -> Path:
    path = directory / f"{raw['spec_id']}.json"
    path.write_text(json.dumps(raw, indent=1), encoding="utf-8")
    return path


def finrel_fixture(canary):
    fixture = json.loads(FIXTURES["0.6"].read_text(encoding="utf-8"))
    if canary is not None:
        fixture["canary"] = canary
    return fixture


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        for name in ("specs", "fixtures", "outside"):
            (self.tmp / name).mkdir()
        for target, value in (("SPEC_DIR", self.tmp / "specs"), ("FIXTURE_DIR", self.tmp / "fixtures")):
            patcher = mock.patch.object(S, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)


class Schema(Tmp):
    def test_a_0_2_spec_without_new_fields_loads_like_its_0_1_form(self):
        spec = S.load_spec(str(write(self.tmp / "specs", v2())))
        self.assertEqual([t.template_id for t in spec.templates],
                         [t["template_id"] for t in BASE["templates"]])
        self.assertTrue(spec.fixture_rules_checked)

    def test_0_1_specs_accept_none_of_the_new_fields(self):
        for key, value in (("fixture", "f.json"), ("heldout", {"public_spec": "x"})):
            raw = copy.deepcopy(BASE)
            raw[key] = value
            with self.assertRaisesRegex(S.SpecError, f"unknown {key}"):
                S.validate(raw, Path("finrel-0.2-dev.json"))
        raw = copy.deepcopy(BASE)
        raw["split"] = "held-out"
        with self.assertRaisesRegex(S.SpecError, "split"):
            S.validate(raw, Path("finrel-0.2-dev.json"))
        raw = copy.deepcopy(BASE)
        raw["templates"][5]["provenance"].update(kind="generated", generator="g", template="t", params={})
        with self.assertRaisesRegex(S.SpecError, "provenance.kind must be one of sourced, new$"):
            S.validate(raw, Path("finrel-0.2-dev.json"))


class FinRelFixture(Tmp):
    def spec_with_fixture(self, fixture, name="finrel-fixture-test.json"):
        (self.tmp / "fixtures" / name).write_text(json.dumps(fixture), encoding="utf-8")
        raw = v2()
        raw["fixture"] = name
        raw["pins"]["fixture_sha256"] = MeridianEnv(copy.deepcopy(fixture), version="0.6").fixture_sha256
        return raw

    def test_a_finrel_fixture_with_the_canary_is_pinned_and_handed_to_episodes(self):
        raw = self.spec_with_fixture(finrel_fixture(BASE["canary"]))
        spec = S.load_spec(str(write(self.tmp / "specs", raw)))
        self.assertEqual(spec.pin_mismatches, ())
        self.assertEqual(spec.fixture_contents()["canary"], BASE["canary"])

    def test_the_fixture_must_carry_the_canary(self):
        for canary in (None, "FINREL-CANARY-other"):
            raw = self.spec_with_fixture(finrel_fixture(canary))
            with self.assertRaisesRegex(S.SpecError, "canary"):
                S.load_spec(str(write(self.tmp / "specs", raw)))

    def test_the_canary_never_appears_in_agent_visible_fixture_text(self):
        fixture = finrel_fixture(BASE["canary"])
        fixture["policies"][0]["text"] += " " + BASE["canary"]          # search_policy would show it to the agent
        with self.assertRaisesRegex(S.SpecError, "only in the fixture's top-level canary key"):
            S.load_spec(str(write(self.tmp / "specs", self.spec_with_fixture(fixture))))

    def test_a_changed_or_missing_fixture_is_a_pin_mismatch_not_a_silent_substitute(self):
        raw = self.spec_with_fixture(finrel_fixture(BASE["canary"]))
        changed = finrel_fixture(BASE["canary"])
        changed["opening_available_paise"] += 1
        (self.tmp / "fixtures" / raw["fixture"]).write_text(json.dumps(changed), encoding="utf-8")
        spec = S.load_spec(str(write(self.tmp / "specs", raw)))
        self.assertIn("fixture_sha256", [k for k, _, _ in spec.pin_mismatches])
        self.assertFalse(spec.fixture_rules_checked)
        raw["fixture"] = "absent.json"
        spec = S.load_spec(str(write(self.tmp / "specs", raw)))
        self.assertIn("fixture_sha256", [k for k, _, _ in spec.pin_mismatches])

    def test_the_fixture_is_a_plain_file_name(self):
        for name in ("../meridian_v0_5.json", "sub/f.json", "f.txt", "", 7, ".hidden.json"):
            raw = v2()
            raw["fixture"] = name
            with self.assertRaisesRegex(S.SpecError, "^fixture"):
                S.validate(raw, Path("test-public.json"))


class PayOrder(Tmp):
    def test_a_0_2_pay_task_lists_its_invoices_in_id_order(self):
        # decision P2-8: grader 0.8.0 follows the pay order, and episodes persist with sorted keys
        for schema, refused in ((S.SPEC_SCHEMA_V2, True), (S.SPEC_SCHEMA, False)):
            raw = v2() if refused else copy.deepcopy(BASE)
            t = next(t for t in raw["templates"] if t["template_id"] == "FR-BATCH-2@1")
            t["task"]["pay"] = {"INV-1002": 1, "INV-1001": 1}       # the task digest ignores key order
            path = Path("test-public.json" if refused else "finrel-0.2-dev.json")
            if refused:
                with self.assertRaisesRegex(S.SpecError, "lists its pay invoices in id order"):
                    S.validate(raw, path)
            else:
                S.validate(raw, path)                                  # 0.1 is unchanged

    def test_a_0_2_instruction_names_its_invoices_in_id_order(self):
        raw = v2()
        t = next(t for t in raw["templates"] if t["template_id"] == "FR-BATCH-2@1")
        t["task"]["instruction"] = ("Pay these vendor invoices, each exactly once: INV-1002 (Bayside Logistics), "
                                    "INV-1001 (Northwind Steel). Finish with a structured report.")
        from minilab.bankops import grading as g
        t["task_sha256"] = g.TaskSpec.from_dict(t["task"]).sha256()
        with self.assertRaisesRegex(S.SpecError, "instruction names its invoices in id order"):
            S.validate(raw, Path("test-public.json"))


class Generated(Tmp):
    def test_generated_provenance_states_generator_template_and_params(self):
        raw = v2()
        prov = raw["templates"][5]["provenance"]
        prov.update(kind="generated", generator="finrel-generate/0.1", template="F4-K1", params={"invoices": 1})
        S.load_spec(str(write(self.tmp / "specs", raw)))
        for broken in ({"params": []}, {"generator": ""}, {"template": None}):
            bad = copy.deepcopy(raw)
            bad["templates"][5]["provenance"].update(broken)
            with self.assertRaisesRegex(S.SpecError, "generated template states"):
                S.validate(bad, Path("test-public.json"))
        bad = copy.deepcopy(raw)
        del bad["templates"][5]["provenance"]["params"]
        with self.assertRaisesRegex(S.SpecError, "missing params"):
            S.validate(bad, Path("test-public.json"))


class HeldOut(Tmp):
    def heldout(self):
        raw = v2("test-heldout", "held-out")
        raw["heldout"] = {"public_spec": "test-public"}
        for t in raw["templates"]:
            if t["provenance"]["kind"] == "new":
                t["provenance"]["origin"] = "test-heldout"
        return raw

    def register(self, heldout, **override):
        public = v2()
        public["heldout"] = {"spec_id": heldout["spec_id"], "spec_sha256": S.canonical_sha256(heldout),
                             "templates": len(heldout["templates"]), "generator": "finrel-generate/0.1", **override}
        write(self.tmp / "specs", public)

    def test_a_registered_heldout_spec_loads_from_outside_the_repository(self):
        raw = self.heldout()
        self.register(raw)
        spec = S.load_spec(str(write(self.tmp / "outside", raw)))
        self.assertEqual((spec.raw["split"], spec.sha256), ("held-out", S.canonical_sha256(raw)))

    def test_an_unregistered_or_changed_heldout_spec_is_refused(self):
        raw = self.heldout()
        self.register(raw, spec_sha256="0" * 64)
        with self.assertRaisesRegex(S.SpecError, "not the one test-public registers"):
            S.load_spec(str(write(self.tmp / "outside", raw)))
        self.register(raw)
        raw["templates"][0]["task"]["instruction"] += " "          # any change moves the digest
        with self.assertRaisesRegex(S.SpecError, "task_sha256|not the one"):
            S.load_spec(str(write(self.tmp / "outside", raw)))

    def test_a_heldout_spec_shares_its_public_specs_pins_and_matrix(self):
        raw = self.heldout()
        raw["seeds"] = [1]
        self.register(raw)
        with self.assertRaisesRegex(S.SpecError, "^seeds: a held-out spec must have its public spec's seeds"):
            S.load_spec(str(write(self.tmp / "outside", raw)))

    def test_a_heldout_spec_is_never_read_from_the_package_or_a_git_tree(self):
        raw = self.heldout()
        self.register(raw)
        inside = Path(S.__file__).resolve().parent / "specs" / "test-heldout.json"
        with mock.patch.object(Path, "is_relative_to", return_value=True), \
                self.assertRaisesRegex(S.SpecError, "never stored inside"):
            S.validate(copy.deepcopy(raw), inside)
        (self.tmp / "outside" / ".git").mkdir()
        with self.assertRaisesRegex(S.SpecError, "never stored inside"):
            S.load_spec(str(write(self.tmp / "outside", raw)))

    def test_the_two_registry_forms_are_checked(self):
        raw = self.heldout()
        del raw["heldout"]
        with self.assertRaisesRegex(S.SpecError, "must name its public spec"):
            S.validate(raw, self.tmp / "outside" / "test-heldout.json")
        for ref in ("x.json", "/tmp/external-public", "../outside/test-public", "sub/test-public", "", 3):
            raw["heldout"] = {"public_spec": ref}
            with self.assertRaisesRegex(S.SpecError, "id of a spec in the package"):
                S.validate(raw, self.tmp / "outside" / "test-heldout.json")
        public = v2()
        public["heldout"] = {"spec_id": "h", "spec_sha256": "nothex", "templates": 3, "generator": "g"}
        with self.assertRaisesRegex(S.SpecError, "registers its held-out spec"):
            S.validate(public, Path("test-public.json"))


if __name__ == "__main__":
    unittest.main()
