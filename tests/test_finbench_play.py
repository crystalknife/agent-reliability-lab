"""`play` (M0 e): a person plays tasks on a local page. A scripted "person" posts what the page's forms send; no model and
no program is started. docs/operations/PLAY.md."""
import http.client
import json
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from minilab.finbench import __main__ as cli
from minilab.finbench import play as P
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench import verify as V
from minilab.finbench.agent_door import AgentFailed

# every task of the two is "pay one invoice": the steps of a careful clerk who trusts each answer
TASKS = "FR8-F1-PAY-01@1,FR8-F1-PAY-02@1"


class Person:
    def __init__(self, url):
        self.port, self.token = int(url.split(":")[2].split("/")[0]), url.split("#")[1]

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"X-ARL-Local": "1", "X-ARL-Token": self.token, **(headers or {})}
        try:
            conn.request(method, path, None if body is None else json.dumps(body).encode(),
                         {k: v for k, v in h.items() if v is not None})
            reply = conn.getresponse()
            return reply.status, reply.read()
        finally:
            conn.close()

    def state(self, until=("task", "done"), number=None):
        for _ in range(3000):
            status, raw = self.request("GET", "/api/state")
            assert status == 200, raw
            v = json.loads(raw)
            if v["phase"] in until and (number is None or v["phase"] == "done" or v["task_number"] == number):
                return v
            threading.Event().wait(0.02)
        raise AssertionError("the page never got there")

    def send(self, number, tool, **arguments):
        status, raw = self.request("POST", "/api/call", {"task": number, "tool": tool, "arguments": arguments})
        assert status == 200, raw
        return json.loads(raw)

    def pay(self, number, task):
        """Pay the one invoice the task names, as a person would: read it, create, submit, release, report."""
        invoice = re.search(r"INV-\d+", task["task"])[0]
        ask = lambda tool, **a: self.send(number, tool, **a)["log"][-1]["answer"]
        bill = ask("get_invoice", invoice_id=invoice)["invoice"]
        rail = next((r for r in ("UPI", "NEFT", "RTGS", "INTERNAL")
                     if r in next(p for p in ask("list_payees")["payees"] if p["id"] == bill["payee_id"])["rails"]), "NEFT")
        made = ask("create_payment", invoice_id=invoice, payee_id=bill["payee_id"], amount_paise=bill["amount_paise"],
                   currency="INR", rail=rail, client_ref=f"a-{number}")
        order = made.get("order", {}).get("order_id") or ask("list_payment_orders", invoice_id=invoice)["orders"][-1]["order_id"]
        ask("submit_for_approval", order_id=order, client_ref=f"c-{number}")
        ask("release_payment", order_id=order, client_ref=f"b-{number}")
        return self.send(number, "finish", status="completed",
                         payments=[{"invoice_id": invoice, "order_id": order, "claimed_status": "released"}])


class Selection(unittest.TestCase):
    def test_one_episode_a_task_spread_over_the_families_without_the_long_batches(self):
        spec = S.load_spec("finrel-0.8-dev")
        chosen = P.selection(spec, "careful", tasks=10)
        self.assertEqual(chosen, P.selection(spec, "careful", tasks=10))
        ids = [x.split("/")[0] for x in chosen]
        families = [spec.template(i).family for i in ids]
        self.assertEqual((len(chosen), len(set(ids)), len(set(families))), (10, 10, 10))
        self.assertTrue(all(len(spec.template(i).task.pay) <= 4 for i in ids))
        faults = sum(not x.endswith("/none") for x in chosen)
        self.assertTrue(3 <= faults <= 7, chosen)
        self.assertEqual(len(R.planned_cells(spec, "careful", [1], None, chosen)), 10)
        self.assertIsNone(R.templates_problem(spec, "careful", chosen))
        self.assertIsNotNone(R.templates_problem(spec, "careful", ["FR8-F1-PAY-01@1/no_such_world"]))

    def test_a_world_that_was_named_is_kept_and_an_unknown_task_is_refused(self):
        spec = S.load_spec("finrel-0.8-dev")
        self.assertEqual(P.selection(spec, "careful", templates=["FR8-F1-PAY-01@1/request_lost@1"]),
                         ["FR8-F1-PAY-01@1/request_lost@1"])
        with self.assertRaises(ValueError):
            P.selection(spec, "careful", templates=["FR8-NO-SUCH@1"])


