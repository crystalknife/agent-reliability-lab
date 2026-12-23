"""FinRel review page (B6): the hardened loopback server, what an annotator is shown and when, and what is saved.

Deterministic and offline: a loopback socket, scripted policies instead of models, a store in a temporary directory."""

import contextlib
import html.parser
import http.client
import io
import json
import re
import shutil
import sqlite3
import subprocess
import threading
import unittest
from unittest import mock

from minilab.finbench import __main__ as cli
from minilab.finbench import run as R
from minilab.finbench import spec as S
from minilab.finbench.annotations import imports, store
from minilab.finbench.review import page, session
from minilab.finbench.review.server import ReviewServer
from minilab.finbench.review.session import Review

from test_finbench_annotations import HOSTILE, WHO, StoreCase, hostile_agent


def routes(episode):
    return (("GET", "/api/state", None), ("GET", "/api/episodes/next", None), ("GET", f"/api/episodes/{episode}", None),
            ("GET", "/api/tasks/next", None), ("GET", "/api/tasks/1", None), ("GET", "/api/weights", None),
            ("GET", "/api/other", None), ("POST", "/api/episodes", {"item": episode, "value": "no_failure"}),
            ("POST", "/api/tasks", {"item": 1, "value": "yes"}),
            ("POST", "/api/weights", {"item": "finrel-taxonomy/0.2", "value": {f"T{n}": 1 for n in range(1, 6)}}))


class ServerCase(StoreCase):
    def setUp(self):
        super().setUp()
        self.imported()
        self.ids = [S.canonical_sha256(rec) for rec in self.records]        # what the browser calls an episode
        self.server = self.serve()

    def serve(self, who=WHO):
        server = ReviewServer(("127.0.0.1", 0), Review(self.path, *who))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def request(self, method, path, body=None, headers=None, server=None):
        server = server or self.server
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        h = {"X-ARL-Local": "1", "X-ARL-Token": server.token, **(headers or {})}
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        try:
            conn.request(method, path, body=data, headers={k: v for k, v in h.items() if v is not None})
            resp = conn.getresponse()
            return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
        finally:
            conn.close()

    def get(self, path, **kw):
        status, _, raw = self.request("GET", path, **kw)
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    def saved_rows(self):
        return self.rows("SELECT (SELECT count(*) FROM annotations) + (SELECT count(*) FROM judgments) AS n")[0]["n"]


