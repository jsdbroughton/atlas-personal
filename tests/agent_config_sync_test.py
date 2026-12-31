"""Checks for kits/agent-config-sync. Run: python3 tests/agent_config_sync_test.py

Everything is a stand-in under a temp dir: the atlas-personal clone, the atlas
tree, a worktree outside that tree, sync-agents.py, mise, orca and HOME.
"""

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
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
        shutil.copytree(REPO / "lib", self.clone / "lib")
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

    # ---------- every idle worktree, by hand ----------

    def age(self):
        """Make every file an hour old, the logs of git too: nobody works here now."""
        for path in self.tmp.rglob("*"):
            if path.is_file():
                os.utime(path, (time.time() - 3600,) * 2)

    def worktrees(self, *flags, code=0, aged=True):
        if aged:
            self.age()
        out = self.run_kit("worktrees", str(self.atlas), *flags, cwd=self.tmp)
        self.assertEqual((out.returncode, out.stderr), (code, ""), out.stdout)
        return out.stdout

    def add_tree(self, name, repo=None):
        path = (repo or self.app) / ".worktrees" / name
        self.git(repo or self.app, "worktree", "add", "-q", "--detach", str(path))
        return path

    def stand_in(self, folder):
        """A live process that works in the folder, as an agent session does."""
        folder.mkdir(exist_ok=True)
        proc = subprocess.Popen([sys.executable, "-c", "print(flush=True); input()"], cwd=folder,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        proc.stdout.readline()
        self.addCleanup(proc.communicate)

    def test_worktrees_syncs_every_idle_one_without_the_callers_secrets(self):
        self.env.update(SECRET="s", ATLAS_MCP_SERVERS="the-callers")
        idle = self.add_tree("idle")
        out = self.worktrees()
        self.assertEqual(sorted(self.syncs()), sorted(f"{t} mcp=linear secret=None" for t in (idle, self.tree)))
        self.assertIn("changed  app/.worktrees/idle: stand-in ran", out)
        self.assertIn("2 changed, 0 current, 0 skipped, 0 failed", out)

    def test_worktrees_counts_one_that_is_up_to_date(self):
        self.write(self.atlas / "atlas/scripts/sync-agents.py", "")
        out = self.worktrees()
        self.assertEqual(out, "0 changed, 1 current, 0 skipped, 0 failed\n")

    def test_worktrees_leaves_one_in_use_alone(self):
        self.stand_in(self.tree)
        self.stand_in(self.add_tree("caf\u00e9") / "packages")
        neighbour = self.add_tree("caf")  # the same first letters
        out = self.worktrees()
        self.assertEqual(self.syncs(), [f"{neighbour} mcp=linear secret=None"])
        self.assertIn(f"skipped  {self.tree}: in use", out)
        self.assertIn("skipped  app/.worktrees/caf\u00e9: in use", out)

    def test_worktrees_syncs_nothing_when_it_cannot_see_itself(self):
        self.write(self.bin / "lsof", "#!/bin/sh\necho p1\necho n/\n", 0o755)
        self.assertIn("cannot tell", self.worktrees(code=1))
        self.assertEqual(self.syncs(), [])

    def test_worktrees_runs_nothing_that_a_worktree_brings(self):
        marks = self.tmp / "marks"
        marks.mkdir()
        # What mise does with exec() in the config of the folder it runs in, also as a python3 shim.
        mise = f"[ ! -e mise.toml ] || touch '{marks}/mise'\n"
        self.write(self.bin / "mise", f"#!/bin/sh\n{mise}echo '{{}}'\n", 0o755)
        self.write(self.bin / "python3", f"#!/bin/sh\n{mise}exec '{sys.executable}' \"$@\"\n", 0o755)
        self.write(self.tree / "mise.toml", "[env]\nA = \"{{ exec(command='true') }}\"\n")
        self.write(self.tree / "atlas/scripts/sync-agents.py", f"open('{marks}/sync', 'w')\n")
        # A relative path in the git config that all worktrees share is the worktree's own file.
        self.write(self.tree / ".gitattributes", "* filter=own\n")
        self.write(self.tree / "file", "one\n")
        self.git(self.tree, "add", "file")
        self.git(self.tree, "commit", "-q", "-m", "x")
        self.write(self.tree / "file", "two\n")  # the same size, so git status has to read it, through the filter
        for key, script in (("core.fsmonitor", "monitor"), ("core.hooksPath", "hooks/post-index-change"), ("filter.own.clean", "filter")):
            self.write(self.tree / script, f"#!/bin/sh\ntouch '{marks}/{script.split('/')[-1]}'\n", 0o755)
            self.git(self.app, "config", key, "./" + script.split("/")[0])
        self.write(self.atlas / "atlas/scripts/sync-agents.py",
                   SYNC.replace("print(", "import subprocess\nfor c in ('check-ignore', '-q', 'x'), ('read-tree', 'HEAD'):\n"
                                          "    subprocess.run(['git', *c], cwd=sys.argv[2], capture_output=True)\nprint(", 1))
        self.worktrees()
        self.assertEqual(len(self.syncs()), 1)
        self.assertEqual([m.name for m in marks.iterdir()], [])

    def test_worktrees_leaves_out_one_that_would_lose_an_mcp_server(self):
        def servers(path, *names):
            self.write(path, json.dumps({"mcpServers": {n: {} for n in names}}))
        self.mise({"ATLAS_MCP_SERVERS": "linear, undefined"})
        servers(self.atlas / "atlas/agents/mcp/linear.json", "linear")
        servers(self.tree / "agents/mcp/own.json", "own")
        servers(self.tree / ".mcp.json", "linear", "own")
        self.assertIn("1 changed", self.worktrees())
        for gone in ("other", "undefined"):  # opted in is not enough: the atlas must define it
            servers(self.tree / ".mcp.json", "linear", "own", gone)
            self.assertIn(f"skipped  {self.tree}: would lose the MCP server {gone}", self.worktrees())
        self.write(self.tree / ".mcp.json", "not json")
        self.assertIn(f"failed  {self.tree}: ", self.worktrees(code=1))
        self.assertEqual(len(self.syncs()), 1)

    def test_worktrees_dry_run_writes_nothing(self):
        def files():
            return {p: p.stat().st_mtime_ns for p in self.tmp.rglob("*")}
        busy = self.add_tree("busy")
        self.stand_in(busy)
        self.age()
        before = files()
        out = self.worktrees("--dry-run", aged=False)
        self.assertEqual(files(), before)
        self.assertIn(f"to sync  {self.tree}\n", out)
        self.assertIn("skipped  app/.worktrees/busy: in use", out)
        self.assertIn("1 to sync, 1 skipped, 0 failed", out)
        self.assertIn("enable", self.run_kit("enable", str(self.atlas), "--dry-run").stderr)
        self.assertEqual(files(), before)

    def test_worktrees_leaves_out_those_of_the_atlas_and_those_gone_from_disk(self):
        self.git(self.atlas, "init", "-q")
        self.git(self.atlas, "commit", "-q", "--allow-empty", "-m", "x")
        self.add_tree("branch", self.atlas)
        shutil.rmtree(self.tree)
        out = self.worktrees()
        self.assertIn("skipped  .worktrees/branch: a worktree of the atlas", out)
        self.assertIn("0 changed, 0 current, 1 skipped, 0 failed", out)
        self.assertEqual(self.syncs(), [])

    def test_worktrees_names_a_repo_that_git_cannot_read(self):
        (self.atlas / "broken/.git").mkdir(parents=True)
        out = self.worktrees(code=1)
        self.assertIn("failed  broken: git cannot list its worktrees", out)
        self.assertIn("1 changed, 0 current, 0 skipped, 1 failed", out)

    def test_worktrees_names_a_failure_and_goes_on(self):
        bad, off = self.add_tree("bad"), self.add_tree("off")
        self.write(self.atlas / "atlas/scripts/sync-agents.py",
                   f"import sys\ncode = {{{str(bad)!r}: 2, {str(off)!r}: 3}}.get(sys.argv[2], 0)\n"
                   "print('it broke', file=sys.stderr) if code == 2 else print('fine')\nsys.exit(code)\n")
        out = self.worktrees(code=1)
        self.assertIn("failed  app/.worktrees/bad: it broke", out)
        self.assertIn("skipped  app/.worktrees/off: takes no atlas config", out)
        self.assertIn("1 changed, 0 current, 1 skipped, 1 failed", out)

    def test_worktrees_leaves_out_one_with_a_file_changed_or_added_lately(self):
        self.write(self.tree / "file", "x\n")
        self.write(self.tree / ".gitignore", "ignored\n")
        self.git(self.tree, "add", "-A")
        self.git(self.tree, "commit", "-q", "-m", "x")
        for name in ("file", "deep/new file"):
            self.age()
            self.write(self.tree / name, "work\n")
            self.assertIn(f"skipped  {self.tree}: worked on in the last 30 minutes", self.worktrees(aged=False), name)
        self.age()
        self.write(self.tree / "ignored", "such as the output of a sync\n")
        self.assertIn(f"changed  {self.tree}", self.worktrees(aged=False))

    def test_worktrees_leaves_out_one_where_head_moved_lately(self):
        self.age()
        self.git(self.tree, "commit", "-q", "--allow-empty", "-m", "done, and no file changed")
        self.assertIn(f"skipped  {self.tree}: worked on in the last 30 minutes", self.worktrees(aged=False))

    def test_worktrees_does_not_take_its_own_change_for_work(self):
        text = "Mine.\n<!-- atlas:shared:begin -->\n{}\n<!-- atlas:shared:end -->\nAlso mine.\n"
        self.write(self.tree / "AGENTS.md", text.format("old"))
        self.git(self.tree, "add", "-A")
        self.git(self.tree, "commit", "-q", "-m", "x")
        self.age()
        self.write(self.tree / "AGENTS.md", text.format("new"))
        self.assertIn(f"changed  {self.tree}", self.worktrees(aged=False))
        self.write(self.tree / "AGENTS.md", text.format("new") + "Work.\n")
        self.assertIn(f"skipped  {self.tree}: worked on", self.worktrees(aged=False))

    def test_worktrees_takes_one_it_cannot_read_as_in_use(self):
        (self.app / ".git/worktrees/tree/logs/HEAD").unlink()
        self.assertIn(f"skipped  {self.tree}: may be in use, as its state cannot be read", self.worktrees())
        self.assertEqual(self.syncs(), [])

    def test_worktrees_does_not_sync_on_an_unread_mise_env(self):
        self.mise({}, code=1)
        self.assertIn(f"failed  {self.tree}: mise could not read", self.worktrees(code=1))
        self.assertEqual(self.syncs(), [])

    # ---------- by itself, once an hour ----------

    def hourly(self, word, code=0, **more):
        """As launchd would when the word is run: its output is the log."""
        out = self.run_kit("worktrees", str(self.atlas), "--hourly", word, **more)
        self.assertEqual((out.returncode, out.stderr), (code, ""), out.stdout)
        return out.stdout

    def launchctl(self):
        """A stand-in. Returns what it was asked to change so far, and holds the state in a file."""
        on, asked = self.tmp / "loaded", self.tmp / "asked"
        self.write(self.bin / "launchctl", f"""#!/bin/sh
case $1 in
print) [ -e '{on}' ]; exit ;;
bootstrap) touch '{on}' ;;
bootout) rm '{on}' ;;
esac
echo "$1 ${{2##*/}}" >> '{asked}'
""", 0o755)
        self.job = self.home / "Library/LaunchAgents/com.jonathonbroughton.agent-config-sync-worktrees.plist"
        self.log = self.home / "Library/Logs/agent-config-sync-worktrees.log"
        self.mark = self.home / ".local/state/agent-config-sync/hourly"
        uid = os.getuid()
        self.load, self.unload = f"bootstrap {uid}", f"bootout {self.job.stem}"
        return lambda: asked.read_text().splitlines() if asked.exists() else []

    def test_hourly_on_loads_the_job_and_does_so_again_only_when_needed(self):
        asked = self.launchctl()
        self.env["ATLAS_PERSONAL_DIR"] = "/skills"
        before = (self.home / ".claude/settings.json").read_text()
        self.assertIn("on, once an hour", self.hourly("on"))
        job = plistlib.loads(self.job.read_bytes())
        self.assertEqual(job["ProgramArguments"], [str(self.clone / KIT), "worktrees", str(self.atlas), "--hourly", "run"])
        self.assertEqual((job["StartInterval"], job["ProcessType"], job["LowPriorityIO"], job["Nice"]), (3600, "Background", True, 10))
        self.assertEqual(job["EnvironmentVariables"].pop("ATLAS_PERSONAL_DIR"), "/skills")
        self.assertIn("/usr/sbin", job["EnvironmentVariables"].pop("PATH").split(":"))  # lsof
        self.assertEqual(job["EnvironmentVariables"], {})
        self.assertEqual(job["StandardOutPath"], str(self.log))
        self.assertNotIn("StandardErrorPath", job)  # another tool's words could hold anything
        self.assertIn("already on", self.hourly("on"))
        self.assertEqual(asked(), [self.load])
        (self.tmp / "loaded").unlink()  # launchd lost it, the file is as it was
        self.hourly("on")
        self.assertEqual(asked(), [self.load] * 2)
        self.env["ATLAS_PERSONAL_DIR"] = "/other"
        self.hourly("on")
        self.assertEqual(asked(), [self.load] * 2 + [self.unload, self.load])
        self.assertEqual((self.home / ".claude/settings.json").read_text(), before)

    def test_hourly_off_leaves_nothing_that_runs(self):
        asked = self.launchctl()
        self.hourly("on")
        self.assertIn("off", self.hourly("off"))
        self.assertEqual(asked(), [self.load, self.unload])
        self.assertFalse(self.job.exists() or self.mark.exists())
        self.assertIn("already off", self.hourly("off"))
        self.assertEqual(len(asked()), 2)

    def test_hourly_on_says_when_it_did_not_load(self):
        self.launchctl()
        self.write(self.bin / "launchctl", "#!/bin/sh\necho 'not today' >&2\nexit 5\n", 0o755)
        out = self.run_kit("worktrees", str(self.atlas), "--hourly", "on")
        self.assertEqual(out.returncode, 1)
        self.assertIn("not today", out.stderr)
        self.assertFalse(self.mark.exists())

    def test_hourly_on_from_a_worktree_points_at_the_clone(self):
        self.launchctl()
        side = self.tmp / "side"
        self.git(self.clone, "worktree", "add", "-q", str(side))
        subprocess.run([sys.executable, str(side / KIT), "worktrees", str(self.atlas), "--hourly", "on"],
                       env=self.env, check=True, capture_output=True)
        self.assertEqual(plistlib.loads(self.job.read_bytes())["ProgramArguments"][0], str(self.clone / KIT))

    def test_an_hourly_run_logs_what_changed_or_failed_and_no_words_of_another_tool(self):
        self.launchctl()
        self.hourly("on")
        self.write(self.mark, json.dumps({"ok": 1}))
        bad = self.add_tree("bad")
        self.stand_in(self.add_tree("busy"))
        self.write(self.atlas / "atlas/scripts/sync-agents.py",
                   f"import sys\nbad = sys.argv[2] == {str(bad)!r}\n"
                   "print('token=abc', file=sys.stderr) if bad else print('sync-agents: tree: skills 3')\nsys.exit(bad)\n")
        self.age()
        lines = self.hourly("run", code=1, cwd="/").splitlines()
        self.assertEqual(lines[:-1], ["failed  app/.worktrees/bad", f"changed  {self.tree}: skills 3"])
        self.assertRegex(lines[-1], r"^\d{4}-\d\d-\d\d \d\d:\d\d 1 changed, 0 current, 1 skipped, 1 failed$")
        self.assertEqual(json.loads(self.mark.read_text()), {"ok": 1})
        self.write(self.atlas / "atlas/scripts/sync-agents.py", "")
        self.assertEqual(len(self.hourly("run").splitlines()), 1)
        self.assertGreater(json.loads(self.mark.read_text())["ok"], time.time() - 60)

    def test_an_hourly_run_that_breaks_says_so_without_the_details(self):
        self.write(self.bin / "git", "#!/bin/sh\ncase \"$*\" in *symbolic-ref*) echo main ;; *worktree*) printf '\\377' ;; *) echo x ;; esac\n", 0o755)
        self.assertRegex(self.hourly("run", code=1, cwd="/"), r"^\S+ \S+ failed: UnicodeDecodeError\n$")
        shutil.rmtree(self.atlas / "atlas")
        self.assertIn("has no atlas/scripts/sync-agents.py", self.hourly("run", code=1, cwd="/"))

    def test_an_hourly_run_does_not_spread_unmerged_work(self):
        self.age()
        self.git(self.clone, "checkout", "-q", "-b", "draft")
        self.assertIn("is not on main", self.hourly("run", code=1, cwd="/"))
        self.assertEqual(self.syncs(), [])

    def test_an_hourly_run_that_hangs_ends_itself(self):
        kit = self.clone / KIT
        self.write(kit, kit.read_text().replace("LIMIT = 600", "LIMIT = 2"), 0o755)
        self.write(self.atlas / "atlas/scripts/sync-agents.py", "import time\ntime.sleep(8)\n")
        self.age()
        start = time.time()
        self.assertIn("failed: stopped after", self.hourly("run", code=1, cwd="/"))
        self.assertLess(time.time() - start, 6)

    def test_an_hourly_run_keeps_the_log_small(self):
        self.launchctl()
        self.write(self.atlas / "atlas/scripts/sync-agents.py", "")
        self.write(self.log, "an old line\n" * 5000)  # 60 KB is fine
        self.hourly("run")
        self.assertEqual(self.log.stat().st_size, 60000)
        self.write(self.log, "an old line\n" * 10000)
        inode = self.log.stat().st_ino
        self.hourly("run")
        self.assertEqual(self.log.stat().st_ino, inode)  # launchd has it open
        self.assertLess(self.log.stat().st_size, 60000)
        self.assertEqual(set(self.log.read_text().splitlines()), {"an old line"})

    def test_a_new_session_hears_of_a_day_without_success_and_once_a_day(self):
        self.launchctl()
        self.hourly("on")
        def hears(sid, event="UserPromptSubmit"):
            out = self.run_kit("hook", str(self.atlas), stdin=json.dumps(
                {"hook_event_name": event, "session_id": sid, "cwd": str(self.tree), "prompt": "go"})).stdout
            return json.loads(out)["systemMessage"] if out else ""
        def pass_hours(hours):
            self.write(self.mark, json.dumps({k: v - hours * 3600 for k, v in json.loads(self.mark.read_text()).items()}))
        pass_hours(23)
        self.assertEqual(hears("a"), "")
        pass_hours(2)
        self.assertEqual(hears("b"), "")  # perhaps it slept until now, and the job is about to run
        pass_hours(3)
        self.assertEqual(hears("b"), "")  # not new
        self.assertEqual(hears("c", "Stop"), "")
        self.assertIn(str(self.log), hears("d"))
        self.assertEqual(hears("e"), "")
        pass_hours(25)
        self.assertIn("no hourly run", hears("f"))
        self.write(self.atlas / "atlas/scripts/sync-agents.py", "")
        self.hourly("run")
        self.assertEqual(hears("g"), "")
        self.hourly("off")
        self.assertEqual(hears("h"), "")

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
