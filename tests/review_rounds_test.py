"""momus, ariadne and grug stop after three rounds and one ruling."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(os.environ.get("SKILLS_DIR") or Path(__file__).parents[1] / "skills")
PLAN = "OBJECTIVE close both findings on the capture skill. PLAN the critic reads person-window itself and fails closed. "
OTHER = "OBJECTIVE choose a queue for nightly exports. PLAN keep postgres, add retries, alert when backlog exceeds an hour. "

# Stands in for the model: logs which prompt it got, answers with $VERDICT.
FAKE = """#!/bin/bash
while [[ $# -gt 0 ]]; do [[ $1 == --system-prompt ]] && prompt=$2; shift; done
cat > "$FAKE_LOG.material"
kind=review
[[ $prompt == *"reviewed this before"* ]] && kind=later
[[ $prompt == "# Solomon"* ]] && kind=arbiter
echo $kind >> "$FAKE_LOG"
[[ $kind == arbiter ]] && printf '## Ruling\\n### Verdict\\nSETTLED\\n' && exit
printf '### Issues\\n- objection-%s\\n### Verdict\\n%s\\n' "$(wc -l < "$FAKE_LOG" | tr -d ' ')" "$VERDICT"
"""


class Rounds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.log = self.tmp / "log"
        self.log.touch()
        (self.tmp / "work").mkdir()
        fake = self.tmp / "claude"
        fake.write_text(FAKE)
        fake.chmod(0o755)

    def call(self, name, material, verdict="REVISE", cwd="work", **env):
        clean = {k: v for k, v in os.environ.items() if not k.endswith("_ACTIVE")}
        return subprocess.run(
            [str(SKILLS / name / name)],
            input=material,
            capture_output=True,
            text=True,
            check=True,
            cwd=self.tmp / cwd,
            env={
                **clean,
                "PATH": f"{self.tmp}:{os.environ['PATH']}",
                "XDG_STATE_HOME": str(self.tmp / "state"),
                "FAKE_LOG": str(self.log),
                "VERDICT": verdict,
                "CLAUDE_CODE_SESSION_ID": "one",
                f"{name.upper()}_ENGINE": "claude",
                **env,
            },
        ).stdout

    def runs(self):
        return self.log.read_text().split()

    def test_seven_calls_cost_three_reviews_and_one_ruling(self):
        for name in ("momus", "ariadne", "grug"):
            with self.subTest(name):
                self.log.write_text("")
                outs = [self.call(name, f"{PLAN} revision{i}") for i in range(7)]
                self.assertEqual(self.runs(), ["review", "later", "later", "arbiter"])
                self.assertIn("SETTLED", outs[-1])

    def test_second_round_sees_the_first_review(self):
        self.call("momus", PLAN)
        self.call("momus", PLAN)
        self.assertIn("objection-1", (self.tmp / "log.material").read_text())

    def test_arbiter_sees_both_critics(self):
        self.call("momus", PLAN)
        self.call("ariadne", PLAN, "FRICTION")
        for _ in range(3):
            self.call("momus", PLAN)
        material = (self.tmp / "log.material").read_text()
        for n in (1, 2, 3, 4):
            self.assertIn(f"objection-{n}", material)

    def test_another_subject_the_built_stage_and_a_person_start_afresh(self):
        for _ in range(4):
            self.call("momus", PLAN)
        self.call("momus", OTHER)
        self.call("momus", PLAN, REVIEW_STAGE="built")
        self.call("momus", PLAN, REVIEW_AGAIN="1")
        self.assertEqual(self.runs()[4:], ["review"] * 3)

    def test_a_restart_gets_its_own_rounds_and_ruling(self):
        for _ in range(4):
            self.call("momus", PLAN)
        self.call("momus", PLAN, REVIEW_AGAIN="1")
        for _ in range(4):
            self.call("momus", PLAN)
        self.assertEqual(self.runs()[4:], ["review", "later", "later", "arbiter"])

    def test_arbiter_does_not_get_this_critics_other_subject(self):
        for material in (PLAN, OTHER, PLAN, PLAN, PLAN):
            self.call("momus", material)
        self.assertEqual(self.runs()[-1], "arbiter")
        material = (self.tmp / "log.material").read_text()
        self.assertIn("objection-1", material)
        self.assertNotIn("objection-2", material)

    def test_another_session_or_worktree_starts_afresh(self):
        for _ in range(4):
            self.call("momus", PLAN)
        (self.tmp / "elsewhere").mkdir()
        self.call("momus", PLAN, CLAUDE_CODE_SESSION_ID="two")
        self.call("momus", PLAN, cwd="elsewhere")
        self.assertEqual(self.runs()[4:], ["review"] * 2)

    def test_a_loop_lasts_as_long_as_its_session(self):
        self.call("momus", PLAN)
        for path in (self.tmp / "state").rglob("*.json"):
            entry = json.loads(path.read_text())
            entry["at"] -= 3 * 24 * 3600
            path.write_text(json.dumps(entry))
        self.call("momus", PLAN)
        self.assertEqual(self.runs(), ["review", "later"])

    def test_work_built_after_a_ruling_is_reviewed_without_the_setting(self):
        work = self.tmp / "work"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(work)]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "commit", "-qm", "x", "--allow-empty"], check=True)
        (work / "new").mkdir()
        (work / "new" / "built.py").write_text("untracked before the ruling")
        for _ in range(5):
            self.call("momus", PLAN)
        self.assertEqual(self.runs(), ["review", "later", "later", "arbiter"])
        for i in range(6):
            (work / "new" / "built.py").write_text("x" * i)
            self.call("momus", PLAN)
        self.assertEqual(self.runs()[4:], ["review", "later", "later", "arbiter"])

    def test_rag_and_lacon_are_never_ruled_on(self):
        engine = SKILLS / "momus/scripts/review-engine.sh"
        for name in ("rag", "lacon"):
            with self.subTest(name):
                self.log.write_text("")
                script = (
                    f'NAME={name} PROMPT=p MATERIAL="{PLAN}"; . {engine}; review_run'
                )
                for _ in range(4):
                    subprocess.run(
                        ["bash", "-euo", "pipefail", "-c", script],
                        check=True,
                        capture_output=True,
                        cwd=self.tmp / "work",
                        env={
                            **os.environ,
                            "PATH": f"{self.tmp}:{os.environ['PATH']}",
                            "XDG_STATE_HOME": str(self.tmp / "state"),
                            "FAKE_LOG": str(self.log),
                            "VERDICT": "RED",
                            "REVIEW_ENGINE_OVERRIDE": "claude",
                        },
                    )
                self.assertEqual(self.runs(), ["review"] * 4)

    def test_a_pass_ends_the_loop(self):
        self.call("momus", PLAN)
        self.call("momus", PLAN, "PROCEED")
        self.call("momus", PLAN)
        self.assertEqual(self.runs(), ["review", "later", "review"])

    def test_an_unwritable_ledger_does_not_stop_a_review(self):
        (self.tmp / "state").write_text("a file, not a folder")
        self.assertIn("REVISE", self.call("momus", PLAN))


if __name__ == "__main__":
    unittest.main()
