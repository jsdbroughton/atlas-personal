"""Lift from a browser you already have open (the in-app pane, or Chrome): python recv.py <out dir> <page origin>

Serves lift.js + helpers.js at http://127.0.0.1:8765/inject.js and writes each POST /?name=<file> into <out dir>.
CORS allows only <page origin> (e.g. http://clash.localhost:8091), so other sites can't write here.
In the page:
  eval(await (await fetch('http://127.0.0.1:8765/inject.js')).text())
  await __send(__row(/Stairwells/), 'set-row.html')
Stop it when the lift is done.
"""
import http.server
import os
import re
import sys
import urllib.parse

OUT, ORIGIN = sys.argv[1], sys.argv[2].rstrip("/")
HERE = os.path.dirname(os.path.abspath(__file__))
SEND = """
window.__send = async (el, name) => {
  if (!el) return 'missing ' + name
  const r = await fetch('http://127.0.0.1:8765/?name=' + encodeURIComponent(name), {method: 'POST', body: window.__lift(el)})
  return name + ' ' + await r.text()
}
"""


class H(http.server.BaseHTTPRequestHandler):
    def _head(self, code, kind="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Allow-Headers", "content-type")
        self.end_headers()

    def do_OPTIONS(self):
        self._head(204)

    def do_GET(self):
        if self.path != "/inject.js":
            return self._head(404)
        js = "".join(open(os.path.join(HERE, f)).read() for f in ("lift.js", "helpers.js")) + SEND
        self._head(200, "text/javascript")
        self.wfile.write(js.encode())

    def do_POST(self):
        if self.headers.get("Origin", ORIGIN).rstrip("/") != ORIGIN:
            return self._head(403)
        name = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("name", [""])[0]
        if not re.fullmatch(r"[\w.-]+\.html", name):
            return self._head(400)
        body = self.rfile.read(int(self.headers["Content-Length"]))
        open(os.path.join(OUT, name), "wb").write(body)
        self._head(200)
        self.wfile.write(str(len(body)).encode())


os.makedirs(OUT, exist_ok=True)
http.server.HTTPServer(("127.0.0.1", 8765), H).serve_forever()
