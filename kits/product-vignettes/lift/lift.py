"""Lift real UI out of the live app: python lift.py <url> <out dir> [spec.js]

Opens the signed-in capture profile at 4x, saves page.png, and when spec.js is given runs it
(it returns {name: element}) and writes each element, computed styles inlined, to <name>.html.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import ARGS, CHROME, PROFILE, sync_playwright  # noqa: E402

if not PROFILE:
    sys.exit("set LIFT_PROFILE to a signed-in Chrome profile dir (or use drive.py / recv.py)")
url, out = sys.argv[1:3]
spec = open(sys.argv[3]).read() if len(sys.argv) > 3 else None
os.makedirs(out, exist_ok=True)
here = os.path.dirname(os.path.abspath(__file__))
with sync_playwright() as pw:
    ctx = pw.chromium.launch_persistent_context(
        PROFILE, executable_path=CHROME, headless=False, args=ARGS,
        viewport={"width": 1440, "height": 1000}, device_scale_factor=2, color_scheme="dark",
    )
    ctx.add_init_script("localStorage.setItem('nuxt-color-mode','dark')")
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(url)
    page.wait_for_timeout(int(os.environ.get("WAIT", "9000")))
    if os.environ.get("PRE"):
        page.evaluate(open(os.environ["PRE"]).read())
        page.wait_for_timeout(2500)
    page.screenshot(path=os.path.join(out, "page.png"))
    page.add_script_tag(path=os.path.join(here, "lift.js"))
    if spec:
        got = page.evaluate(f"(() => {{ const pick = {spec}; const r = {{}}; for (const [k, el] of Object.entries(pick())) r[k] = el ? window.__lift(el) : null; return r }})()")
        for k, html in got.items():
            print(k, "missing" if html is None else f"{len(html)} chars")
            if html:
                open(os.path.join(out, k + ".html"), "w").write(html)
    links = page.evaluate("[...document.querySelectorAll('a')].map(a => [a.textContent.trim().slice(0,50), a.getAttribute('href')]).filter(x => x[1] && x[1].startsWith('/'))")
    json.dump(links, open(os.path.join(out, "links.json"), "w"), indent=0)
    fonts = page.evaluate("[...new Set([...document.querySelectorAll('body, body *')].slice(0,400).map(e => getComputedStyle(e).fontFamily))]")
    print("fonts", fonts)
    ctx.close()
