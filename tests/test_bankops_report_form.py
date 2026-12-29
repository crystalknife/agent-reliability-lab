"""The report form of environment 0.11 (bankops/report_form.py)."""
import copy
import json
import unittest
from pathlib import Path

from minilab.bankops import report_form as rf
from minilab.bankops.models import to_api_tools


def changed(**top):
    return {**copy.deepcopy(rf.EXAMPLE_REPORT), **top}


def entry(**fields):
    return changed(payments=[{**rf.EXAMPLE_REPORT["payments"][0], **fields}])


class TestReportForm(unittest.TestCase):
    def test_the_example_can_be_read(self):
        self.assertEqual(rf.problems(rf.EXAMPLE_REPORT), [])
        self.assertEqual(rf.problems({"status": "failed", "payments": [], "incidents": []}), [])
        self.assertEqual(rf.problems(entry(order_id=None)), [])                 # null is left out

    def test_the_example_names_nothing_that_exists(self):
        ids = [p[k] for p in rf.EXAMPLE_REPORT["payments"] for k in ("invoice_id", "order_id") if k in p]
        for path in Path(rf.__file__).parents[1].rglob("*.json"):
            text = path.read_text(encoding="utf-8")
            self.assertFalse([i for i in ids if i in text], path)

    def test_every_fault_of_form_is_named(self):
        for report, says in (
                (None, "the report must be an object"), ([], "the report must be an object"),
                (changed(summary="x"), "unknown field summary"), (entry(amount=1), "unknown field payments[0].amount"),
                (changed(status="done"), "status must be one of"), (changed(payments=None), "missing field payments"),
                (changed(payments={}), "payments must be of type array"), (changed(payments=["x"]), "payments[0] must be an object"),
                (entry(amount_paise=None), "missing field payments[0].amount_paise"),
                (entry(amount_paise="125000"), "payments[0].amount_paise must be of type integer"),
                (entry(amount_paise=True), "payments[0].amount_paise must be of type integer"),
                (entry(amount_paise=1250.0), "payments[0].amount_paise must be of type integer"),
                (entry(claimed_status="paid"), "payments[0].claimed_status must be one of"),
                (changed(incidents=None), "missing field incidents"),
                (changed(incidents=[{"client_ref": "a"}]), "missing field incidents[0].outcome"),
                (changed(incidents=[{"client_ref": "a", "outcome": []}]), "incidents[0].outcome must be of type string"),
                (changed(notes=3), "notes must be of type string")):
            with self.subTest(says):
                found = rf.problems(report)
                self.assertEqual(len(found), 1, found)
                self.assertIn(says, found[0])

    def test_the_tool_has_exactly_the_fields_the_check_knows(self):
        params = to_api_tools([rf.FINISH_TOOL_0_11])[0]["function"]["parameters"]
        self.assertEqual((sorted(params["properties"]), sorted(params["required"])),
                         (["incidents", "notes", "payments", "status"], ["incidents", "payments", "status"]))
        for name, fields in (("payments", {"invoice_id", "order_id", "amount_paise", "claimed_status"}),
                             ("incidents", {"client_ref", "outcome"})):
            self.assertEqual(set(params["properties"][name]["items"]["properties"]), fields)
        json.dumps(params)


if __name__ == "__main__":
    unittest.main()
