"""Fixture checks for bin/budget-watch. Run: python3 tests/budget_watch_test.py"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "bin", "budget-watch")
RESET = 1797942318673  # ms


def meters(claude=None, codex=None, grok=None, claude_5h=0, codex_5h=0):
    m = {}
    for name, week, five in (("claude", claude, claude_5h), ("codex", codex, codex_5h), ("grok", grok, None)):
        if week is None:
            continue
        m[name] = {"weekly": {"usedPercent": week, "resetsAt": RESET}}
        if five is not None:
            m[name]["session"] = {"usedPercent": five, "resetsAt": RESET - 3600_000}
    return m


def read(path):
    with open(path) as f:
        return f.read()


class BudgetWatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        self.work = os.path.join(self.tmp.name, "work")
        os.makedirs(self.work)
        subprocess.run(["git", "init", "-q", "-b", "main", self.work], check=True)
        with open(os.path.join(self.work, "notes.txt"), "w") as f:
            f.write("dirty\n")

    def tearDown(self):
        self.tmp.cleanup()

    def bw(self, fixture, *args, stdin=None, env=None):
        path = os.path.join(self.tmp.name, "fixture.json")
        with open(path, "w") as f:
            json.dump(fixture, f)
        e = {**os.environ, "BUDGET_WATCH_FIXTURE": path, "BUDGET_WATCH_STATE": self.state, **(env or {})}
        if not (env or {}).get("GROK_HOOK_EVENT"):
            e.pop("GROK_HOOK_EVENT", None)
        out = subprocess.run([sys.executable, SCRIPT, *args], input=stdin, capture_output=True, text=True, env=e)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def status(self, fixture):
        return json.loads(self.bw(fixture, "status", "--json"))

    def hook(self, fixture, agent, prompt="carry on", sid="s1", env=None):
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "session_id": sid, "cwd": self.work}
        out = self.bw(fixture, "hook", agent, stdin=json.dumps(payload), env=env)
        return json.loads(out) if out.strip() else None

    # lines

    def test_70_with_3_sessions_is_handoff(self):
        st = self.status({"meters": meters(claude=70), "live": {"claude": 3}})["states"]["claude"]
        self.assertEqual(st["level"], "handoff")
        self.assertEqual(st["worst"]["lines"], {"warn": 55, "handoff": 65, "switch": 75})

    def test_4_sessions_hits_switch_floor(self):
        st = self.status({"meters": meters(claude=70), "live": {"claude": 4}})["states"]["claude"]
        self.assertEqual(st["worst"]["lines"]["switch"], 70)  # 85 - 15 = 70, the floor
        self.assertEqual(st["level"], "switch")
        st = self.status({"meters": meters(claude=69), "live": {"claude": 6}})["states"]["claude"]
        self.assertEqual(st["worst"]["lines"]["switch"], 70)  # floor holds past 4 sessions
        self.assertEqual(st["level"], "handoff")

    def test_one_session_70_is_warn_only(self):
        st = self.status({"meters": meters(claude=70), "live": {"claude": 1}})["states"]["claude"]
        self.assertEqual(st["level"], "warn")

    def test_five_hour_window_worse(self):
        st = self.status({"meters": meters(claude=10, claude_5h=88), "live": {"claude": 1}})["states"]["claude"]
        self.assertEqual((st["level"], st["worst"]["window"]), ("handoff", "session"))

    # headroom

    def test_headroom_beats_tie_order(self):
        p = self.status({"meters": meters(claude=60, codex=20, grok=100), "live": {"claude": 4, "codex": 0}})["pick"]
        # claude: 5 with the pickup -> line max(70, 85-20) = 70, 60 used -> 10; codex: 85 - 20 = 65
        self.assertEqual(p["next"], "codex")

    def test_tie_goes_claude_first(self):
        p = self.status({"meters": meters(claude=20, codex=20, grok=20), "live": {}})["pick"]
        self.assertEqual(p["next"], "claude")

    def test_headroom_uses_tightest_window(self):
        # weekly is fine, 5-hour is at 89 of 92: 3 left, so codex (35 left) wins
        p = self.status({"meters": meters(claude=10, claude_5h=89, codex=50), "live": {}})["pick"]
        self.assertEqual(p["next"], "codex")
        claude = next(r for r in p["rooms"] if r["agent"] == "claude")
        self.assertEqual((claude["window"], claude["room"]), ("session", 3))

    def test_none_with_room_waits(self):
        p = self.status({"meters": meters(claude=90, codex=100, grok=100), "live": {}})["pick"]
        self.assertIsNone(p["next"])
        self.assertIsNotNone(p["wait"])

    def test_live_matches_example_from_the_item(self):
        # item 19: claude 6% with 3 working -> 4 with pickup, line 70, 64 left; codex 50% -> 35 left
        p = self.status({"meters": meters(claude=6, codex=50, grok=100), "live": {"claude": 3}})["pick"]
        self.assertEqual(p["next"], "claude")
        self.assertIn("claude: 6% weekly used, 4 live with the pickup, line 70, 64 left", p["why"])

    # hooks

    def test_ok_hook_is_silent(self):
        self.assertIsNone(self.hook({"meters": meters(claude=5), "live": {}}, "claude"))

    def test_handoff_hook_writes_file_and_context(self):
        out = self.hook({"meters": meters(claude=70, codex=10), "live": {"claude": 3}}, "claude", "build the thing")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        path = ctx.split("Handoff file: ")[1].split(". ")[0]
        text = read(path)
        for want in ("ce-handoff/v1", "build the thing", "notes.txt", "## Pick up", "codex", "## Last used session",
                     "session id: s1", "## Why this handoff", "## Orca item"):
            self.assertIn(want, text)
        # a second prompt appends, it does not rewrite the file
        self.hook({"meters": meters(claude=71, codex=10), "live": {"claude": 3}}, "claude", "and the next bit")
        again = read(path)
        self.assertTrue(again.startswith(text))
        self.assertIn("and the next bit", again)

    def test_blocked_hook_blocks_with_notice(self):
        out = self.hook({"meters": meters(claude=100, codex=10), "live": {}}, "claude", "do it")
        self.assertEqual(out["decision"], "block")
        r = out["reason"]
        for want in ("This prompt did not start", "handoff file", "Next agent: codex", "Pick up with: cd "):
            self.assertIn(want, r)
        path = r.split("handoff file ")[1].split(". Next")[0]
        self.assertIn("_Not filled: the session was stopped", read(path))

    def test_blocked_none_with_room_says_wait(self):
        out = self.hook({"meters": meters(claude=100, codex=100, grok=100), "live": {}}, "claude")
        self.assertIn("No agent has room", out["reason"])
        self.assertIn("Earliest reset", out["reason"])

    def test_claude_hook_quiet_under_grok(self):
        out = self.hook({"meters": meters(claude=100), "live": {}}, "claude", env={"GROK_HOOK_EVENT": "UserPromptSubmit"})
        self.assertIsNone(out)

    def test_grok_notice_goes_through_stop_hook(self):
        fx = {"meters": meters(claude=10, grok=80), "live": {}}
        self.assertIsNone(self.hook(fx, "grok", sid="g1"))
        out = json.loads(self.bw(fx, "grok-stop", stdin=json.dumps({"session_id": "g1", "reason": "end_turn"})))
        self.assertEqual(out["decision"], "block")
        self.assertIn("grok pool at handoff", out["reason"])
        # delivered once
        self.assertEqual(self.bw(fx, "grok-stop", stdin=json.dumps({"session_id": "g1"})).strip(), "")

    def test_grok_402_counts_as_100(self):
        fx = {"meters": meters(claude=10, grok=40), "live": {}}
        self.hook(fx, "grok", "the failing prompt", sid="g2")
        fail = {"session_id": "g2", "cwd": self.work, "error": "unknown",
                "errorDetails": "402 Payment Required: Grok Build usage balance exhausted"}
        self.bw(fx, "grok-failure", stdin=json.dumps(fail))
        self.assertEqual(self.status(fx)["states"]["grok"]["level"], "blocked")
        out = self.hook(fx, "grok", "next prompt", sid="g2")
        self.assertEqual(out["decision"], "block")
        rows = [json.loads(l) for l in self.bw(fx, "handoffs").splitlines()]
        self.assertTrue(any("the failing prompt" in read(r["path"]) for r in rows))
        # a good Grok turn clears it
        self.bw(fx, "grok-stop", stdin=json.dumps({"session_id": "g3", "reason": "end_turn"}))
        self.assertEqual(self.status(fx)["states"]["grok"]["level"], "ok")


if __name__ == "__main__":
    unittest.main(verbosity=1)
