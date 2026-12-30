"""How momus, ariadne, grug and lacon take material and pick an engine."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(os.environ.get("SKILLS_DIR") or Path(__file__).parents[1] / "skills")
NAMES = ("momus", "ariadne", "grug", "lacon")
FAKE = '#!/bin/bash\necho "$0 $*" >> "$FAKE_LOG"\necho "reviewed: $(cat)"\n'


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        for name in ("claude", "grok"):
            (self.tmp / name).write_text(FAKE)
            (self.tmp / name).chmod(0o755)

    def call(self, name, *args, material="", **env):
        clean = {
            k: v
            for k, v in os.environ.items()
            if not k.endswith(("_ACTIVE", "_ENGINE"))
        }
        return subprocess.run(
            [str(SKILLS / name / name), *args],
            input=material,
            capture_output=True,
            text=True,
            check=False,
            cwd=self.tmp,
            env={
                **clean,
                "PATH": f"{self.tmp}:{os.environ['PATH']}",
                "XDG_STATE_HOME": str(self.tmp / "state"),
                "FAKE_LOG": str(self.tmp / "log"),
                **env,
            },
        )

    def each(self):
        for name in NAMES:
            with self.subTest(name):
                yield name, {f"{name.upper()}_ENGINE": "claude"}

    def test_material_comes_from_stdin_or_a_file(self):
        (self.tmp / "plan.md").write_text("from a file")
        for name, engine in self.each():
            piped = self.call(name, material="from a pipe", **engine)
            self.assertIn("reviewed: from a pipe", piped.stdout)
            filed = self.call(name, str(self.tmp / "plan.md"), **engine)
            self.assertIn("reviewed: from a file", filed.stdout)

    def test_blank_material_is_refused(self):
        for name, engine in self.each():
            result = self.call(name, material=" \n", **engine)
            self.assertEqual(result.returncode, 2)
            self.assertIn(f"{name}: material is empty", result.stderr)

    def test_a_missing_file_fails_without_a_review(self):
        for name, engine in self.each():
            self.assertNotEqual(self.call(name, "absent.md", **engine).returncode, 0)
        self.assertFalse((self.tmp / "log").exists())

    def test_a_pass_does_not_nest(self):
        for name, engine in self.each():
            active = {f"{name.upper()}_ACTIVE": "1"}
            result = self.call(name, material="x", **engine, **active)
            self.assertEqual(result.returncode, 2)
            self.assertIn("refusing to nest", result.stderr)

    def test_prompt_is_printed_without_a_review(self):
        for name, _ in self.each():
            result = self.call(name, "--prompt")
            self.assertEqual(result.returncode, 0)
            self.assertIn(name.capitalize(), result.stdout)
        self.assertFalse((self.tmp / "log").exists())

    def test_the_installed_link_works(self):
        for name, engine in self.each():
            link = self.tmp / f"{name}-link"
            link.symlink_to(SKILLS / name / name)
            result = subprocess.run(
                [str(link)],
                input="x",
                capture_output=True,
                text=True,
                check=True,
                env={**os.environ, **engine, "REVIEW_DRY": "1"},
            )
            self.assertIn("try claude", result.stdout)

    def test_the_work_folder_is_removed_once(self):
        # A second clean-up runs from the folder the first one deleted.
        rm = self.tmp / "rm"
        rm.write_text('#!/bin/bash\necho "$*" >> "$FAKE_LOG.rm"\n/bin/rm "$@"\n')
        rm.chmod(0o755)
        for name, engine in self.each():
            result = self.call(name, material="x", **engine)
            self.assertEqual(result.stderr.count("getcwd"), 0)
            cleanups = (self.tmp / "log.rm").read_text().split("\n")
            self.assertEqual(sum(c.startswith("-rf") for c in cleanups), 1)
            (self.tmp / "log.rm").unlink()

    def test_critic_engine_still_steers_momus(self):
        env = {"REVIEW_DRY": "1", "CRITIC_ENGINE": "grok"}
        self.assertIn("try grok", self.call("momus", material="x", **env).stdout)
        env["MOMUS_ENGINE"] = "claude"
        self.assertIn("try claude", self.call("momus", material="x", **env).stdout)


if __name__ == "__main__":
    unittest.main()
