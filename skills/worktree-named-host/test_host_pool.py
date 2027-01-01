#!/usr/bin/env python3
"""Unit tests for devstack's numbered host pool (allocate/reuse/pin/recycle)
and the `#label` it puts on the hosts it prints.

Path-existence, JSON state and throwaway git repos, no docker/db, so it runs
standalone: `python3 -I test_host_pool.py`. The rest of devstack isn't
covered here; it depends on live docker/postgres/worktree state.
"""

import argparse
import contextlib
import importlib.util
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

DEVSTACK = Path(__file__).resolve().parent / "devstack"


def load_devstack(state_home):
    loader = SourceFileLoader("devstack_under_test", str(DEVSTACK))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    module.STATE = state_home / ".local/state/devstack"
    return module


class HostPoolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.d = load_devstack(self.tmp)
        self.roots = []

    def root(self, name):
        p = self.tmp / name
        p.mkdir()
        self.roots.append(p)
        return p

    def test_distinct_numbers_for_distinct_live_roots(self):
        n1 = self.d.allocate_host(self.root("a"))
        n2 = self.d.allocate_host(self.root("b"))
        self.assertNotEqual(n1, n2)

    def test_reallocating_the_same_root_reuses_its_number(self):
        root = self.root("a")
        n1 = self.d.allocate_host(root)
        n2 = self.d.allocate_host(root)
        self.assertEqual(n1, n2)

    def test_number_recycles_once_its_root_is_gone(self):
        root = self.root("a")
        n1 = self.d.allocate_host(root)
        shutil.rmtree(root)
        n2 = self.d.allocate_host(self.root("b"))
        self.assertEqual(n1, n2)

    def test_pinned_number_stays_reserved_after_its_root_is_gone(self):
        root = self.root("a")
        n1 = self.d.allocate_host(root)
        hosts = self.d.load_hosts()
        hosts[n1]["pinned"] = True
        hosts[n1]["pinReason"] = "oauth callback"
        self.d.save_hosts(hosts)
        shutil.rmtree(root)
        n2 = self.d.allocate_host(self.root("b"))
        self.assertNotEqual(n1, n2)

    def test_unpinning_a_dead_entry_frees_it_for_reuse(self):
        root = self.root("a")
        n1 = self.d.allocate_host(root)
        hosts = self.d.load_hosts()
        hosts[n1]["pinned"] = True
        self.d.save_hosts(hosts)
        shutil.rmtree(root)
        hosts = self.d.load_hosts()
        hosts[n1]["pinned"] = False
        hosts[n1]["pinReason"] = None
        self.d.save_hosts(hosts)
        n2 = self.d.allocate_host(self.root("b"))
        self.assertEqual(n1, n2)

    def test_pool_exhaustion_dies_with_a_clear_message(self):
        self.d.HOST_POOL_SIZE = 1
        self.d.allocate_host(self.root("a"))
        with self.assertRaises(SystemExit) as cm:
            self.d.allocate_host(self.root("b"))
        self.assertIn("no free named host", str(cm.exception))

    def test_claim_host_registers_an_explicit_in_range_number(self):
        root = self.root("a")
        label = self.d.claim_host(root, "3")
        self.assertEqual(label, "3")
        hosts = self.d.load_hosts()
        self.assertEqual(hosts["3"]["owner"], str(root))

    def test_claim_host_refuses_a_number_a_live_root_holds(self):
        self.d.claim_host(self.root("a"), "3")
        with self.assertRaises(SystemExit):
            self.d.claim_host(self.root("b"), "3")

    def test_claim_host_passes_through_a_namespaced_label_untouched(self):
        root = self.root("a")
        label = self.d.claim_host(root, "fea799")
        self.assertEqual(label, "fea799")
        self.assertNotIn("fea799", self.d.load_hosts())


class HostLabelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.d = load_devstack(self.tmp)

    def root(self, name, branch=None):
        p = self.tmp / name
        p.mkdir()
        if branch:
            subprocess.run(["git", "init", "-q", "-b", branch, str(p)], check=True)
        return p

    def printed(self, fn, root, **args):
        out = io.StringIO()
        with (
            mock.patch.object(self.d, "Checkout", lambda: SimpleNamespace(root=root)),
            contextlib.redirect_stdout(out),
        ):
            fn(argparse.Namespace(**args))
        return out.getvalue()

    def test_ticket_in_the_directory_name_wins_over_the_branch(self):
        root = self.root("eng-12550-clash-checks-use-millimetres", "me/fea-111-other")
        self.assertEqual(self.d.host_label(root), "ENG-12550")

    def test_ticket_in_the_branch_when_the_directory_has_none(self):
        self.assertEqual(
            self.d.host_label(self.root("murre", "me/eng-12550-units")), "ENG-12550"
        )

    def test_directory_name_when_there_is_no_ticket(self):
        root = self.root("splatts-new-viewer", "me/splats")
        self.assertEqual(self.d.host_label(root), "splatts-new-viewer")

    def test_a_number_inside_a_longer_word_is_not_a_ticket(self):
        for name in ("devstack-2024", "frontend-3", "eng-12550x"):
            self.assertEqual(self.d.host_label(self.root(name)), name)

    def test_label_is_short_and_carries_no_url_syntax(self):
        label = self.d.host_label(self.root("a b&state=x#y%z-and-a-good-deal-more"))
        self.assertRegex(label, r"\A[A-Za-z0-9._-]{1,24}\Z")

    def test_detached_head_falls_back_to_the_directory_name(self):
        root = self.root("murre", "me/eng-12550")
        git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run([*git, "checkout", "-q", "--detach"], check=True)
        self.assertEqual(self.d.host_label(root), "murre")

    def test_a_removed_worktree_is_labelled_from_its_path(self):
        self.assertEqual(self.d.host_label(self.tmp / "eng-9999"), "ENG-9999")
        self.assertEqual(self.d.host_label(self.tmp / "gone"), "gone")

    def test_every_host_command_prints_the_label(self):
        root = self.root("eng-12550-units")
        host = "1.localhost#ENG-12550"
        self.assertEqual(self.printed(self.d.cmd_host_use, root), host + "\n")
        self.assertIn(host + " ", self.printed(self.d.cmd_host_ls, root))
        pin = self.printed(self.d.cmd_host_pin, root, number="1", reason="cb")
        self.assertIn(host + " pinned", pin)
        unpin = self.printed(self.d.cmd_host_unpin, root, number="1", force=False)
        self.assertIn(host + " unpinned", unpin)

    def test_use_prints_a_labelled_browse_url_and_writes_bare_config(self):
        root = self.root("eng-12550-units")
        files = [
            root / "packages/server/mise.local.toml",
            root / "packages/server/mise.test.local.toml",
            root / "packages/frontend-3/mise.local.toml",
        ]
        for f in files:
            f.parent.mkdir(parents=True, exist_ok=True)
        co = SimpleNamespace(root=root, main=self.tmp / "main")
        s = dict(name="fork", pg=5501, redis=6501, s3=9101, api=3101, fe=8201)
        out = io.StringIO()
        with (
            mock.patch.object(self.d, "cors"),
            contextlib.redirect_stdout(out),
        ):
            self.d.attach(s, co, None)
        self.assertIn("browse    http://1.localhost:8201/#ENG-12550\n", out.getvalue())
        self.assertIn("api       http://1.localhost:3101\n", out.getvalue())
        for f in files:
            self.assertNotIn("ENG-12550", f.read_text())
        fe = self.d.read_env(files[2])
        self.assertEqual(fe["HOST"], "1.localhost")
        self.assertEqual(fe["NUXT_PUBLIC_BASE_URL"], "http://1.localhost:8201")

    def test_signin_hands_the_frontend_its_label(self):
        root = self.root("eng-12550-units")
        for d in ("packages/server", "packages/frontend-3"):
            (root / d).mkdir(parents=True)
        (root / "packages/server/esmLoader.js").touch()
        self.d.TOKENS = self.tmp / "tokens"
        minted = SimpleNamespace(returncode=0, stdout='{"token": "t"}\n', stderr="")
        co = SimpleNamespace(root=root)
        with (
            mock.patch.object(self.d, "load_config", lambda: {"email": "a@b.c"}),
            mock.patch.object(self.d.subprocess, "run", return_value=minted),
            mock.patch.object(self.d, "host_label", lambda r: f"label of {r.name}"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            env = self.d.signin({"name": "fork"}, co, "1.localhost")
        self.assertEqual(env["DEVSTACK_HOST_LABEL"], "label of eng-12550-units")


class ForkSandboxTest(unittest.TestCase):
    """A fork's database names the source's chat sandboxes, and the cluster is shared."""

    KEY = "WORKFLOWS_HARNESS_ENABLED"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.d = load_devstack(self.tmp)
        self.root = self.tmp / "ENG-1"
        self.env = self.root / "packages/server/mise.local.toml"
        for package in ("server", "frontend-3"):
            (self.root / "packages" / package).mkdir(parents=True)
        self.env.write_text(f'[env]\n{self.KEY} = "true"\n')
        self.co = SimpleNamespace(root=self.root, main=self.tmp / "main", era="next")

    def call(self, command, **args):
        out = io.StringIO()
        with (
            mock.patch.object(self.d, "Checkout", lambda: self.co),
            mock.patch.object(self.d, "running", lambda s: True),
            mock.patch.object(self.d, "listening", lambda port: False),
            mock.patch.object(self.d, "applied", lambda s: set()),
            mock.patch.object(self.d, "local_migrations", lambda root: set()),
            mock.patch.object(self.d, "preflight"),
            mock.patch.object(self.d, "clone"),
            mock.patch.object(self.d, "cors"),
            mock.patch.object(self.d, "load_config", dict),
            contextlib.redirect_stdout(out),
        ):
            command(SimpleNamespace(host="eng1", **args))
        return out.getvalue()

    def fork(self, name="copy"):
        return self.call(self.d.cmd_fork, name=name, source=None, no_blobs=True)

    def use(self, stack):
        return self.call(self.d.cmd_use, stack=stack, force=False)

    def sandbox(self):
        return self.d.read_env(self.env).get(self.KEY)

    def test_a_fork_starts_with_the_chat_sandbox_off_and_says_so(self):
        printed = self.fork()
        self.assertEqual(self.sandbox(), "false")
        self.assertIn(self.KEY, printed)

    def test_using_the_fork_again_keeps_it_off(self):
        self.fork()
        self.use("copy")
        self.assertEqual(self.sandbox(), "false")

    def turn_on(self, namespace):
        text = self.env.read_text()
        self.assertIn(f'{self.KEY} = "false"\n', text)
        self.env.write_text(
            text.replace(
                f'{self.KEY} = "false"\n',
                f'{self.KEY} = "true"\nJOB_SYSTEM_NAMESPACE = "{namespace}"\n',
            )
        )

    def test_a_person_who_turned_it_on_keeps_it_on_in_their_own_namespace(self):
        self.fork()
        self.turn_on("conversion-copy")
        self.use("copy")
        self.assertEqual(self.sandbox(), "true")
        env = self.d.read_env(self.env)
        self.assertEqual(env.get("JOB_SYSTEM_NAMESPACE"), "conversion-copy")

    def test_a_new_fork_in_a_freed_slot_starts_off(self):
        self.fork()
        self.turn_on("conversion-copy")
        before = self.d.read_env(self.env)["POSTGRES_URL"]
        self.d.save_state({})
        self.fork("second")
        env = self.d.read_env(self.env)
        self.assertEqual(env["POSTGRES_URL"], before)
        self.assertEqual(self.sandbox(), "false")
        self.assertNotIn("JOB_SYSTEM_NAMESPACE", env)

    def test_going_back_to_the_base_brings_the_persons_own_setting_back(self):
        self.fork()
        self.use("next")
        self.assertEqual(self.sandbox(), "true")
        self.use("next")
        self.assertEqual(self.sandbox(), "true")

    def test_returning_to_the_fork_finds_it_off_again(self):
        self.fork()
        self.use("next")
        self.use("copy")
        self.assertEqual(self.sandbox(), "false")

    def test_a_fork_made_before_this_rule_is_left_alone(self):
        self.fork()
        state = self.d.load_state()
        del state["copy"]["sandbox"]
        self.d.save_state(state)
        self.use("next")
        self.use("copy")
        self.assertEqual(self.sandbox(), "true")

    def test_using_a_stack_leaves_the_setting_alone(self):
        self.use("next")
        self.assertEqual(self.sandbox(), "true")


if __name__ == "__main__":
    unittest.main()
