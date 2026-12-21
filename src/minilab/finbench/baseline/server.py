"""The console's local HTTP service: one page and three API routes over one `Session`.

Security posture (that of `minilab.live.server`, whose hardened request handling it reuses):
- no authentication, so it binds 127.0.0.1 only and refuses any other address;
- a request whose Host header is not a loopback name is refused (DNS rebinding);
- no CORS headers, and every POST needs the custom `X-ARL-Local: 1` header, which another site's page cannot send
  without a preflight this server never grants;
- no file is served from disk: `/` is the one in-memory page, every other path is 404, so no path can traverse;
- the page's Content Security Policy allows its own inline script and style (by digest) and connections to this
  server only, and refuses framing;
- `Session.view()` is the only data served: never a grade, an expectation, an oracle class, a spec or template id or
  the split. Grading happens server-side at the finish and goes only to the owner's record store.

Routes: `GET /` (the page), `GET /api/state`, `POST /api/start` `{"consent": true}`, `POST /api/act`
`{"tool": ..., "arguments": {...}}`.
"""

from __future__ import annotations

import json
import os
import socket
from http.server import ThreadingHTTPServer

from ...live.server import MAX_BODY, Handler
from .page import CSP, PAGE
from .session import ActionRefused, Session

BIND = "127.0.0.1"


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"        # see LiveServer: on Windows a second bind must not share the port

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows only
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, addr, session: Session):
        if addr[0] != BIND:
            raise ValueError(f"refusing to bind {addr[0]!r}: the console has no authentication and binds {BIND} only")
        super().__init__(addr, ConsoleHandler)
        self.session = session


class ConsoleHandler(Handler):
    server_version = "FinRelBaselineConsole/0.1"

    def _get(self):
        if not self._host_ok():
            return self._json(403, {"error": "forbidden host"})
        path = self._target().path
        if path == "/":
            return self._page()
        if path == "/api/state":
            return self._json(200, self.server.session.view())
        return self._not_found()

    def _post(self):
        if not self._host_ok():
            return self._reject(403, {"error": "forbidden host"})
        path = self._target().path
        if path not in ("/api/start", "/api/act"):
            return self._reject(404, {"error": "not found"})
        if self.headers.get("X-ARL-Local") != "1":
            return self._reject(403, {"error": "missing X-ARL-Local header"})
        n = self._content_length()
        if n is None:
            return self._reject(400, {"error": "bad request"})
        if n > MAX_BODY:
            return self._reject(413, {"error": "body too large"})
        raw = self._read_body(n)
        if raw is None:
            self.close_connection = True
            return self._json(408, {"error": "request body incomplete"})
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise TypeError("body must be a JSON object")
        except (ValueError, TypeError):
            self.close_connection = True
            return self._json(400, {"error": "bad request: the body must be a JSON object"})
        session = self.server.session
        try:
            view = (session.start(consent=body.get("consent")) if path == "/api/start"
                    else session.act(body.get("tool"), body.get("arguments", {})))
        except ActionRefused as e:                    # our own fixed messages; nothing reached the environment
            return self._json(400, {"error": str(e)})
        return self._json(200, view)

    def _page(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGE)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(PAGE)
