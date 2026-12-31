"""Checks for kits/atlas-location. Run: python3 tests/atlas_location_test.py

Everything is a stand-in under a temp dir: HOME, the atlas tree and its git
repositories, the atlas-personal clone and the orca command.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
KIT = "kits/atlas-location/atlas-location"
SOURCE = Path(os.environ.get("KIT_UNDER_TEST") or REPO / KIT)

# Keeps its projects in a file, as the app does. `mode` makes it misbehave.
ORCA = """#!/usr/bin/env python3
import json, pathlib, sys, time
here = pathlib.Path(__file__).parent
mode = (here / "mode").read_text() if (here / "mode").exists() else ""
if mode == "down":
    print(json.dumps({"ok": False, "error": {"code": "runtime_unavailable"}})); sys.exit(1)
if mode == "garbage":
    print("Orca was updated"); sys.exit(0)
if mode == "new form":
    print(json.dumps({"ok": True, "result": {"setups": {"count": 3}}})); sys.exit(0)
rows = json.loads((here / "projects.json").read_text())
args = sys.argv[1:]
if args[:2] == ["project", "setup-update"]:
    if mode == "slow repair":
        time.sleep(30)
    with open(here / "calls", "a") as f:
        f.write(" ".join(args[2:]) + "\\n")
    if mode != "deaf":
        next(r for r in rows if r["id"] == args[args.index("--setup") + 1])["worktreeBasePath"] = args[args.index("--worktree-base-path") + 1]
        (here / "projects.json").write_text(json.dumps(rows))
elif args[:2] != ["project", "setups"]:
    sys.exit(9)
