"""Signed-in browser for lifting UI: python drive.py <dir>

Auth, one of: LIFT_STATE=<storage state json> (next.speckle.systems session exported from the
capture profile), or LIFT_ORIGIN=<http://host:port> with RECORD_TOKEN_FILE (local builds).
Several drivers can run at once, each with its own <dir>.

Each line appended to <dir>/cmd.txt is Python run with `page` and `lift` in scope; the value
of `r` (if set) or the error goes to <dir>/out.txt. A line `stop` closes it.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import ARGS, CHROME, sync_playwright  # noqa: E402

d = sys.argv[1]
os.makedirs(d, exist_ok=True)
cmd, out = os.path.join(d, "cmd.txt"), os.path.join(d, "out.txt")
open(cmd, "a").close()
HERE = os.path.dirname(os.path.abspath(__file__))
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=os.environ.get("HEADED") is None,
                                 args=ARGS + ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
    opts = dict(viewport={"width": 1440, "height": 1000}, device_scale_factor=2, color_scheme="dark")
    if os.environ.get("LIFT_STATE"):
        ctx = browser.new_context(storage_state=os.environ["LIFT_STATE"], **opts)
    else:
        ctx = browser.new_context(**opts)
        if os.environ.get("LIFT_ORIGIN"):
            host = os.environ["LIFT_ORIGIN"].split("//")[1].split(":")[0]
            token = open(os.environ["RECORD_TOKEN_FILE"]).read().strip()
            ctx.add_cookies([{"name": "authn", "value": token, "domain": host, "path": "/"}])
    ctx.add_init_script("localStorage.setItem('nuxt-color-mode','dark')")
    page = ctx.new_page()

    def lift(selector_js, path):
        """selector_js: a JS expression giving the element. Writes its lifted HTML to path."""
        page.evaluate(open(os.path.join(HERE, 'lift.js')).read())
        page.evaluate(open(os.path.join(HERE, 'helpers.js')).read())
        html = page.evaluate(f"(() => {{ const el = {selector_js}; return el ? window.__lift(el) : null }})()")
        if html:
            open(path, "w").write(html)
        return None if html is None else len(html)

    done = 0
    while True:
        lines = open(cmd).read().splitlines()
        for line in lines[done:]:
            done += 1
            if line.strip() == "stop":
                browser.close()
                sys.exit(0)
            env = {"page": page, "lift": lift, "r": None}
            try:
                exec(line, env)
                res = env.get("r")
            except Exception:
                res = "ERR " + " | ".join(traceback.format_exc().splitlines()[-3:])
            with open(out, "a") as f:
                f.write(f"{done}\t{res}\n")
        time.sleep(0.3)
