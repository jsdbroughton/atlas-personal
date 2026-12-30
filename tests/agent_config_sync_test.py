"""Checks for kits/agent-config-sync. Run: python3 tests/agent_config_sync_test.py

Everything is a stand-in under a temp dir: the atlas-personal clone, the atlas
tree, a worktree outside that tree, sync-agents.py, mise, orca and HOME.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
KIT = "kits/agent-config-sync/agent-config-sync"
SOURCE = Path(os.environ.get("KIT_UNDER_TEST") or REPO / KIT)

SYNC = """import os, sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]
code = root / "sync-exit"
with open(root / "sync.log", "a") as f:
    f.write(f"{sys.argv[2]} mcp={os.environ.get('ATLAS_MCP_SERVERS')} secret={os.environ.get('SECRET')}\\n")
print("sync-agents: stand-in ran")
sys.exit(int(code.read_text()) if code.exists() else 0)
"""


class AgentConfigSync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home, self.bin = self.tmp / "home", self.tmp / "bin"
        self.atlas, self.clone = self.tmp / "atlas", self.tmp / "clone"
        self.app, self.tree = self.atlas / "app", self.tmp / "elsewhere/tree"
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.home),
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            **{f"GIT_{who}_{k}": v for who in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@t"))},
        }
        self.write(self.home / ".claude/settings.json", json.dumps({"hooks": {"Stop": [{"hooks": [{"command": "other"}]}]}}))
        self.write(self.atlas / "atlas/scripts/sync-agents.py", SYNC)
        self.mise({"PATH": self.env["PATH"], "ATLAS_MCP_SERVERS": "linear", "SECRET": "s"})

        self.write(self.clone / KIT, SOURCE.read_text(), 0o755)
        self.git(self.clone, "init", "-q", "-b", "main")
        self.first = self.merge("AGENTS.md", "old rules\n")
        self.git(self.app.parent, "init", "-q", "-b", "main", "app")
        self.git(self.app, "commit", "-q", "--allow-empty", "-m", "x")
        self.git(self.app, "worktree", "add", "-q", str(self.tree))

    # ---------- helpers ----------

    def write(self, path, text, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)

    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def merge(self, name, text):
        self.write(self.clone / name, text)
        self.git(self.clone, "add", "-A")
        self.git(self.clone, "commit", "-q", "-m", name)
        return self.git(self.clone, "rev-parse", "HEAD")

    def mise(self, env, code=0):
        self.write(self.bin / "mise", f"#!/bin/sh\n[ \"$PWD\" = '{self.app}' ] || exit 9\necho '{json.dumps(env)}'\nexit {code}\n", 0o755)

    def orca(self, *agents):
        rows = {"result": {"worktrees": [{"path": str(self.tree), "agents": list(agents)}]}}
        self.write(self.bin / "orca", f"#!/bin/sh\necho '{json.dumps(rows)}'\n", 0o755)
        self.env["ORCA_AGENT_SESSION_ID"] = "me"

    def run_kit(self, *args, stdin="", cwd=None):
        return subprocess.run([sys.executable, str(self.clone / KIT), *args], input=stdin, cwd=cwd or self.tree,
                              env=self.env, capture_output=True, text=True)

    def hook(self, event, sid="s1", cwd=None, **payload):
        out = self.run_kit("hook", str(self.atlas), stdin=json.dumps(
            {"hook_event_name": event, "session_id": sid, "cwd": str(cwd or self.tree), **payload}))
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        if event == "Stop":  # output from a Stop hook would keep the agent working
            self.assertEqual(out.stdout, "")
        return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"] if out.stdout else ""

    def prompt(self, text="go", **more):
        return self.hook("UserPromptSubmit", prompt=text, **more)

    def stop(self, *types, **more):
        return self.hook("Stop", background_tasks=[{"type": t, "status": "running"} for t in types], **more)

    def settle(self, sid="s1"):
        """A session that has run a turn, been synced at a wake, and gone idle."""
        self.prompt(sid=sid), self.stop(sid=sid), self.prompt(sid=sid), self.stop(sid=sid)
        (self.atlas / "sync.log").unlink()

    def syncs(self):
        log = self.atlas / "sync.log"
        return log.read_text().splitlines() if log.exists() else []

    # ---------- when it syncs ----------

    def test_a_merge_reaches_an_idle_session_at_its_next_wake_and_once(self):
        self.settle()
        head = self.merge("skills/momus/SKILL.md", "new\n")
        self.assertEqual(self.syncs(), [])  # the merge itself touches no worktree
        notice = self.prompt()
        self.assertEqual(self.syncs(), [f"{self.tree} mcp=linear secret=None"])
        self.assertIn("momus", notice)
        self.assertNotIn("standing instructions", notice)
        self.stop()
        self.assertEqual(self.prompt(), "")
        self.assertEqual(len(self.syncs()), 1)
        self.assertEqual(json.loads((self.home / ".local/state/agent-config-sync/s1.json").read_text())["sha"], head)

    def test_a_prompt_queued_into_a_running_turn_does_not_sync(self):
        self.settle()
        self.prompt()
        self.merge("skills/momus/SKILL.md", "new\n")
        self.assertEqual((self.prompt("queued"), self.syncs()), ("", []))
        self.stop()
        self.assertIn("momus", self.prompt())

    def test_an_interrupted_turn_has_no_stop_and_waits_for_the_next_one(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        self.prompt()
        self.merge("skills/grug/SKILL.md", "new\n")
        self.assertEqual(self.prompt("after an interrupt"), "")
        self.stop()
        self.assertIn("grug", self.prompt())

    def test_a_stop_with_a_subagent_still_running_is_not_idle(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        for kind in ("subagent", "workflow", "teammate", "something new"):
            self.hook("Stop", background_tasks=[{"type": "shell"}, {"type": kind}])
            self.assertEqual((self.prompt(), self.syncs()), ("", []), kind)

    def test_a_stop_that_does_not_report_background_tasks_is_not_idle(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        self.hook("Stop")
        self.assertEqual((self.prompt(), self.syncs()), ("", []))

    def test_a_dev_server_does_not_hold_it_but_its_own_task_reporting_back_does(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        self.stop("shell", "monitor")
        self.assertEqual((self.prompt("<task-notification> <task-id>x"), self.syncs()), ("", []))
        self.stop("shell", "monitor")
        self.assertIn("momus", self.prompt())

    def test_a_working_neighbour_in_the_worktree_holds_it(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        me = {"orcaSessionId": "me", "paneKey": "p", "state": "working"}
        self.orca(me, {"orcaSessionId": "other", "paneKey": "q", "state": "working"})
        self.assertEqual((self.prompt(), self.syncs()), ("", []))
        self.stop()
        waiting = {"orcaSessionId": "other", "paneKey": "q", "state": "done", "children": [{"kind": "agent", "state": "working"}]}
        self.orca(me, waiting)
        self.assertEqual((self.prompt(), self.syncs()), ("", []))
        self.stop()
        self.orca(me, {**waiting, "children": [{"kind": "command", "state": "working"}]})
        self.assertIn("momus", self.prompt())

    def test_inside_orca_no_answer_holds_it(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        self.orca()
        self.write(self.bin / "orca", "#!/bin/sh\nexit 1\n", 0o755)
        self.assertEqual((self.prompt(), self.syncs()), ("", []))

    def test_unmerged_work_in_the_clone_is_not_spread(self):
        self.settle()
        self.git(self.clone, "checkout", "-q", "-b", "draft")
        self.merge("skills/momus/SKILL.md", "draft\n")
        self.assertEqual((self.prompt(), self.syncs()), ("", []))

    def test_a_merge_that_changes_no_agent_config_is_silent(self):
        self.settle()
        self.merge("README.md", "words\n")
        self.assertEqual((self.prompt(), self.syncs()), ("", []))

    def test_a_session_older_than_the_hooks_is_synced_at_its_first_wake(self):
        self.stop()
        self.prompt()
        self.assertEqual(len(self.syncs()), 1)

    # ---------- what it says ----------

    def test_changed_instructions_come_with_a_diff_that_runs(self):
        self.settle()
        self.merge("AGENTS.md", "new rules\n")
        notice = self.prompt()
        command = notice.split("`")[1].split()
        self.assertIn("+new rules", subprocess.run(command, capture_output=True, text=True).stdout)

    def test_a_history_it_cannot_compare_says_read_it_all(self):
        self.settle()
        path = self.home / ".local/state/agent-config-sync/s1.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "sha": "0" * 40}))
        self.assertIn(f"read {self.clone}/AGENTS.md again", self.prompt())
        self.assertEqual(len(self.syncs()), 1)

    # ---------- failure ----------

    def test_a_failed_sync_is_told_and_tried_again(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        (self.atlas / "sync-exit").write_text("2")
        self.assertIn("FAILED", self.prompt())
        (self.atlas / "sync-exit").unlink()
        self.stop()
        self.assertNotIn("FAILED", self.prompt())
        self.assertEqual(len(self.syncs()), 2)

    def test_an_unread_mise_env_never_reaches_the_sync(self):
        self.settle()
        self.merge("skills/momus/SKILL.md", "new\n")
        self.mise({}, code=1)
        self.assertIn("FAILED", self.prompt())
        self.write(self.bin / "mise", "#!/bin/sh\necho not json\n", 0o755)
        self.stop()
        self.assertIn("could not sync", self.prompt())
        self.assertEqual(self.syncs(), [])

    def test_a_repo_outside_atlas_still_hears_about_instructions(self):
        lone = self.tmp / "lone/repo"
        lone.mkdir(parents=True)
        self.git(lone, "init", "-q")
        for _ in range(2):
            self.prompt(cwd=lone), self.stop(cwd=lone)
        self.merge("AGENTS.md", "new rules\n")
        self.assertIn("standing instructions changed", self.prompt(cwd=lone))
        self.assertEqual(self.syncs(), [])

    def test_a_repo_that_brings_its_own_sync_script_does_not_get_to_run_it(self):
        lone = self.tmp / "lone/repo"
        for base in (lone, lone.parent):
            self.write(base / "atlas/scripts/sync-agents.py", SYNC)
        self.git(lone, "init", "-q")
        self.write(self.bin / "mise", "#!/bin/sh\necho '{}'\n", 0o755)
        for _ in range(3):
            self.prompt(cwd=lone), self.stop(cwd=lone)
        self.assertEqual([p for p in (lone / "sync.log", lone.parent / "sync.log", self.atlas / "sync.log") if p.exists()], [])

    def test_the_atlas_root_is_synced(self):
        self.git(self.atlas, "init", "-q")
        self.write(self.bin / "mise", "#!/bin/sh\necho '{}'\n", 0o755)
        for _ in range(2):
            self.prompt(cwd=self.atlas), self.stop(cwd=self.atlas)
        self.assertEqual(len(self.syncs()), 1)

    # ---------- opting in ----------

    def test_enable_refuses_a_directory_that_is_not_atlas(self):
        self.assertIn("has no atlas/scripts", self.run_kit("enable", str(self.app)).stderr)
        self.assertNotIn(KIT, (self.home / ".claude/settings.json").read_text())

    def test_enable_and_disable_leave_other_hooks_and_the_original_file(self):
        settings = self.home / ".claude/settings.json"
        before = json.loads(settings.read_text())
        settings.chmod(0o600)
        self.assertEqual(self.run_kit("enable", str(self.atlas)).returncode, 0)
        self.assertIn("already on", self.run_kit("enable", str(self.atlas)).stdout)
        hooks = json.loads(settings.read_text())["hooks"]
        self.assertEqual([len(hooks[e]) for e in ("UserPromptSubmit", "Stop")], [1, 2])
        self.assertEqual(settings.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(next(settings.parent.glob("*.bak.*")).read_text()), before)
        self.run_kit("disable")
        self.assertEqual(json.loads(settings.read_text()), before)

    def test_the_installed_command_runs_and_survives_a_missing_kit(self):
        self.run_kit("enable", str(self.atlas))
        command = json.loads((self.home / ".claude/settings.json").read_text())["hooks"]["Stop"][-1]["hooks"][0]["command"]
        stop = json.dumps({"hook_event_name": "Stop", "session_id": "s9", "background_tasks": []})
        shell = lambda: subprocess.run(["sh", "-c", command], input=stop, env=self.env, capture_output=True, text=True)
        self.assertEqual(shell().returncode, 0)
        self.assertTrue((self.home / ".local/state/agent-config-sync/s9.json").exists())
        shutil.rmtree(self.clone / "kits")
        self.assertEqual((shell().returncode, shell().stderr), (0, ""))

    def test_enable_from_a_worktree_points_at_the_clone(self):
        side = self.tmp / "side"
        self.git(self.clone, "worktree", "add", "-q", str(side))
        subprocess.run([sys.executable, str(side / KIT), "enable", str(self.atlas)], env=self.env, check=True, capture_output=True)
        text = (self.home / ".claude/settings.json").read_text()
        self.assertIn(str(self.clone / KIT), text)
        self.assertNotIn(str(side), text)

    def test_install_does_not_turn_it_on(self):
        self.assertNotIn("agent-config-sync", (REPO / "install.sh").read_text())

    def test_disable_keeps_a_hook_that_shares_its_group(self):
        settings = self.home / ".claude/settings.json"
        self.run_kit("enable", str(self.atlas))
        data = json.loads(settings.read_text())
        data["hooks"]["UserPromptSubmit"][0]["hooks"].append({"command": "neighbour"})
        settings.write_text(json.dumps(data))
        self.run_kit("disable")
        self.assertEqual(json.loads(settings.read_text())["hooks"]["UserPromptSubmit"], [{"hooks": [{"command": "neighbour"}]}])

    def test_a_bare_call_prints_usage_and_syncs_nothing(self):
        self.assertIn("enable", self.run_kit().stderr)
        self.assertEqual(self.syncs(), [])


if __name__ == "__main__":
    unittest.main()