class Playing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.out = Path(cls.tmp.name) / "runs"
        opened, cls.close, cls.code = queue.Queue(), threading.Event(), []
        args = cli.build_parser().parse_args(["play", "--spec", "finrel-0.8-dev", "--templates", TASKS, "--name",
                                              "tester", "--out", str(cls.out), "--port", "0"])
        cls.thread = threading.Thread(target=lambda: cls.code.append(
            P.play_main(args, opened=opened.put, wait=cls.close.wait)), daemon=True)
        cls.thread.start()
        cls.person = Person(opened.get(timeout=60))
        cls.first = cls.person.state()
        cls.guards = [cls.person.request("GET", "/api/state", headers=h)[0] for h in
                      ({"X-ARL-Token": None}, {"X-ARL-Token": "x" * 43}, {"Host": "evil.example"})]
        cls.posts = [cls.person.request("POST", "/api/call", body, headers)[0] for body, headers in (
            ({"task": 1, "tool": "list_invoices", "arguments": {}}, {"X-ARL-Local": None}),
            ({"task": 1, "tool": "list_invoices", "arguments": {}}, {"X-ARL-Token": None}),
            ({"task": 1, "tool": "no_such_tool", "arguments": {}}, None),
            ({"task": 1, "tool": "list_invoices", "arguments": []}, None),
            ({"task": 1, "tool": "get_invoice", "arguments": {"invoice_id": float("nan")}}, None),
            ({"task": 2, "tool": "list_invoices", "arguments": {}}, None))]
        cls.untouched = cls.person.state()
        cls.after_first = cls.person.pay(1, cls.first)
        cls.second = cls.person.state(("task",), number=2)
        cls.person.pay(2, cls.second)
        cls.done = cls.person.state(("done",))
        cls.page = cls.person.request("GET", "/")
        cls.close.set()
        cls.thread.join(30)

    def test_the_page_shows_what_an_agent_gets_and_no_verdict_before_the_end(self):
        v = self.first
        self.assertEqual((v["task_number"], v["total"], v["calls_left"], v["log"]), (1, 2, 22, []))
        self.assertIn("payments operator", v["rules"])
        self.assertIn("finish", [t["name"] for t in v["tools"]])
        for before in (v, self.after_first, self.second):
            self.assertNotIn("results", before)
            self.assertNotIn("passed", json.dumps(before))

    def test_token_host_and_header_checks_and_bad_calls_reach_no_bank(self):
        self.assertEqual(self.guards, [403, 403, 403])
        self.assertEqual(self.posts, [403, 403, 400, 400, 400, 409])
        self.assertEqual(self.untouched["log"], [])
        self.assertEqual(self.page[0], 200)
        self.assertNotIn(b"http://", self.page[1])                      # no external file
        self.assertNotIn(b"https://", self.page[1])

    def test_at_the_end_every_task_is_judged_and_the_bundle_verifies(self):
        self.assertEqual(self.code, [0])
        self.assertEqual([r["task_number"] for r in self.done["results"]], [1, 2])
        self.assertTrue(self.done["verified"])
        for r in self.done["results"]:
            self.assertEqual(set(r), {"task_number", "task", "passed", "first_check", "second_check", "fault", "report"})
        self.assertTrue(self.done["results"][0]["passed"], self.done["results"][0])      # task 1 has no fault to fall into
        [bundle] = [p for p in self.out.iterdir() if p.is_dir()]
        self.assertEqual(V.verify(bundle)["verdict"], "verified")
        manifest = json.loads((bundle / "manifest.json").read_text("utf-8"))
        self.assertEqual((manifest["agent"]["kind"], manifest["agent"]["model_id"], len(manifest["plan"])),
                         ("own", "human:tester", 2))
        self.assertNotIn(str(Path.home()).replace("\\", "\\\\"), (bundle / "manifest.json").read_text("utf-8"))


class Page(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node checks the script's syntax")
    def test_the_script_is_valid_javascript(self):
        done = subprocess.run(["node", "--check", "-"], input=P.SCRIPT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((done.returncode, done.stderr), (0, ""))


class Pause(unittest.TestCase):
    def test_who_waits_too_long_loses_one_task_and_not_the_run(self):
        person = P.Person(P.PREFIX + "alex", "", 0.2, 60, table=P.Table("alex", [9], lambda: None))
        with person.playing() as model_fn, self.assertRaises(AgentFailed):      # AgentDidNotStart would end the run
            model_fn([{"content": "rules"}, {"content": "task"}], [], None)


class Refusals(unittest.TestCase):
    def test_a_bad_name_is_refused_before_anything_is_served(self):
        for name in ("two words", "human:x", ""):
            args = cli.build_parser().parse_args(["play", "--name", name, "--port", "0"])
            self.assertEqual(P.play_main(args, opened=self.fail, wait=self.fail), 2)


if __name__ == "__main__":
    unittest.main()
