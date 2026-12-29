#!/usr/bin/env python3
"""Unit tests for devstack's numbered host pool (allocate/reuse/pin/recycle).

Pure path-existence + JSON state, no docker/db/git dependency, so it runs
standalone: `python3 -I test_host_pool.py`. The rest of devstack isn't
covered here; it depends on live docker/postgres/worktree state.
"""

import importlib.util
import shutil
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