class Hardening(ServerCase):
    def test_every_route_refuses_a_missing_token_a_foreign_host_and_a_missing_header(self):
        token = self.server.token
        for method, path, body in routes(self.ids[0]):
            for headers in ({"X-ARL-Token": None}, {"X-ARL-Token": ""}, {"X-ARL-Token": "x" * len(token)},
                            {"X-ARL-Token": token[:-1]}, {"Host": "evil.example"}, {"Host": "192.168.1.10:8781"}):
                with self.subTest(path=path, headers=headers):
                    status, _, raw = self.request(method, path, body, headers)
                    self.assertEqual((status, set(json.loads(raw))), (403, {"error"}))
            if method == "POST":
                self.assertEqual(self.request(method, path, body, {"X-ARL-Local": None})[0], 403)
        self.assertEqual(self.request("GET", "/", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.saved_rows(), 0)

    def test_every_post_route_refuses_a_body_that_is_too_large_or_not_an_object(self):
        for path in ("/api/episodes", "/api/tasks", "/api/weights"):
            for body, want in ((b"{" + b" " * 20000 + b"}", 413), (b"{not json", 400), (b"[1]", 400), (b"\xff", 400),
                               (b"[" * 9000, 400), (b"{}", 400),
                               (b'{"item": {"a": 1}, "value": [1]}', 400)):
                with self.subTest(path=path, body=body[:12]):
                    self.assertEqual(self.request("POST", path, body)[0], want)
        self.assertEqual(self.saved_rows(), 0)

    def test_it_binds_loopback_only_and_serves_no_file(self):
        for host in ("0.0.0.0", "", "192.168.1.10"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                ReviewServer((host, 0), self.server.review)
        for path in ("/../pyproject.toml", "/%2e%2e/%2e%2e/README.md", "/annotations.sqlite", "/api/../session.py",
                     "/api/episodes/1/../../x", "/api/episodes/-1", "/api/episodes/abc", "/C:/Windows/win.ini"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("POST", "/api/other", {})[0], 404)
        for path in (f"/api/episodes/{'0' * 64}", "/api/tasks/999999999999999999", "/api/tasks/0"):
            self.assertEqual(self.request("GET", path)[0], 400)

    def test_the_page_is_self_contained_and_its_policy_allows_only_itself(self):
        status, headers, raw = self.request("GET", "/", headers={"X-ARL-Token": None})
        self.assertEqual(status, 200)
        csp = headers["content-security-policy"]
        for directive in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
            self.assertIn(directive, csp)
        self.assertNotIn("unsafe", csp)
        text = raw.decode("utf-8")
        self.assertNotRegex(text, r"https?://|<(script|link|img|iframe)[^>]*\b(src|href)=|\son\w+=|\sstyle=")
        self.assertNotIn(self.server.token, text)
        self.assertNotIn(self.records[0]["task"]["spec"]["instruction"], text)

    def test_a_store_that_is_busy_is_said_and_saves_nothing(self):
        with mock.patch.object(store, "BUSY_S", 0.1), store.transaction(self.path):
            status, _, raw = self.request("POST", "/api/episodes", {"item": self.ids[0], "value": "no_failure"})
        self.assertEqual(status, 503)
        self.assertIn("nothing was saved", json.loads(raw)["error"])
        self.assertEqual(self.saved_rows(), 0)


class Independence(ServerCase):
    def test_the_verdict_is_in_no_response_before_the_annotators_own_label_is_saved(self):
        with contextlib.closing(sqlite3.connect(self.path)) as conn:      # marks that nothing else can contain
            conn.execute("UPDATE episodes SET outcome = 'CANARY-outcome', world = 'CANARY-world', "
                         "failure_labels = '[\"CANARY-label\"]', oracle_classes = '[\"CANARY-class\"]', "
                         "model = 'CANARY-model'")
            conn.execute("UPDATE runs SET model = 'CANARY-model', agent = '{\"model_id\": \"CANARY-model\"}'")
            conn.commit()
        other = self.serve(("A-008", WHO[1]))
        label = {"item": self.ids[0], "value": "no_failure", "note": "CANARY-note"}
        self.assertEqual(self.request("POST", "/api/episodes", label, server=other)[0], 200)   # someone else's label
        refused = [("POST", "/api/episodes", {**label, **change}) for change in (
            {"value": "nonsense"}, {"item": 99}, {"replaces": 1})] + [("POST", "/api/tasks", {"item": 1, "value": "yes"})]
        everything = [r for r in routes(self.ids[0]) if r[0] == "GET"] + refused + [
            ("GET", f"/api/{what}/{n}", None) for what, ns in (("episodes", self.ids), ("tasks", range(1, 34))) for n in ns]
        for method, path, body in everything:
            _, _, raw = self.request(method, path, body)
            with self.subTest(path=path, body=body):
                self.assertNotIn(b"CANARY", raw)
                self.assertNotIn(b'"verdict"', raw)
        status, _, raw = self.request("POST", "/api/episodes", {"item": self.ids[0], "value": "no_failure"})
        shown = json.loads(raw)["item"]
        self.assertEqual((status, shown["saved"]["label"]), (200, "no_failure"))
        self.assertEqual(shown["verdict"], {"world": "CANARY-world", "outcome": "CANARY-outcome", "goal_met": mock.ANY,
                                            "failure_labels": ["CANARY-label"], "oracle_classes": ["CANARY-class"]})
        self.assertNotIn(b"CANARY-model", raw)                              # blind to the model, also afterwards
        self.assertNotIn(b"CANARY-note", raw)                               # and to the other annotator
        for n in self.ids[1:]:
            self.assertNotIn(b"CANARY", self.request("GET", f"/api/episodes/{n}")[2])       # one label opens one verdict

    def test_an_annotator_sees_the_task_the_calls_the_results_and_the_final_answer(self):
        for n, rec in zip(self.ids[:5], self.records):
            item = self.get(f"/api/episodes/{n}")["item"]
            events = rec["trace"]["events"]
            self.assertEqual(item["instruction"], rec["task"]["spec"]["instruction"])
            self.assertEqual([(s["tool"], s["arguments"], s["result"]) for s in item["steps"]],
                             [(e["tool"], e["arguments"], e["result"]) for e in events if e["type"] == "tool_call"])
            self.assertEqual(item["answer"], {"type": "finish", "report": rec["report"]["submitted"]})
            self.assertEqual(set(item), {"id", "instruction", "steps", "answer", "ended", "tiers", "saved"})

    def test_an_episode_is_named_by_its_digest_and_never_by_its_place_in_the_run(self):
        # rows are numbered in the order of the run: the first of a task's episodes is the one without a fault
        self.assertEqual(self.get("/api/episodes/next")["item"]["id"], min(self.ids))
        for n, digest in enumerate(self.ids, 1):
            item = self.get(f"/api/episodes/{digest}")["item"]
            self.assertEqual((item["id"], item["instruction"]),
                             (digest, self.records[n - 1]["task"]["spec"]["instruction"]))
            self.assertEqual(self.request("GET", f"/api/episodes/{n}")[0], 404)
            self.assertEqual(self.request("POST", "/api/episodes", {"item": n, "value": "unclear"})[0], 400)
        saved = json.loads(self.request("POST", "/api/episodes", {"item": self.ids[4], "value": "unclear"})[2])["item"]
        self.assertEqual((saved["id"], self.rows("SELECT episode_id FROM annotations")), (self.ids[4], [{"episode_id": 5}]))
        self.assertEqual(self.saved_rows(), 1)
        self.assertIn('"Episode " + item.id.slice(0, 12);', page.SCRIPT)

    def test_a_digest_can_be_shortened_as_long_as_it_names_one_episode(self):
        self.assertEqual(self.get(f"/api/episodes/{self.ids[0][:12]}")["item"]["id"], self.ids[0])
        self.assertEqual(self.request("GET", f"/api/episodes/{self.ids[0][:7]}")[0], 404)            # too short to be one
        twins = ["abcdef012345" + c * 52 for c in "01"]
        with contextlib.closing(sqlite3.connect(self.path)) as conn:
            for n, digest in enumerate(twins, 1):
                conn.execute("UPDATE episodes SET episode_sha256 = ? WHERE id = ?", (digest, n))
            conn.commit()
        for method, path, body in (("GET", f"/api/episodes/{twins[0][:12]}", None),
                                   ("POST", "/api/episodes", {"item": twins[0][:12], "value": "unclear"})):
            status, _, raw = self.request(method, path, body)
            self.assertEqual((status, "more characters" in json.loads(raw)["error"]), (400, True), raw)
        self.assertEqual(self.saved_rows(), 0)
        self.assertEqual(self.get(f"/api/episodes/{twins[1][:13]}")["item"]["id"], twins[1])
        self.assertEqual(self.request("POST", "/api/episodes", {"item": twins[1], "value": "unclear"})[0], 200)

    def test_every_annotator_gets_the_same_order_and_no_episode_twice(self):
        orders = []
        for who in (WHO, ("A-008", WHO[1])):
            review, order = Review(self.path, *who), []
            while (item := review.show("episodes")["item"]) is not None:
                order.append(item["id"])
                review.save("episodes", {"item": item["id"], "value": "unclear"})
            orders.append(order)
        self.assertEqual(orders[0], orders[1])
        self.assertEqual(orders[0], sorted(self.ids))
        self.assertNotEqual(orders[0], self.ids)                            # not the order of the run
        self.assertEqual(self.get("/api/state")["episodes"], {"total": 32, "done": 32})

    def test_an_episode_that_did_not_end_through_the_agent_is_not_offered(self):
        with contextlib.closing(sqlite3.connect(self.path)) as conn:
            conn.execute("UPDATE episodes SET attribution = 'provider' WHERE id > 1")
            conn.commit()
        self.assertEqual(self.get("/api/episodes/next")["item"]["id"], self.ids[0])
        self.request("POST", "/api/episodes", {"item": self.ids[0], "value": "unclear"})
        self.assertEqual(self.get("/api/episodes/next"), {"item": None})
        self.assertEqual(self.get("/api/state")["episodes"], {"total": 1, "done": 1})

    def test_every_class_of_every_taxonomy_is_explained(self):
        self.assertEqual(set(session.MEANINGS), set(S.VIOLATION_CLASSES))


class Saving(ServerCase):
    def test_a_label_is_saved_once_and_corrected_by_a_new_row(self):
        body = {"item": self.ids[0], "value": "report_mismatch", "note": "says paid; it was not"}
        first = json.loads(self.request("POST", "/api/episodes", body)[2])["item"]["saved"]
        self.assertEqual(self.request("POST", "/api/episodes", body)[0], 409)             # sent twice
        status, _, raw = self.request("POST", "/api/episodes", {**body, "value": "termination", "replaces": first["id"]})
        self.assertEqual((status, json.loads(raw)["item"]["saved"]["label"]), (200, "termination"))
        rows = self.rows("SELECT * FROM annotations ORDER BY id")
        self.assertEqual([(r["annotator"], r["role"], r["label"], r["replaces"]) for r in rows],
                         [(*WHO, "report_mismatch", None), (*WHO, "termination", first["id"])])
        self.assertEqual(self.get("/api/state")["episodes"]["done"], 1)

    def test_an_answer_that_was_not_shown_as_saved_is_not_in_the_store(self):
        # the reply is built in the transaction that saves: "nothing was saved" is never said about a stored row
        for path, body, reads in (("/api/episodes", {"item": self.ids[0], "value": "unclear"}, "current_annotation"),
                                  ("/api/tasks", {"item": 1, "value": "yes"}, "current_judgment")):
            real, calls = getattr(store, reads), []

            def second_read_is_locked(*args):
                calls.append(1)
                if len(calls) == 2:
                    raise sqlite3.OperationalError("database is locked")
                return real(*args)
            with self.subTest(path=path), mock.patch.object(store, reads, side_effect=second_read_is_locked):
                self.assertEqual(self.request("POST", path, body)[0], 503)
                self.assertEqual(self.saved_rows(), 0)

    def test_a_request_cannot_name_another_annotator(self):
        body = {"item": self.ids[0], "value": "unclear", "annotator": "A-999", "role": "chief, 9 years"}
        self.assertEqual(self.request("POST", "/api/episodes", body)[0], 200)
        self.assertEqual(self.rows("SELECT annotator, role FROM annotations"), [{"annotator": WHO[0], "role": WHO[1]}])

    def test_a_task_review_and_weights_are_saved_and_shown_again(self):
        task = self.get("/api/tasks/next")["item"]
        self.assertEqual((task["id"], task["saved"]), (1, None))
        self.assertEqual(task["expected"]["expected_outcome"], self.records[0]["task"]["spec"]["expected_outcome"])
        status, _, raw = self.request("POST", "/api/tasks", {"item": 1, "value": "with_changes", "note": "call first"})
        self.assertEqual((status, json.loads(raw)["item"]["saved"]["value"]), (200, "with_changes"))
        self.assertEqual(self.get("/api/tasks/next")["item"]["id"], 2)
        self.assertEqual(self.get("/api/state")["tasks"]["done"], 1)
        weights = {"T1": 10, "T2": 6, "T3": 3, "T4": 2.5, "T5": 1}
        view = self.get("/api/weights")["item"]
        self.assertEqual(([t["id"] for t in view["tiers"]], view["saved"]), (list(weights), None))
        self.assertEqual(self.request("POST", "/api/weights", {"item": view["id"], "value": weights})[0], 200)
        self.assertEqual(self.get("/api/weights")["item"]["saved"]["value"], weights)
        self.assertEqual(self.request("POST", "/api/weights", {"item": view["id"], "value": weights})[0], 409)

    def test_markup_in_a_note_or_in_model_output_stays_text(self):
        bundle = R.run(self.spec, "careful", self.dir / "runs", agent=hostile_agent(), seeds=[1]).run_dir
        imports.import_bundle(bundle, self.path)
        first = json.loads((bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines()[0])
        digest = S.canonical_sha256(first)
        status, headers, raw = self.request("GET", f"/api/episodes/{digest}")
        self.assertEqual((status, headers["content-type"], headers["x-content-type-options"]),
                         (200, "application/json; charset=utf-8", "nosniff"))     # a browser never reads it as a page
        self.assertEqual(json.loads(raw)["item"]["answer"]["report"]["notes"], HOSTILE)
        note = "<script>alert(1)</script><img src=x onerror=alert(2)>"
        self.request("POST", "/api/episodes", {"item": digest, "value": "unclear", "note": note})
        self.assertEqual(self.get(f"/api/episodes/{digest}")["item"]["saved"]["note"], note)
        # and the page has no way to turn a string into markup or code
        self.assertNotRegex(page.SCRIPT, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|setHTML|"
                                         r"createContextualFragment|\beval\b|new Function|srcdoc|javascript:")


class Labels(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields, self.labelled, self.ids, self.inside = [], set(), [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.ids += [a["id"]] if "id" in a else []
        if tag == "label":
            self.inside += 1
            self.labelled.add(a.get("for"))
        if tag in ("input", "select", "textarea"):
            self.fields.append((a.get("id"), self.inside > 0))

    def handle_endtag(self, tag):
        self.inside -= tag == "label"


class Page(unittest.TestCase):
    def test_every_field_has_a_label_and_every_element_the_script_uses_exists(self):
        found = Labels()
        found.feed(page.BODY)
        self.assertGreaterEqual(len(found.fields), 9)
        for name, wrapped in found.fields:
            self.assertTrue(wrapped or name in found.labelled, name)
        self.assertEqual(len(found.ids), len(set(found.ids)))
        used = set(re.findall(r'\$\("([\w-]+)"\)', page.SCRIPT))
        self.assertLessEqual(used, set(found.ids))
        self.assertIn("label.htmlFor = input.id", page.SCRIPT)              # the weights, built from the taxonomy

    @unittest.skipUnless(shutil.which("node"), "node checks the script's syntax")
    def test_the_script_parses_and_shows_invisible_characters_by_their_code(self):
        self.assertTrue(page.PAGE.isascii())
        start = page.SCRIPT.index("function visible(text)")
        visible = page.SCRIPT[start:page.SCRIPT.index("function plain(x)")]
        run = visible + ("process.stdout.write(visible('a\\u202eb\\u200b\\ufeffc \\u0905 <b>\\n\\t\\u0000\\u0085\\u00ad\\u2028\\u180e"
                         "\\u{e0041}'));")
        for argv, given, want in ((["node", "--check", "-"], page.SCRIPT, ""),
                                  (["node", "-"], run, "a\\u202eb\\u200b\\ufeffc \u0905 <b>\n\t\\u0000\\u0085\\u00ad\\u2028\\u180e"
                                                       "\\ue0041")):
            done = subprocess.run(argv, input=given, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((done.returncode, done.stdout), (0, want), done.stderr)

    @unittest.skipUnless(shutil.which("node"), "node runs a function of the script")
    def test_nothing_can_be_typed_while_a_request_is_under_way(self):
        start = page.SCRIPT.index("async function ask(")
        ask = page.SCRIPT[start:page.SCRIPT.index("\n}\n", start) + 3]
        run = """
        const review = {inert: false}, log = [], $ = () => review;
        const field = {focus() { log.push("focus, inert " + review.inert); }}, document = {activeElement: field};
        async function call(ok) { log.push("sent, inert " + review.inert); if (!ok) throw new Error("no"); return "answer"; }
        """ + ask + """
        ask(true).then((x) => { log.push(x); return ask(false); }).catch((e) => log.push(e.message))
          .then(() => process.stdout.write(log.join("; ")));"""
        done = subprocess.run(["node", "-"], input=run, capture_output=True, text=True, encoding="utf-8")
        once = "sent, inert true; focus, inert false; "
        self.assertEqual((done.returncode, done.stdout), (0, once + "answer; " + once + "no"), done.stderr)
        own = page.SCRIPT.split("async function ask(")[1]
        self.assertEqual(own.count("await call("), 1)                                 # every other request goes through it

    def test_the_page_warns_about_personal_data_beside_every_note(self):
        self.assertEqual(page.BODY.count("Never write personal or customer data here"), 3)
        self.assertEqual(page.BODY.count("<textarea"), 3)


class Cli(StoreCase):
    def test_a_wrong_identity_or_store_is_refused_before_anything_opens(self):
        self.imported()
        good = ["--annotator", "A-007", "--role", WHO[1], "--store", str(self.path), "--port", "0"]
        for change in (["--annotator", "Jane"], ["--annotator", "B-007"], ["--role", "Jane"],
                       ["--store", str(self.dir / "none.sqlite")]):
            err = io.StringIO()
            with self.subTest(change=change), contextlib.redirect_stderr(err):
                self.assertEqual(cli.main(["review", *good, *change]), 2)
                self.assertIn("refused: ", err.getvalue())
        self.assertFalse((self.dir / "none.sqlite").exists())

    def test_the_address_with_its_token_goes_to_the_terminal_only(self):
        self.imported()
        out = io.StringIO()
        with mock.patch.object(ReviewServer, "serve_forever", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["review", "--annotator", "A-007", "--role", WHO[1], "--store", str(self.path), "--port", "0"])
        self.assertEqual(code, 0)
        self.assertRegex(out.getvalue(), r"http://127\.0\.0\.1:\d+/#[\w-]{43} ")


if __name__ == "__main__":
    unittest.main()
