"""The review page's local HTTP service, on the server, token and request checks of `finbench.local_page`.

With the token: `GET /api/state`, `GET /api/episodes/next` or `/api/episodes/<its digest, or the start of it>`,
`GET /api/tasks/next` or `/api/tasks/<number>`, `GET /api/weights`; `POST /api/episodes`, `/api/tasks` and
`/api/weights` save one answer `{"item": ..., "value": ..., "note": "...", "replaces": null or the number of the
answer it corrects}`. 409: not the annotator's current answer, nothing was saved. 503: another process is writing to the
store, nothing was saved.
"""

from __future__ import annotations

import re
import sqlite3

from ..annotations.store import Conflict, RecordError
from ..local_page import LocalHandler, LocalServer
from .page import CSP, PAGE
from .session import EPISODE, Review

_EPISODE, _TASK = re.compile(rf"/api/episodes/(next|{EPISODE})"), re.compile(r"/api/tasks/(next|[0-9]{1,18})")


class ReviewServer(LocalServer):
    def __init__(self, addr, review: Review):
        super().__init__(addr, ReviewHandler)
        self.review = review


class ReviewHandler(LocalHandler):
    server_version = "FinRelReview/0.1"
    page, csp = PAGE, CSP
    post_routes = ("/api/episodes", "/api/tasks", "/api/weights")

    def _answer(self, view, *args):
        try:
            return self._json(200, view(*args))
        except RecordError as e:                      # our own fixed messages; nothing was saved
            return self._json(409 if isinstance(e, Conflict) else 400, {"error": str(e)})
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) and "busy" not in str(e):
                raise
            return self._json(503, {"error": "the store is busy (is an import running?): nothing was saved. Try again"})

    def api_get(self, path):
        if path == "/api/state":
            return self._answer(self.server.review.state)
        if path == "/api/weights":
            return self._answer(self.server.review.show, "weights")
        for kind, route, read in (("episodes", _EPISODE, str), ("tasks", _TASK, int)):
            item = route.fullmatch(path)
            if item is not None:
                return self._answer(self.server.review.show, kind, None if item[1] == "next" else read(item[1]))
        return self._not_found()

    def api_post(self, path, body):
        return self._answer(self.server.review.save, path.rsplit("/", 1)[1], body)
