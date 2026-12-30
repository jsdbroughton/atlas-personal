"""Round ledger for momus, ariadne and grug: three reviews, one ruling, then stop.

start   reads the material on stdin and prints the stage and the action on
        line one (`plan review 2`, `built rule`, `plan closed`), then the text
        it needs.
record  stores the review or the ruling that came back.

A critic sees only what is piped in, so without this each pass is a first pass
and finds something new. One file per round, so parallel critics never share one.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# Of 511 loops in the week to 2026-12-30, 81% ended by round 2 and 89% by round
# 3. The 7% that went past 5 made half the calls.
REVIEWS = 3
# Files this old are deleted. It does not end a loop: the session does.
KEEP = 14 * 24 * 3600
SESSION_VARS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GROK_SESSION_ID")
# Measured on transcripts of 2026-12-23..30: rounds of one loop mostly share
# 0.32-0.98 of their words, consecutive different subjects at most 0.26.
SAME = 0.32
PASSES = {"PROCEED", "CLEAR", "ENOUGH"}
VERDICT = re.compile(
    r"\b(PROCEED|REVISE|HALT|CLEAR|FRICTION|BLOCKED|ENOUGH|SMALLER|REFUSE)\b"
)


def words(text):
    return set(re.findall(r"[a-z0-9_./-]{4,}", text.lower()))


def same(a, b):
    a, b = words(a), words(b)
    return a == b or len(a & b) / len(a | b) >= SAME


def passed(output):
    found = VERDICT.search(output[max(output.rfind("Verdict"), 0) :])
    return bool(found) and found[1] in PASSES


def git(directory, *command):
    return subprocess.run(
        ["git", "-C", directory, *command],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    ).stdout


def tree(directory):
    """Changes when the work does. Empty outside a repo."""
    top = git(directory, "rev-parse", "--show-toplevel").strip()
    if not top:
        return ""
    parts = [git(top, "rev-parse", "HEAD"), git(top, "diff", "HEAD")]
    # git shows an untracked file by name only, so its edits need the file's own
    # size and time.
    names = git(top, "ls-files", "--others", "--exclude-standard", "-z")
    for name in filter(None, names.split("\0")):
        try:
            info = os.lstat(os.path.join(top, name))
        except OSError:
            continue
        parts.append(f"{name} {info.st_size} {info.st_mtime_ns}")
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def store(directory, session):
    """One folder for one session in one worktree."""
    root = git(directory, "rev-parse", "--show-toplevel").strip()
    root = f"{root or os.path.realpath(directory)}\n{session}"
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(state, "review-rounds", hashlib.sha256(root.encode()).hexdigest()[:16])


def load(folder):
    entries = []
    for path in folder.glob("*.json"):
        try:
            entry = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        entries.append(entry)
    return sorted(entries, key=lambda e: e["at"])


def loop_of(entries, name, stage, material):
    """This critic's rounds on this subject since it last passed or was restarted."""
    mine = [e for e in entries if (e["name"], e["stage"]) == (name, stage)]
    chain, texts = [], [material]
    for entry in reversed(mine):
        if any(same(entry["material"], text) for text in texts):
            if entry["kind"] == "review" and passed(entry["output"]):
                break
            chain.insert(0, entry)
            texts.append(entry["material"])
            if entry.get("again"):
                break
    return chain


def start(args, material):
    entries = load(store(args.dir, args.session))
    loop = [] if args.again else loop_of(entries, args.name, args.stage, material)
    rulings = [e for e in loop if e["kind"] == "ruling"]
    if rulings:
        # Work built after a plan's ruling is a new thing to look at, whether or
        # not the caller set the stage. Only the plan stage reopens, so it ends.
        if args.stage == "plan" and rulings[-1].get("tree", "") != tree(args.dir):
            args.stage = "built"
            return start(args, material)
        return "closed", rulings[-1]["output"]
    if len(loop) < REVIEWS:
        text = "".join(
            f"\n\n# Your round {i} review\n\n{e['output']}"
            for i, e in enumerate(loop, 1)
        )
        return f"review {len(loop) + 1}", text
    # The other critics show where two of them pull in opposite directions. Their
    # material is worded too differently to match by words (0.15-0.29), so each
    # review carries the start of what it was about.
    began = loop[0]["at"]
    others = [e for e in entries if e["name"] != args.name and e["at"] >= began]
    history = "".join(
        f"\n\n## {e['name']} {e['kind']} ({e['stage']})"
        f"\n\nAbout: {e['material'][:400]}\n\n{e['output']}"
        for e in sorted(loop + others, key=lambda e: e["at"])
    )
    return "rule", f"# Latest material\n\n{material}\n\n# Rounds so far{history}"


def record(args, material):
    folder = store(args.dir, args.session)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in folder.parent.glob("*/*.json"):
        if old.stat().st_mtime < time.time() - KEEP:
            old.unlink(missing_ok=True)
    now = time.time()
    entry = {
        "at": now,
        "name": args.name,
        "stage": args.stage,
        "kind": args.kind,
        "again": args.again,
        "tree": tree(args.dir),
        "material": material,
        "output": Path(args.output).read_text(),
    }
    target = folder / f"{time.time_ns()}-{os.getpid()}.json"
    partial = target.with_suffix(".tmp")
    partial.write_text(json.dumps(entry))
    partial.rename(target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["start", "record"])
    parser.add_argument("--name", required=True)
    parser.add_argument("--dir", required=True)
    parser.add_argument(
        "--session",
        default=next((os.environ[v] for v in SESSION_VARS if os.environ.get(v)), ""),
    )
    parser.add_argument("--stage", choices=["plan", "built"], default="plan")
    parser.add_argument("--again", action="store_true")
    parser.add_argument("--kind", choices=["review", "ruling"], default="review")
    parser.add_argument("--output")
    args = parser.parse_args()
    material = sys.stdin.read()
    if args.command == "record":
        record(args, material)
        return
    action, text = start(args, material)
    print(f"{args.stage} {action}")
    print(text)


if __name__ == "__main__":
    main()
