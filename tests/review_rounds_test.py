"""momus, ariadne and grug stop after two rounds and one ruling."""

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
[[ $prompt == *"second and last round"* ]] && kind=second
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

    def call(self, name, material, verdict="REVISE", **env):
        clean = {k: v for k, v in os.environ.items() if not k.endswith("_ACTIVE")}
        return subprocess.run(
            [str(SKILLS / name / name)],
            input=material,
            capture_output=True,
            text=True,
            check=True,
            cwd=self.tmp / "work",
            env={
                **clean,
                "PATH": f"{self.tmp}:{os.environ['PATH']}",
                "XDG_STATE_HOME": str(self.tmp / "state"),
                "FAKE_LOG": str(self.log),
                "VERDICT": verdict,
                f"{name.upper()}_ENGINE": "claude",
                **env,
            },
        ).stdout

    def runs(self):
        return self.log.read_text().split()

    def test_eight_rounds_cost_two_reviews_and_one_ruling(self):
        for name in ("momus", "ariadne", "grug"):
            with self.subTest(name):
                self.log.write_text("")
                outs = [self.call(name, f"{PLAN} revision{i}") for i in range(8)]
                self.assertEqual(self.runs(), ["review", "second", "arbiter"])
                self.assertIn("SETTLED", outs[-1])

    def test_second_round_sees_the_first_review(self):
        self.call("momus", PLAN)
        self.call("momus", PLAN)
        self.assertIn("objection-1", (self.tmp / "log.material").read_text())

    def test_arbiter_sees_both_critics(self):
        self.call("momus", PLAN)
        self.call("ariadne", PLAN, "FRICTION")
        self.call("momus", PLAN)
        self.call("momus", PLAN)
        material = (self.tmp / "log.material").read_text()
        for n in (1, 2, 3):
            self.assertIn(f"objection-{n}", material)

    def test_another_subject_the_built_stage_and_a_person_start_afresh(self):
        for _ in range(3):
            self.call("momus", PLAN)
        self.call("momus", OTHER)
        self.call("momus", PLAN, REVIEW_STAGE="built")
        self.call("momus", PLAN, REVIEW_AGAIN="1")
        self.assertEqual(self.runs()[3:], ["review"] * 3)

    def test_a_restart_gets_its_own_rounds_and_ruling(self):
        for _ in range(3):
            self.call("momus", PLAN)
        self.call("momus", PLAN, REVIEW_AGAIN="1")
        for _ in range(3):
            self.call("momus", PLAN)
        self.assertEqual(self.runs()[3:], ["review", "second", "arbiter"])

    def test_arbiter_does_not_get_this_critics_other_subject(self):
        for material in (PLAN, OTHER, PLAN, PLAN):
            self.call("momus", material)
        self.assertEqual(self.runs()[-1], "arbiter")
        material = (self.tmp / "log.material").read_text()
        self.assertIn("objection-1", material)
        self.assertNotIn("objection-2", material)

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
        self.assertEqual(self.runs(), ["review", "second", "review"])

    def test_an_unwritable_ledger_does_not_stop_a_review(self):
        (self.tmp / "state").write_text("a file, not a folder")
        self.assertIn("REVISE", self.call("momus", PLAN))


if __name__ == "__main__":
    unittest.main()
