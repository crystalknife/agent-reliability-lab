"""The console's local HTTP service: one page and three API routes over one `Session`.

The server, its token and its request checks are `finbench.local_page`'s (see there for the security posture). Here:
`Session.view()` is the only data served: never a grade, an expectation, an oracle class, a spec or template id or the
split, and after the attempt ends, none of the attempt's data. Grading happens server-side at the finish and goes only to
the owner's record store.

Routes: `GET /` (the page; it holds no attempt data and asks for the token when the URL has none), and with the token
`GET /api/state`, `POST /api/start` `{"consent": true}`, `POST /api/act` `{"tool": ..., "arguments": {...}, "turn": n}`
(409 for a stale or repeated turn, which is not applied).
"""

from __future__ import annotations

from ..local_page import BIND, LocalHandler, LocalServer
from .page import CSP, PAGE
from .session import ActionRefused, Session, StaleTurn

__all__ = ("BIND", "ConsoleServer")


class ConsoleServer(LocalServer):
    def __init__(self, addr, session: Session):
        super().__init__(addr, ConsoleHandler)
        self.session = session


class ConsoleHandler(LocalHandler):
    server_version = "FinRelBaselineConsole/0.1"
    page, csp = PAGE, CSP
    post_routes = ("/api/start", "/api/act")

    def api_get(self, path):
        return self._json(200, self.server.session.view()) if path == "/api/state" else self._not_found()

    def api_post(self, path, body):
        session = self.server.session
        try:
            view = (session.start(consent=body.get("consent")) if path == "/api/start"
                    else session.act(body.get("tool"), body.get("arguments", {}), body.get("turn")))
        except ActionRefused as e:                    # our own fixed messages; nothing reached the environment
            return self._json(409 if isinstance(e, StaleTurn) else 400, {"error": str(e)})
        return self._json(200, view)