print(json.dumps({"ok": True, "result": {"setups": rows}}))
"""


class AtlasLocation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve() / "with space"
        self.home, self.bin, self.clone = self.tmp / "home", self.tmp / "bin", self.tmp / "clone"
        self.atlas = self.home / "repos/Speckle"
        self.workspaces = self.home / "orca/workspaces"
        self.workspaces.mkdir(parents=True)
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.home),
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            **{f"GIT_{who}_{k}": v for who in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@t"))},
        }
        self.settings = self.home / ".claude/settings.json"
        self.before = {"model": "é", "hooks": {"SessionStart": [{"matcher": "startup", "hooks": [{"command": "other"}]}]}}
        self.write(self.settings, json.dumps(self.before))
        self.write(self.clone / KIT, SOURCE.read_text() if SOURCE.exists() else "", 0o755)
        self.git(self.clone, "init", "-q", "-b", "main")
        self.git(self.clone, "add", "-A")
        self.git(self.clone, "commit", "-q", "-m", "x")
        self.write(self.bin / "orca", ORCA, 0o755)

        self.repo(self.atlas, "speckle-atlas", ignore="/*\n")
        self.write(self.atlas / "atlas/scripts/sync-agents.py", "")
        (self.atlas / ".claude/skills").mkdir(parents=True)
        self.app = self.repo(self.atlas / "app", "app")
        self.projects(app=(self.app, ".worktrees"))
        self.write(self.home / ".config/atlas-location/atlas", f"{self.atlas}\n")

    # ---------- helpers ----------

    def write(self, path, text, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)

    def git(self, cwd, *args):
        cwd.mkdir(parents=True, exist_ok=True)
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def repo(self, path, name, owner="specklesystems", ignore=".worktrees/\n"):
        self.git(path, "init", "-q", "-b", "main")
        self.write(path / ".gitignore", ignore)
        self.git(path, "add", "-f", ".gitignore")
        self.git(path, "commit", "-q", "-m", "x")
        self.git(path, "remote", "add", "origin", f"git@github.com:{owner}/{name}.git")
        return path

    def worktree(self, repo, path):
        self.git(repo, "worktree", "add", "-q", "-b", path.name.replace(" ", "-"), str(path))
        return path

    def projects(self, **rows):
        """name=(folder, location). An unset location is absent from the record, as in Orca."""
        self.write(self.bin / "projects.json", json.dumps([
            {"id": f"id-{n}", "displayName": n, "path": str(p), "hostId": "local", "kind": "git",
             **({"worktreeBasePath": loc} if loc else {})} for n, (p, loc) in rows.items()]))

    def location(self, name):
        return next(r for r in json.loads((self.bin / "projects.json").read_text()) if r["displayName"] == name).get("worktreeBasePath")

    def orca_calls(self):
        return (self.bin / "calls").read_text().splitlines() if (self.bin / "calls").exists() else []

    def mode(self, text):
        self.write(self.bin / "mode", text)

    def kit(self, *args, stdin=""):
        return subprocess.run([sys.executable, str(self.clone / KIT), *args], input=stdin, cwd=self.tmp,
                              env=self.env, capture_output=True, text=True)

    def check(self, code, *args):
        """By hand. The exit code tells clean (0), problem (1) and not checked (2) apart."""
        out = self.kit(*args)
        self.assertEqual((out.returncode, out.stderr), (code, ""), out.stdout)
        return out.stdout

    def session(self, cwd):
        """What a session that starts in cwd is told. The person and the agent get the same text."""
        out = self.kit("hook", stdin=json.dumps({"hook_event_name": "SessionStart", "source": "startup", "cwd": str(cwd)}))
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        if not out.stdout:
            return ""
        said = json.loads(out.stdout)
        self.assertEqual(said["hookSpecificOutput"], {"hookEventName": "SessionStart", "additionalContext": said["systemMessage"]})
        return said["systemMessage"]

    def one_line(self, text, *parts):
        self.assertEqual(len(text.splitlines()), 1, text)
        for part in parts:
            self.assertIn(part, text)

    # ---------- the cause: Orca's location ----------

    def test_a_right_location_is_clean_and_silent(self):
        self.projects(app=(self.app, ".worktrees"), full=(self.repo(self.atlas / "b", "b"), str(self.atlas / "b/.worktrees")))
        self.assertIn("all Speckle work", self.check(0))
        self.assertEqual((self.session(self.app), self.orca_calls()), ("", []))

    def test_an_unset_location_is_set_once_and_said(self):
        self.projects(app=(self.app, None))
        self.one_line(self.session(self.app), "app", ".worktrees")
        self.assertEqual((self.location("app"), len(self.orca_calls())), (".worktrees", 1))
        self.assertEqual((self.session(self.app), len(self.orca_calls())), ("", 1))

    def test_a_dry_run_changes_nothing(self):
        bare = self.repo(self.atlas / "bare", "bare", ignore="")
        self.projects(bare=(bare, None))
        exclude = (bare / ".git/info/exclude").read_text()
        self.assertIn("bare", self.check(1, "--dry-run"))
        self.assertEqual((self.location("bare"), self.orca_calls()), (None, []))
        self.assertEqual((bare / ".git/info/exclude").read_text(), exclude)

    def test_a_missing_ignore_is_added_before_the_location(self):
        bare = self.repo(self.atlas / "bare", "bare", ignore="")
        (bare / ".git/info/exclude").write_text("mine")  # no newline at the end
        self.projects(bare=(bare, None))
        self.check(0)
        self.assertEqual((bare / ".git/info/exclude").read_text(), "mine\n.worktrees/\n")
        self.assertEqual((self.location("bare"), self.git(bare, "status", "--short")), (".worktrees", ""))

    def test_a_repo_that_will_not_ignore_it_gets_no_location(self):
        odd = self.repo(self.atlas / "odd", "odd", ignore="!.worktrees/\n")
        self.projects(odd=(odd, None))
        self.assertIn("does not ignore", self.check(1))
        self.assertEqual(self.location("odd"), None)

    def test_a_location_somebody_chose_is_reported_and_kept(self):
        self.projects(app=(self.app, "../trees"))
        self.assertIn("../trees", self.check(1))
        self.one_line(self.session(self.app), "app")
        self.assertEqual((self.location("app"), self.orca_calls()), ("../trees", []))

    def test_a_repair_that_does_not_take_is_reported(self):
        self.projects(app=(self.app, None))
        self.mode("deaf")
        self.assertIn("did not take", self.check(1))
        self.assertNotIn("set the Orca", self.check(1))

    def test_a_project_that_is_not_speckle_is_left_alone(self):
        other = self.repo(self.atlas / "other", "specklesystems-notes", owner="someone")
        self.projects(other=(other, None), gone=(self.tmp / "enquiry", None), plain=(self.tmp, None))
        self.check(0)
        self.assertEqual((self.session(other), self.orca_calls()), ("", []))

    # ---------- what is misplaced ----------

    def test_a_worktree_made_by_plain_git_is_found_with_the_steps(self):
        tree = self.worktree(self.app, self.tmp / "far away/tree")
        said = self.check(1)
        self.assertIn(f"git -C '{self.app}' worktree move '{tree}' '{self.app}/.worktrees/tree'", said)
        self.one_line(self.session(self.app), "tree", "atlas-location")
        self.assertTrue((tree / ".git").exists())

    def test_the_move_it_gives_works(self):
        tree = self.worktree(self.app, self.tmp / "far away/tree")
        command = next(l.strip() for l in self.check(1).splitlines() if "worktree move" in l)
        subprocess.run(["sh", "-c", command], env=self.env, check=True, capture_output=True)
        self.assertFalse(tree.exists())
        self.check(0)

    def test_a_worktree_in_the_atlas_but_not_in_worktrees_is_found(self):
        self.worktree(self.app, self.app / ".worktrees/right")
        self.check(0)
        self.worktree(self.app, self.app / ".claude/worktrees/wrong")
        self.worktree(self.app, self.app / ".worktrees/deep/er")
        said = self.check(1)
        self.assertIn(".claude/worktrees/wrong", said)
        self.assertIn(".worktrees/deep/er", said)
        self.assertNotIn(".worktrees/right", said)

    def test_a_clone_outside_is_found_in_the_known_places(self):
        self.repo(self.workspaces / "app", "app")
        self.repo(self.workspaces / "group/new", "new")
        self.repo(self.home / "orca/projects/third", "third")
        self.repo(self.atlas.parent / "beside", "beside")
        said = self.check(1)
        for path in (self.workspaces / "app", self.workspaces / "group/new", self.home / "orca/projects/third", self.atlas.parent / "beside"):
            self.assertIn(str(path), said)
        self.assertIn(f"go on in a worktree of {self.app}", said)
        self.assertIn(f"mv '{self.workspaces}/group/new' '{self.atlas}/new'", said)

    def test_an_orca_project_outside_is_found_and_not_given_a_location(self):
        away = self.repo(self.tmp / "away", "away")
        self.projects(away=(away, None))
        self.assertIn(str(away), self.check(1))
        self.assertEqual(self.orca_calls(), [])

    def test_a_fork_is_speckle_and_a_personal_repo_is_not(self):
        fork = self.repo(self.workspaces / "fork", "fork", owner="someone")
        self.check(0)
        self.git(fork, "remote", "add", "upstream", "https://github.com/SpeckleSystems/fork")
        self.assertIn(str(fork), self.check(1))

    def test_links_count_by_where_they_lead(self):
        inside = self.worktree(self.app, self.app / ".worktrees/moved")
        (self.workspaces / "moved").symlink_to(inside)
        (self.workspaces / "dead").symlink_to(self.tmp / "nothing")
        self.check(0)
        self.assertEqual(self.session(self.workspaces / "moved"), "")
        (self.atlas / "alias").symlink_to(self.repo(self.tmp / "really here", "x"))
        self.projects(alias=(self.atlas / "alias", None))
        self.assertIn(str(self.tmp / "really here"), self.check(1))
        self.assertEqual(self.orca_calls(), [])

    def test_a_worktree_whose_folder_is_gone_is_not_a_problem(self):
        shutil.rmtree(self.worktree(self.app, self.tmp / "tree"))
        self.check(0)

    # ---------- the session's own checkout ----------

    def test_a_session_in_a_worktree_outside_is_told_where_to_go(self):
        tree = self.worktree(self.app, self.tmp / "tree")
        self.write(tree / "src/a", "")
        said = self.session(tree / "src")
        for part in (str(tree), f"{self.app}/.worktrees/", "worktree add"):
            self.assertIn(part, said)
        self.assertNotIn("Also", said)  # its own checkout is not also a problem elsewhere

    def test_the_command_a_session_gets_works(self):
        self.repo(self.workspaces / "app", "app")
        self.git(self.app, "remote", "set-url", "origin", str(self.repo(self.tmp / "specklesystems/app", "app")))
        self.git(self.app, "fetch", "-q")
        self.git(self.app, "remote", "set-head", "origin", "main")
        command = self.session(self.workspaces / "app").split("`")[1].replace("<branch>", "me/fix").replace("<name>", "fix")
        subprocess.run(["sh", "-c", command], env=self.env, check=True, capture_output=True)
        self.assertNotIn("This session", self.session(self.app / ".worktrees/fix"))

    def test_a_session_in_a_submodule_counts_as_its_parent_checkout(self):
        lib = self.repo(self.atlas / "lib", "lib")
        self.git(self.app, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "vendor/lib")
        self.git(self.app / "vendor/lib", "remote", "set-url", "origin", "git@github.com:specklesystems/lib.git")
        self.assertEqual(self.session(self.app / "vendor/lib"), "")
        self.git(self.app, "commit", "-q", "-m", "lib")
        tree = self.worktree(self.app, self.tmp / "tree")
        self.git(tree, "config", "submodule.vendor/lib.url", str(lib))
        self.git(tree, "-c", "protocol.file.allow=always", "submodule", "update", "-q", "--init")
        self.assertIn(f"{tree}. It belongs in {self.app}/.worktrees/", self.session(tree / "vendor/lib"))

    def test_a_session_outside_git_or_outside_speckle_is_silent(self):
        self.assertEqual(self.session(self.tmp), "")
        self.assertEqual(self.session(self.repo(self.tmp / "own", "own", owner="someone")), "")
        self.assertEqual(self.session(self.atlas), "")

    def test_a_checkout_without_its_skills_is_told_the_sync(self):
        tree = self.worktree(self.app, self.app / ".worktrees/tree")
        self.assertEqual(self.session(tree), "")  # this repo does not take atlas config
        with open(self.app / ".git/info/exclude", "a") as f:
            f.write(".claude/skills/\n")
        self.one_line(self.session(tree), f"sync-agents.py' --hook --repo '{tree}'")
        (tree / ".claude/skills").mkdir(parents=True)
        self.assertEqual(self.session(tree), "")

    # ---------- what could not be checked ----------

    def test_orca_that_does_not_answer_is_said_and_git_is_still_checked(self):
        self.worktree(self.app, self.tmp / "tree")
        for mode in ("down", "garbage", "new form"):
            self.mode(mode)
            self.one_line(self.session(self.app), "tree", "could not check the Orca projects")
            self.check(1)

    def test_not_checked_is_not_a_pass(self):
        self.mode("down")
        self.one_line(self.session(self.app), "could not check the Orca projects", "runtime_unavailable")
        self.assertNotIn("all Speckle work", self.check(2))

    def test_orca_absent(self):
        (self.bin / "orca").unlink()
        self.env["PATH"] = f"{self.bin}:/usr/bin:/bin"
        self.one_line(self.session(self.app), "could not check the Orca projects")

    def test_a_slow_orca_is_cut_off_and_the_rest_is_still_told(self):
        self.write(self.bin / "orca", "#!/bin/sh\nsleep 30\n", 0o755)
        tree = self.worktree(self.app, self.tmp / "tree")
        start = time.time()
        said = self.session(tree)
        self.assertLess(time.time() - start, 6)
        self.assertIn("worktree add", said)
        self.assertIn("could not check the Orca projects", said)

    def test_a_repair_cut_off_halfway_is_not_called_done(self):
        self.projects(app=(self.app, None))
        self.mode("slow repair")
        said = self.session(self.app)
        self.one_line(said, "could not check", "app")
        self.assertNotIn("set the Orca", said)

    def test_an_unreadable_repo_is_said(self):
        broken = self.atlas / "broken"
        self.write(broken / ".git", "gitdir: /nowhere\n")
        self.one_line(self.session(self.app), str(broken), "could not check")
        shutil.rmtree(broken)
        closed = self.repo(self.atlas / "closed", "closed")
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o755)
        self.assertIn(str(closed), self.check(2))

    def test_an_unexpected_error_does_not_hide_what_was_found(self):
        self.worktree(self.app, self.tmp / "tree")
        odd = self.repo(self.atlas / "odd", "odd")
        with open(odd / ".git/config", "ab") as f:
            f.write(b'[remote "x"]\n\turl = \xff\n')
        self.one_line(self.session(self.app), "tree", f"could not check {odd}")
        self.projects(app=(self.app, 5))
        self.one_line(self.session(self.app), "tree", "the Orca projects", "TypeError")

    def test_an_error_while_something_hangs_is_said_at_once(self):
        broken = SOURCE.read_text().replace("    def scan(self, cwd=None):\n", "    def scan(self, cwd=None):\n        self.pool.submit(lambda: time.sleep(30))\n        raise RuntimeError('odd')\n")
        self.write(self.clone / KIT, broken, 0o755)
        start = time.time()
        self.assertIn("RuntimeError", self.session(self.app))
        self.assertLess(time.time() - start, 3)

    def test_without_an_atlas_path_it_says_so(self):
        (self.home / ".config/atlas-location/atlas").unlink()
        self.one_line(self.session(self.app), "could not check")
        self.check(2)
        self.env["ATLAS_ROOT"] = str(self.atlas)
        self.check(0)

    def test_a_payload_it_cannot_read_is_said(self):
        out = self.kit("hook", stdin="not json")
        self.assertEqual(out.returncode, 0)
        self.assertIn("could not check", json.loads(out.stdout)["systemMessage"])

    # ---------- the hook in settings.json ----------

    def ours(self):
        return [h for g in json.loads(self.settings.read_text())["hooks"].get("SessionStart", []) for h in g["hooks"] if KIT in h["command"]]

    def test_enable_twice_then_disable(self):
        self.settings.chmod(0o600)
        self.assertEqual(self.kit("enable", str(self.atlas)).returncode, 0)
        self.assertIn("already on", self.kit("enable", str(self.atlas)).stdout)
        self.assertEqual(len(self.ours()), 1)
        self.assertEqual(self.settings.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(next(self.settings.parent.glob("*.bak.*")).read_text()), self.before)
        self.kit("disable")
        self.assertEqual(json.loads(self.settings.read_text()), self.before)
        self.assertIn("already off", self.kit("disable").stdout)

    def test_ensure_puts_a_lost_hook_back_and_respects_disable(self):
        self.kit("enable", str(self.atlas))
        self.settings.write_text(json.dumps(self.before))
        self.kit("ensure")
        self.assertEqual(len(self.ours()), 1)
        self.assertEqual(self.kit("ensure").stdout, "")
        self.kit("disable")
        self.assertEqual((self.kit("ensure").stdout, self.ours()), ("", []))

    def test_ensure_replaces_a_hook_that_points_elsewhere(self):
        self.kit("enable", str(self.atlas))
        self.settings.write_text(self.settings.read_text().replace(str(self.clone), "/old/clone"))
        self.kit("ensure")
        self.assertEqual(["/old/clone" in h["command"] for h in self.ours()], [False])

    def test_enable_refuses_a_folder_that_is_not_the_atlas(self):
        self.kit("disable")
        self.assertIn("has no atlas/scripts", self.kit("enable", str(self.app)).stderr)
        self.assertEqual(self.ours(), [])
        self.assertFalse((self.home / ".config/atlas-location/atlas").exists())

    def test_the_installed_command_runs_and_a_missing_kit_is_said(self):
        self.kit("enable", str(self.atlas))
        command = self.ours()[0]["command"]
        tree = self.worktree(self.app, self.tmp / "tree")
        run = lambda: subprocess.run(["sh", "-c", command], input=json.dumps({"cwd": str(tree)}), env=self.env, capture_output=True, text=True)
        self.assertIn("worktree add", json.loads(run().stdout)["systemMessage"])
        shutil.rmtree(self.clone / "kits")
        self.assertEqual((run().returncode, run().stderr), (0, ""))
        self.assertIn("nothing was checked", json.loads(run().stdout)["hookSpecificOutput"]["additionalContext"])

    def test_enable_from_a_worktree_points_at_the_clone(self):
        side = self.tmp / "side"
        self.git(self.clone, "worktree", "add", "-q", str(side))
        subprocess.run([sys.executable, str(side / KIT), "enable", str(self.atlas)], env=self.env, check=True, capture_output=True)
        self.assertIn(str(self.clone / KIT), self.ours()[0]["command"])

    def test_install_keeps_it_on_and_keeps_it_off(self):
        """install.sh itself, on a copy of this repo, with launchctl as a stand-in."""
        shutil.rmtree(self.clone)
        shutil.copytree(REPO, self.clone, ignore=shutil.ignore_patterns(".git", ".worktrees"))
        self.write(self.clone / KIT, SOURCE.read_text(), 0o755)
        self.git(self.clone, "init", "-q", "-b", "main")
        self.write(self.bin / "launchctl", "#!/bin/sh\nexit 0\n", 0o755)
        install = lambda: subprocess.run([str(self.clone / "install.sh")], env=self.env, check=True, capture_output=True, text=True)
        self.kit("disable")
        install()
        self.assertEqual(self.ours(), [])
        self.kit("enable", str(self.atlas))
        self.settings.write_text(json.dumps(self.before))
        install()
        self.assertEqual(len(self.ours()), 1)
        self.kit("disable")
        install()
        self.assertEqual(self.ours(), [])
        self.assertTrue((self.home / ".local/bin/atlas-location").exists())


if __name__ == "__main__":
    unittest.main()
