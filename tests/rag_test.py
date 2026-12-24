"""Checks for bin/rag with a stand-in reviewer. Run: python3 tests/rag_test.py

Planted secrets are put together at run time, so this file holds none.
"""
import os
import pathlib
import subprocess
import tempfile
import unittest

RAG = str(pathlib.Path(__file__).resolve().parent.parent / "bin/rag")
TOKEN = "gh" + "p_" + "a1B2" * 10


class Rag(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        (self.dir / "bin").mkdir()
        self.git("init", "-qb", "main")
        self.commit("base", {"README.md": "hello\n"})
        self.git("checkout", "-qb", "work")
        self.reviewer("VERDICT: GREEN")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=self.repo, check=True, capture_output=True)

    def commit(self, message, files):
        for name, data in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data if isinstance(data, bytes) else data.encode())
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def reviewer(self, answer, code=0):
        """A `claude` that keeps what it was sent and gives this answer."""
        (self.dir / "answer").write_text(answer + "\n")
        fake = self.dir / "bin/claude"
        fake.write_text(f"#!/bin/sh\ncat > '{self.dir}/sent'\ncat '{self.dir}/answer'\nexit {code}\n")
        fake.chmod(0o755)

    def rag(self):
        env = {**os.environ, "PATH": f"{self.dir}/bin:{os.environ['PATH']}", "RAG_ENGINE": "claude"}
        done = subprocess.run([RAG, "main"], check=False, cwd=self.repo, env=env, capture_output=True, text=True)
        self.out = done.stdout
        return done.returncode, done.stdout.strip().split("\n")[-1].rsplit(" ", 1)[0]

    def sent(self):
        path = self.dir / "sent"
        return path.read_text() if path.exists() else ""

    def test_clean(self):
        self.commit("add", {"a.md": "fine\n"})
        self.assertEqual(self.rag(), (0, "RAG: GREEN"))
        self.assertIn("fine", self.sent())

    def test_secret_taken_out_again_is_red_unsent_and_unprinted(self):
        self.commit("oops", {"a.md": f"t = {TOKEN}\n"})
        self.commit("fix", {"a.md": "t = $TOKEN\n"})
        self.assertEqual(self.rag(), (1, "RAG: RED"))
        self.assertEqual(self.sent(), "")
        self.assertNotIn(TOKEN, self.out)

    def test_secret_in_a_message(self):
        self.commit(f"used {TOKEN}", {"a.md": "fine\n"})
        self.assertEqual(self.rag()[0], 1)

    def test_credential_file_taken_out_again(self):
        self.commit("oops", {"x/.env": "A=1\n"})
        (self.repo / "x/.env").unlink()
        self.commit("fix", {"a.md": "fine\n"})
        self.assertEqual(self.rag()[0], 1)

    def test_words_taken_out_again_reach_the_reviewer(self):
        self.commit("notes", {"a.md": "Acme will not renew\n"})
        self.commit("tidy", {"a.md": "fine\n"})
        self.rag()
        self.assertIn("a.md: Acme will not renew", self.sent())

    def test_unread_image_is_never_green(self):
        self.commit("add", {"a.png": b"\x89PNG\0\0"})
        self.assertEqual(self.rag(), (0, "RAG: AMBER"))
        (self.repo / "a.png").unlink()
        self.commit("take it out", {"a.md": "fine\n"})
        self.assertEqual(self.rag(), (0, "RAG: AMBER"))

    def test_finding_beats_a_softer_verdict(self):
        self.commit("add", {"a.md": "x\n"})
        self.reviewer("- RED `a.md`: bad. Fix: stop.\n\nVERDICT: GREEN")
        self.assertEqual(self.rag(), (1, "RAG: RED"))

    def test_not_judged(self):
        self.assertEqual(self.rag()[0], 2)  # nothing to check
        self.commit("add", {"a.md": "x\n"})
        for answer, code in (("Looks good to me", 0), ("VERDICT: GREEN", 1)):
            self.reviewer(answer, code)
            self.assertEqual(self.rag()[0], 2)
        self.reviewer("VERDICT: GREEN")
        self.commit("lots", {"b.md": "word " * 90_000})
        self.assertEqual(self.rag()[0], 2)


if __name__ == "__main__":
    unittest.main()
