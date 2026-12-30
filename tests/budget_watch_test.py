"""Fixture checks for bin/budget-watch. Run: python3 tests/budget_watch_test.py"""

import http.server
import json
import os
import threading
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "bin", "budget-watch")
RESET = 1797942318673  # ms
PAST_RESET = RESET / 1000 + 60  # default fixture clock: the readings are stale, so lines alone decide
H = 3600


def window(used, hours_left, now):
    return {"usedPercent": used, "resetsAt": (now + hours_left * H) * 1000}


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
        self.home = os.path.join(self.tmp.name, "home")
        os.makedirs(os.path.join(self.home, ".config", "budget-watch"))
        subprocess.run(["git", "init", "-q", "-b", "main", self.work], check=True)
        with open(os.path.join(self.work, "notes.txt"), "w") as f:
            f.write("dirty\n")

    def tearDown(self):
        self.tmp.cleanup()

    def bw(self, fixture, *args, stdin=None, env=None):
        path = os.path.join(self.tmp.name, "fixture.json")
        with open(path, "w") as f:
            json.dump({"now": PAST_RESET, **fixture}, f)
        # a temp HOME, so no run reaches a real ~/.config/budget-watch/slack-webhook-url
        e = {**os.environ, "BUDGET_WATCH_FIXTURE": path, "BUDGET_WATCH_STATE": self.state, "HOME": self.home,
             **(env or {})}
        for var in ("GROK_HOOK_EVENT", "ORCA_AGENT_SESSION_ID"):
            if not (env or {}).get(var):
                e.pop(var, None)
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

    def test_80_with_3_sessions_is_handoff(self):
        st = self.status({"meters": meters(claude=80), "live": {"claude": 3}})["states"]["claude"]
        self.assertEqual(st["level"], "handoff")
        self.assertEqual(st["worst"]["lines"], {"warn": 65, "handoff": 78, "switch": 85})

    def test_4_sessions_hits_switch_floor(self):
        st = self.status({"meters": meters(claude=80), "live": {"claude": 4}})["states"]["claude"]
        self.assertEqual(st["worst"]["lines"]["switch"], 80)  # 95 - 15 = 80, the floor
        self.assertEqual(st["level"], "switch")
        st = self.status({"meters": meters(claude=79), "live": {"claude": 6}})["states"]["claude"]
        self.assertEqual(st["worst"]["lines"]["switch"], 80)  # floor holds past 4 sessions
        self.assertEqual(st["level"], "handoff")

    def test_one_session_80_is_warn_only(self):
        st = self.status({"meters": meters(claude=80), "live": {"claude": 1}})["states"]["claude"]
        self.assertEqual(st["level"], "warn")

    def test_five_hour_window_worse(self):
        st = self.status({"meters": meters(claude=10, claude_5h=88), "live": {"claude": 1}})["states"]["claude"]
        self.assertEqual((st["level"], st["worst"]["window"]), ("handoff", "session"))

    # headroom

    def test_headroom_beats_tie_order(self):
        p = self.status({"meters": meters(claude=60, codex=20, grok=100), "live": {"claude": 4, "codex": 0}})["pick"]
        # claude: 5 with the pickup -> line max(80, 95-20) = 80, 60 used -> 20; codex: 1 with the pickup, line 95, 20 used -> 75
        self.assertEqual(p["next"], "codex")

    def test_tie_goes_claude_first(self):
        p = self.status({"meters": meters(claude=20, codex=20, grok=20), "live": {}})["pick"]
        self.assertEqual(p["next"], "claude")

    def test_grok_beats_codex_even_with_less_headroom(self):
        # codex has far more reported headroom (20% used) than grok (60% used), but codex's
        # commercial plan quota is much smaller in practice, so grok wins anyway.
        p = self.status({"meters": meters(codex=20, grok=60), "live": {}})["pick"]
        self.assertEqual(p["next"], "grok")
        codex, grok = self.room(p, "codex"), self.room(p, "grok")
        self.assertTrue(codex["has_room"] and grok["has_room"])
        self.assertGreater(codex["left"], grok["left"])

    def test_claudes_own_ranking_against_codex_is_unaffected_by_grok(self):
        # claude (40 used) has more headroom than codex (20 used) has more than grok (60 used);
        # demoting codex below grok must not let grok or codex leapfrog claude.
        p = self.status({"meters": meters(claude=40, codex=20, grok=60), "live": {}})["pick"]
        self.assertEqual(p["next"], "claude")

    def test_headroom_uses_tightest_window(self):
        # weekly is fine, 5-hour is at 89 of 92: 3 left, so codex (35 left) wins
        p = self.status({"meters": meters(claude=10, claude_5h=89, codex=50), "live": {}})["pick"]
        self.assertEqual(p["next"], "codex")
        claude = next(r for r in p["rooms"] if r["agent"] == "claude")
        self.assertEqual((claude["window"], claude["room"]), ("session", 3))

    def test_none_with_room_waits(self):
        p = self.status({"meters": meters(claude=95, codex=100, grok=100), "live": {}})["pick"]
        self.assertIsNone(p["next"])
        self.assertIsNotNone(p["wait"])

    def test_live_matches_example_from_the_item(self):
        # item 19: claude 6% with 3 working -> 4 with pickup, line 80, 74 left; codex 50% -> 45 left
        p = self.status({"meters": meters(claude=6, codex=50, grok=100), "live": {"claude": 3}})["pick"]
        self.assertEqual(p["next"], "claude")
        self.assertIn("claude: 6% weekly used, 4 live with the pickup, line 80, 74 left", p["why"])

    # hooks

    def test_ok_hook_is_silent(self):
        self.assertIsNone(self.hook({"meters": meters(claude=5), "live": {}}, "claude"))

    def test_handoff_hook_writes_file_and_context(self):
        out = self.hook({"meters": meters(claude=80, codex=10), "live": {"claude": 3}}, "claude", "build the thing")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("at handoff", ctx)
        path = ctx.split("Handoff file: ")[1].split(". ")[0]
        text = read(path)
        for want in ("ce-handoff/v1", "build the thing", "notes.txt", "## Pick up", "codex", "## Last used session",
                     "session id: s1", "## Why this handoff", "## Orca item"):
            self.assertIn(want, text)
        # a second prompt appends, it does not rewrite the file
        self.hook({"meters": meters(claude=81, codex=10), "live": {"claude": 3}}, "claude", "and the next bit")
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

    def fake_orca(self, code=0, runs="claude"):
        """An orca stand-in: records `bot reply` calls; `agent show` says the session runs `runs`.
        code 1 answers `bot reply` like a chat with no thread."""
        log = os.path.join(self.tmp.name, "orca-calls.jsonl")
        fake = os.path.join(self.tmp.name, "orca")
        with open(fake, "w") as f:
            f.write(f"#!{sys.executable}\nimport json, sys\n"
                    "if sys.argv[1:3] == ['agent', 'show']:\n"
                    f"    print(json.dumps({{'ok': True, 'result': {{'places': [{{'agent': {runs!r}}}]}}}}))\n"
                    "    sys.exit(0)\n"
                    f"open({log!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    + ("print(json.dumps({'ok': False, 'error': {'code': 'not_a_cloud_conversation'}}))\n"
                       "sys.exit(1)\n" if code else ""))
        os.chmod(fake, 0o755)
        calls = lambda: [json.loads(l) for l in read(log).splitlines()] if os.path.exists(log) else []
        return {"BUDGET_WATCH_ORCA": fake, "ORCA_AGENT_SESSION_ID": "orca-s1"}, calls

    def test_blocked_bot_wake_posts_notice_in_thread(self):
        env, calls = self.fake_orca(runs="grok")
        fx = {"meters": meters(grok=100, claude=10), "live": {}}
        out = self.hook(fx, "grok", "sweep", env=env)
        self.assertEqual(out["decision"], "block")
        [args] = calls()
        self.assertEqual(args[:3], ["bot", "reply", "--text"])
        text = args[3]
        for want in ("Your request did not run", "grok weekly pool is at 100%", "resets ", "Nothing will run it",
                     "handoff file ", "continue on claude", "```sh\ncd "):
            self.assertIn(want, text)
        path = text.split("handoff file ")[1].split(". Ask again")[0]
        self.assertIn("wake notice: posted in the thread that woke this run", read(path))
        # Orca's retry of the same wake posts nothing more, and is not kept as the person's words
        self.hook(fx, "grok", "Your last turn ended without a written answer. Write the answer now.", env=env)
        self.assertEqual(len(calls()), 1)
        text = read(path)
        self.assertIn("wake notice: already posted for this wake", text)
        self.assertIn("Orca's empty-answer retry", text)
        self.assertNotIn("Write the answer now", text)
        # a real follow-up from the person gets its own notice
        self.hook(fx, "grok", "ok, try again", env=env)
        self.assertEqual(len(calls()), 2)

    def test_blocked_wake_with_no_thread_records_why(self):
        env, calls = self.fake_orca(code=1)
        out = self.hook({"meters": meters(claude=100, codex=10), "live": {}}, "claude", env=env)
        self.assertEqual(len(calls()), 1)
        path = out["reason"].split("handoff file ")[1].split(". Next")[0]
        self.assertIn("wake notice: not posted (not_a_cloud_conversation)", read(path))

    def test_nested_run_does_not_post_for_the_wake(self):
        env, calls = self.fake_orca(runs="claude")  # a Claude bot turn started `codex exec`
        out = self.hook({"meters": meters(claude=10, codex=100), "live": {}}, "codex", env=env)
        self.assertEqual(calls(), [])
        path = out["reason"].split("handoff file ")[1].split(". Next")[0]
        self.assertIn("wake notice: not posted (this Orca session runs claude)", read(path))

    def test_only_blocked_orca_runs_post(self):
        env, calls = self.fake_orca()
        self.hook({"meters": meters(claude=80, codex=10), "live": {"claude": 3}}, "claude", env=env)  # handoff
        self.hook({"meters": meters(claude=100, codex=10), "live": {}}, "claude",
                  env={"BUDGET_WATCH_ORCA": env["BUDGET_WATCH_ORCA"]})  # blocked, not in Orca
        self.assertEqual(calls(), [])

    def test_claude_hook_quiet_under_grok(self):
        out = self.hook({"meters": meters(claude=100), "live": {}}, "claude", env={"GROK_HOOK_EVENT": "UserPromptSubmit"})
        self.assertIsNone(out)

    def test_grok_notice_goes_through_stop_hook(self):
        fx = {"meters": meters(claude=10, grok=90), "live": {}}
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

    def test_grok_402_ends_with_its_window(self):
        os.makedirs(self.state)
        now = PAST_RESET + 1000 * H
        def level(marked_hours_ago, grok):
            with open(os.path.join(self.state, "grok-exhausted.json"), "w") as f:
                json.dump({"at": now - marked_hours_ago * H, "error": "402"}, f)
            fx = {"now": now, "meters": {"grok": {"weekly": grok}} if grok else {}, "live": {}}
            return self.status(fx)["states"]["grok"]["level"]
        fresh = window(1, 146, now)  # this window began 22 hours ago
        self.assertEqual(level(47, fresh), "ok")  # hit in the window before
        self.assertEqual(level(21, fresh), "blocked")  # hit in this one
        stale = window(1, -2, now)  # the meter still shows the window that ended 2 hours ago
        self.assertEqual(level(3, stale), "ok")
        self.assertEqual(level(1, stale), "blocked")
        self.assertEqual(level(47, None), "blocked")  # no meter: it can last a week
        self.assertEqual(level(169, None), "unknown")

    # pace: time to reset and burn rate

    def level(self, win, used, hours_left, now=PAST_RESET + 1000 * H, live=1):
        fx = {"now": now, "meters": {"claude": {win: window(used, hours_left, now)}}, "live": {"claude": live}}
        return self.status(fx)["states"]["claude"]

    def test_weekly_70_late_in_week_is_quiet(self):
        # day 5 (48h left): 70% over 120h lasts the 48h to the reset
        self.assertEqual(self.level("weekly", 70, 48)["level"], "ok")

    def test_weekly_80_on_day_1_warns(self):
        st = self.level("weekly", 80, 150)  # 18h in: runs out after ~4h more, stranded ~6 days
        self.assertEqual(st["level"], "warn")
        self.assertIn("runs out", self.bw({"now": PAST_RESET + 1000 * H, "meters": {"claude": {
            "weekly": window(80, 150, PAST_RESET + 1000 * H)}}, "live": {}}, "status"))

    def test_weekly_last_5pct_with_days_left_beats_5h_near_reset(self):
        weekly = self.level("weekly", 95, 96)
        five = self.level("session", 95, 1 / 3)
        self.assertEqual(weekly["level"], "switch")
        self.assertEqual(five["level"], "warn")  # stranded under an hour: wait for the reset

    def test_weekly_90_with_days_left_is_handoff_not_switch(self):
        self.assertEqual(self.level("weekly", 90, 96)["level"], "handoff")

    def test_same_use_further_from_reset_is_worse(self):
        self.assertEqual(self.level("weekly", 92, 8)["level"], "ok")  # lasts the 8h
        self.assertEqual(self.level("weekly", 92, 20)["level"], "handoff")  # ~10h stuck
        self.assertEqual(self.level("weekly", 92, 60)["level"], "handoff")  # ~2 days stuck, still under switch 95

    def test_five_hour_with_hours_left_is_switch(self):
        self.assertEqual(self.level("session", 95, 4)["level"], "switch")  # ~4h stuck
        self.assertEqual(self.level("session", 88, 1.5)["level"], "handoff")  # ~1h stuck

    def test_last_5pct_is_never_silent(self):
        # 96% with 3h left lasts to the reset at the week's average burn, but still gets one heads-up
        self.assertEqual(self.level("weekly", 96, 3)["level"], "warn")
        self.assertEqual(self.level("weekly", 90, 3)["level"], "ok")

    def test_window_just_started_uses_lines(self):
        st = self.level("session", 80, 5)  # no time elapsed: no pace yet
        self.assertIsNone(st["worst"]["pace"])
        self.assertEqual(st["level"], "warn")

    def test_extra_sessions_still_lower_lines(self):
        self.assertEqual(self.level("weekly", 85, 96, live=3)["level"], "switch")  # switch line 85

    # pick by pace: time to reset and burn rate decide room once the average is old enough

    def pick_at(self, live=None, **pools):
        now = PAST_RESET + 1000 * H
        m = {a: {win: window(used, left, now) for win, (used, left) in wins.items()} for a, wins in pools.items()}
        return self.status({"now": now, "meters": m, "live": live or {}})["pick"]

    def room(self, p, agent):
        return next(r for r in p["rooms"] if r["agent"] == agent)

    def test_past_its_line_with_slow_burn_has_room(self):
        # claude 80% weekly, 20h to reset, 4 live -> line 80 with the pickup; 0.5%/h lasts the 20h
        p = self.pick_at(live={"claude": 4}, claude={"weekly": (80, 20)}, codex={"weekly": (100, 20)},
                         grok={"weekly": (100, 20)})
        self.assertEqual(p["next"], "claude")
        self.assertTrue(self.room(p, "claude")["has_room"])
        self.assertIn("claude: 80% weekly used, 5 live with the pickup, line 80, past it, lasts to its reset "
                      "at 0.5%/h, room", p["why"])

    def test_fast_burn_under_its_line_has_no_room(self):
        # codex 40% weekly 30h in: runs dry ~93h before its reset; claude 60% with 24h left lasts
        p = self.pick_at(claude={"weekly": (60, 24)}, codex={"weekly": (40, 138)}, grok={"weekly": (100, 24)})
        self.assertEqual(p["next"], "claude")
        self.assertFalse(self.room(p, "codex")["has_room"])
        self.assertIn("codex: 40% weekly used, 1 live with the pickup, line 95, 55 left, runs out ~93h before "
                      "its reset at 1.3%/h, no room", p["why"])

    def test_near_dry_close_to_reset_has_no_room(self):
        # 5-hour 90% at 3h in: empty in ~20 minutes, 2h before the reset; the line (92) alone said room
        p = self.pick_at(claude={"session": (90, 2)}, codex={"weekly": (100, 20)}, grok={"weekly": (100, 20)})
        self.assertIsNone(p["next"])
        self.assertIn("runs out ~2h before its reset", p["why"])

    def test_early_in_the_window_the_line_decides(self):
        # 5% weekly 2h in would strand for days at that rate, but 2h is too soon to trust the average
        p = self.pick_at(claude={"weekly": (100, 20)}, codex={"weekly": (5, 166)}, grok={"weekly": (100, 20)})
        self.assertEqual(p["next"], "codex")
        self.assertIn("codex: 5% weekly used, 1 live with the pickup, line 95, 90 left;", p["why"])

    def test_room_under_its_line_ranks_before_room_by_pace(self):
        # claude has room only by pace (past its line); codex has no reset time, so its line decides
        now = PAST_RESET + 1000 * H
        p = self.status({"now": now, "live": {"claude": 4}, "meters": {
            "claude": {"weekly": window(80, 20, now)}, "codex": {"weekly": {"usedPercent": 50}},
            "grok": {"weekly": window(100, 20, now)}}})["pick"]
        self.assertEqual(p["next"], "codex")
        self.assertTrue(self.room(p, "claude")["has_room"])

    def test_wait_is_the_reset_of_the_window_without_room(self):
        # claude's weekly lasts but its 5-hour runs dry first; codex and grok are out longer
        p = self.pick_at(claude={"weekly": (50, 40), "session": (90, 2)}, codex={"weekly": (100, 30)},
                         grok={"weekly": (100, 50)})
        self.assertIsNone(p["next"])
        self.assertEqual(p["wait"][1], "claude")
        self.assertAlmostEqual(p["wait"][0], PAST_RESET + 1000 * H + 2 * H, delta=1)

    # notices once per level and window

    def test_notice_once_per_level_then_on_rise(self):
        now = PAST_RESET + 1000 * H
        fx = lambda used, five=None: {"now": now, "live": {}, "meters": {"claude": {
            "weekly": window(used, 96, now), **({"session": window(five, 3, now)} if five else {})}}}
        told = self.hook(fx(90), "claude")  # handoff: told
        self.assertIsNotNone(told)
        self.assertIn("at handoff", told["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook(fx(91), "claude"))  # same level: quiet
        self.assertIsNone(self.hook(fx(60), "claude"))  # dips to ok
        self.assertIsNone(self.hook(fx(91), "claude"))  # back to handoff: still told this cycle
        out = self.hook(fx(91, five=97), "claude")  # 5-hour window reaches handoff: new window, told
        self.assertIn("5-hour", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("switch", self.hook(fx(95), "claude")["hookSpecificOutput"]["additionalContext"])

    def test_reset_drift_is_the_same_cycle(self):
        now = PAST_RESET + 1000 * H
        fx = lambda drift_h: {"now": now, "live": {}, "meters": {"claude": {"weekly": window(90, 96 + drift_h, now)}}}
        told = self.hook(fx(0), "claude")
        self.assertIsNotNone(told)
        self.assertIn("at handoff", told["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook(fx(0.1), "claude"))  # resetsAt moved 6 minutes: same window
        self.assertIsNotNone(self.hook(fx(-150), "claude"))  # a different reset: a new cycle


    # switch / blocked also POST to the webhook in ~/.config/budget-watch/slack-webhook-url, once per telling

    def webhook(self, url=None):
        """Writes the temp home's webhook file; with url=True, serves a mock endpoint and returns its bodies."""
        Hook.bodies = []
        if url is True:
            srv = http.server.HTTPServer(("127.0.0.1", 0), Hook)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            url = f"http://127.0.0.1:{srv.server_port}/hooks/x"
        if url:
            with open(os.path.join(self.home, ".config", "budget-watch", "slack-webhook-url"), "w") as f:
                f.write(url + "\n")
        return Hook.bodies

    def dm(self, used, hours_left=96, sid="s1"):
        now = PAST_RESET + 1000 * H
        fx = {"now": now, "live": {}, "meters": {"claude": {"weekly": window(used, hours_left, now)}}}
        return self.hook(fx, "claude", sid=sid)

    def test_switch_and_blocked_post_once_each(self):
        bodies = self.webhook(True)
        self.dm(95)
        self.dm(96)  # same level: no second DM
        self.assertEqual(self.dm(100)["decision"], "block")
        self.dm(100)  # still blocked: no second DM
        self.assertEqual([(b["level"], b["used_percent"]) for b in bodies], [("switch", 95), ("blocked", 100)])
        b = bodies[0]
        self.assertEqual((b["pool"], b["period"]), ("claude", "weekly"))
        self.assertRegex(b["resets_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(b["resets_in_hours"], 96)

    def test_sessions_hitting_the_same_line_dm_once(self):
        bodies = self.webhook(True)
        for sid in ("a", "b", "c"):
            self.assertEqual(self.dm(100, sid=sid)["decision"], "block")  # each session is still blocked
        self.dm(95, sid="d")  # switch is its own level: one DM
        self.dm(95, sid="e")
        self.assertEqual([b["level"] for b in bodies], ["blocked", "switch"])

    def test_blocked_bot_wake_posts_in_thread_and_dms_once(self):
        bodies = self.webhook(True)
        env, calls = self.fake_orca()
        now = PAST_RESET + 1000 * H
        fx = {"now": now, "live": {}, "meters": {"claude": {"weekly": window(100, 96, now)}}}
        self.assertEqual(self.hook(fx, "claude", env=env)["decision"], "block")
        self.hook(fx, "claude", "Your last turn ended without a written answer. Write the answer now.", env=env)
        self.assertEqual(len(calls()), 1)  # one thread notice for the wake
        self.assertEqual([b["level"] for b in bodies], ["blocked"])  # one DM

    def test_warn_and_handoff_do_not_post(self):
        bodies = self.webhook(True)
        self.assertIn("at warn", self.dm(80, hours_left=150, sid="w")["hookSpecificOutput"]["additionalContext"])
        self.assertIn("at handoff", self.dm(90, sid="h")["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(bodies, [])

    def recheck(self, used, hours_later):
        """The blocked DM's window ends 96 hours after it; read the pool some hours after the DM."""
        now = PAST_RESET + (1000 + hours_later) * H
        left = 96 - hours_later if hours_later < 96 else 264 - hours_later
        self.bw({"now": now, "live": {}, "meters": {"claude": {"weekly": window(used, left, now)}}}, "recheck")

    def test_reset_after_blocked_dms_recovered_once(self):
        bodies = self.webhook(True)
        self.recheck(1, 97)  # nothing was blocked
        self.assertEqual(bodies, [])
        self.dm(100)
        self.recheck(100, 95)  # not reset yet
        self.recheck(100, 97)  # reset time passed, the pool is still full
        self.assertEqual([b["level"] for b in bodies], ["blocked"])
        self.recheck(1, 98)
        self.recheck(1, 99)
        self.assertEqual([b["level"] for b in bodies], ["blocked", "recovered"])
        self.assertEqual((bodies[1]["pool"], bodies[1]["was"], bodies[1]["used_percent"]), ("claude", "blocked", 1))

    def test_blocked_with_no_reset_time_dms_recovered(self):
        bodies = self.webhook(True)
        os.makedirs(self.state)
        now = PAST_RESET + 1000 * H
        with open(os.path.join(self.state, "grok-exhausted.json"), "w") as f:
            json.dump({"at": now - H, "error": "402"}, f)
        no_meter = {"now": now, "live": {}, "meters": {}}
        self.assertEqual(self.hook(no_meter, "grok")["decision"], "block")
        self.bw(no_meter, "recheck")  # still blocked
        self.bw({"now": now, "live": {}, "meters": {"grok": {"weekly": window(1, 160, now)}}}, "recheck")
        self.assertEqual([b["level"] for b in bodies], ["blocked"])  # hit in this window
        self.bw({"now": now, "live": {}, "meters": {"grok": {"weekly": window(1, 168, now)}}}, "recheck")
        self.assertEqual([(b["pool"], b["level"]) for b in bodies], [("grok", "blocked"), ("grok", "recovered")])

    def test_switch_dm_gets_no_recovered(self):
        bodies = self.webhook(True)
        self.dm(95)
        self.recheck(1, 97)
        self.assertEqual([b["level"] for b in bodies], ["switch"])

    def test_failed_recovered_dm_is_retried(self):
        bodies = self.webhook(True)
        self.dm(100)
        self.webhook("http://127.0.0.1:9/nothing")
        self.recheck(1, 97)
        bodies = self.webhook(True)
        self.recheck(1, 98)
        self.assertEqual([b["level"] for b in bodies], ["recovered"])

    def test_blocked_dm_is_remembered_past_its_reset(self):
        bodies = self.webhook(True)
        now = PAST_RESET + 1000 * H
        def five_hour(used, left, at, sid):
            return self.hook({"now": at, "live": {}, "meters": {"claude": {"session": window(used, left, at)}}},
                             "claude", sid=sid)
        five_hour(100, 4, now, "a")
        five_hour(95, 3, now + 6 * H, "b")  # another DM, over 5 hours on, prunes the list
        self.recheck(1, 7)
        self.assertEqual([b["level"] for b in bodies], ["blocked", "switch", "recovered"])

    def test_no_file_no_call(self):
        bodies = self.webhook()
        self.assertIn("at switch", self.dm(95)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(bodies, [])

    def test_unreachable_endpoint_does_not_break_the_hook(self):
        self.webhook("http://127.0.0.1:9/nothing")
        self.assertIn("at switch", self.dm(95)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.dm(100)["decision"], "block")


class Hook(http.server.BaseHTTPRequestHandler):
    bodies = []

    def do_POST(self):
        Hook.bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass

if __name__ == "__main__":
    unittest.main(verbosity=1)
