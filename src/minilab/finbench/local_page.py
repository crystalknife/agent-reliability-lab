"""What FinRel's local pages share: the baseline console (B3) and the review page (B6). One hardened server, one way to
build a page, and the page's own request code. The server also carries the address of a tester's own agent (`agent_door`).

Security posture (that of `minilab.live.server`, whose hardened request handling it reuses, plus a session token):
- it binds 127.0.0.1 only and refuses any other address;
- a request whose Host header is not a loopback name is refused (DNS rebinding);
- a random token per server (`secrets.token_urlsafe(32)`) is printed only to the owner's terminal, in the URL's
  fragment (`http://127.0.0.1:<port>/#<token>`), which browsers never send to a server. The page reads it and sends it
  as `X-ARL-Token` on every API request; every API route refuses a request without it (403), compared in constant
  time. So loopback reach alone does not get another local program or account the data;
- no CORS headers, and every POST also needs `X-ARL-Local: 1`: custom headers that another site's page cannot send
  without a preflight this server never grants;
- no file is served from disk: `/` is the one in-memory page, every other path is 404, so no path can traverse;
- the page's Content Security Policy allows its own inline script and style (by digest) and connections to this
  server only, and refuses framing.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import socket
import socketserver
from http.server import ThreadingHTTPServer
from typing import Any, Dict, Tuple

from ..live.server import MAX_BODY, Handler

BIND = "127.0.0.1"


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"        # see LiveServer: on Windows a second bind must not share the port

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows only
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)     # HTTPServer's also asks the network for this machine's name: seconds, on some
        self.server_name, self.server_port = self.server_address[:2]

    def __init__(self, addr, handler, closed_network: bool = False):
        # `closed_network` is for `bank` alone, whose only neighbour in its containers' network is the agent (P4)
        if addr[0] != BIND and not closed_network:
            raise ValueError(f"refusing to bind {addr[0]!r}: this server has no authentication and binds {BIND} only")
        super().__init__(addr, handler)
        self.token = secrets.token_urlsafe(32)

    def serve_until_ctrl_c(self) -> None:
        try:
            self.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self.server_close()


class LocalHandler(Handler):
    """A page and its API. A subclass gives the page and answers `api_get` and `api_post`, which run only after the
    Host, the token and, for a POST, the custom header, the route and the body were checked."""
    page, csp = b"", ""
    post_routes: Tuple[str, ...] = ()

    def api_get(self, path: str) -> None:
        raise NotImplementedError

    def api_post(self, path: str, body: Dict[str, Any]) -> None:
        raise NotImplementedError

    def _token_ok(self):
        given = (self.headers.get("X-ARL-Token") or "").encode("utf-8", "replace")
        return hmac.compare_digest(given, self.server.token.encode("ascii"))

    def _get(self):
        if not self._host_ok():
            return self._json(403, {"error": "forbidden host"})
        path = self._target().path
        if path == "/":
            return self._page()
        if not path.startswith("/api/"):
            return self._not_found()
        if not self._token_ok():
            return self._json(403, {"error": "missing or wrong session token: open the address the session lead's "
                                             "terminal printed"})
        return self.api_get(path)

    def _post(self):
        if not self._host_ok():
            return self._reject(403, {"error": "forbidden host"})
        path = self._target().path
        if path not in self.post_routes:
            return self._reject(404, {"error": "not found"})
        if self.headers.get("X-ARL-Local") != "1" or not self._token_ok():
            return self._reject(403, {"error": "missing X-ARL-Local header or session token"})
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
        except (ValueError, TypeError, RecursionError):
            self.close_connection = True
            return self._json(400, {"error": "bad request: the body must be a JSON object"})
        return self.api_post(path, body)

    def _page(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(self.page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", self.csp)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(self.page)


# -- the page ----------------------------------------------------------------------------------------------------------
STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; margin: 0; background: #f6f7f9; color: #1b1f24; }
main { max-width: 60rem; margin: 0 auto; padding: 1rem 1.5rem 4rem; }
h1 { font-size: 1.4rem; } h2 { font-size: 1.1rem; margin-top: 1.5rem; }
pre { white-space: pre-wrap; word-break: break-word; background: #fff; border: 1px solid #d0d5dc; padding: .5rem;
      margin: .25rem 0; font-size: .9rem; }
.panel { background: #fff; border: 1px solid #d0d5dc; padding: .75rem 1rem; }
#history li { margin-bottom: .75rem; }
label { display: block; margin-top: .6rem; font-weight: 600; }
.help { font-weight: 400; color: #4a5260; font-size: .9rem; }
input, select, textarea { font: inherit; width: 100%; box-sizing: border-box; padding: .3rem; }
input[type=checkbox] { width: auto; }
textarea { min-height: 6rem; font-family: ui-monospace, monospace; }
button { font: inherit; margin-top: 1rem; padding: .4rem 1.2rem; }
#error { color: #a4000f; font-weight: 600; }
"""

# asks for the token when the address has none; needs `begin` (below) and an element #error
TOKEN_BOX = """<section id="token-box" hidden>
  <p>Open the full address that the session lead's terminal shows (the part after # included), or paste the session
  code here.</p>
  <label for="token">Session code</label>
  <input id="token" type="password" autocomplete="off">
  <button id="token-go" type="button">Continue</button>
</section>"""

# `call` sends one API request; `pre` shows text as text (never as HTML)
CALL = """// the session token travels in the URL fragment, which the browser never sends to a server
let token = decodeURIComponent(location.hash.slice(1));

async function call(method, path, body) {
  const opts = {method: method, headers: {"X-ARL-Local": "1", "X-ARL-Token": token}};
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(path, opts);
  let data = {};
  try { data = await r.json(); } catch (e) { /* no JSON body */ }
  if (!r.ok) throw new Error(data.error || ("the console answered " + r.status));
  return data;
}

function pre(text) { const p = document.createElement("pre"); p.textContent = text; return p; }
"""

# the script's end: ask for the state, and hand it to the page's own `show`
BEGIN = """function begin() {
  call("GET", "/api/state").then((v) => { $("token-box").hidden = true; show(v); })
    .catch((e) => { $("error").textContent = e.message; $("token-box").hidden = false; });
}
$("token-go").addEventListener("click", () => { token = $("token").value.trim(); begin(); });
if (token) begin(); else $("token-box").hidden = false;
"""


def _digest(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii") + "'"


def document(title: str, style: str, body: str, script: str) -> Tuple[bytes, str]:
    """-> (the page, its Content Security Policy). No external asset; served from memory. Python strings rather than
    package data files, so a page ships in the wheel without a package-data entry."""
    page = ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{title}</title>\n"
            f"<style>{style}</style>\n</head>\n<body>{body}<script>{script}</script>\n</body>\n</html>\n"
            ).encode("utf-8")
    return page, (f"default-src 'none'; script-src {_digest(script)}; style-src {_digest(style)}; connect-src 'self'; "
                  "img-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
