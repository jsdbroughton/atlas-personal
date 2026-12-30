"""Round ledger for momus, ariadne and grug: two reviews, one ruling, then stop.

start   reads the material on stdin and prints the action on line one
        (`review 1`, `review 2`, `rule` or `closed`), then the text it needs.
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

REVIEWS = 2
WINDOW = 24 * 3600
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


def store(directory):
    top = subprocess.run(
        ["git", "-C", directory, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    root = top or os.path.realpath(directory)
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(state, "review-rounds", hashlib.sha256(root.encode()).hexdigest()[:16])


def load(folder):
    cutoff = time.time() - WINDOW
    entries = []
    for path in folder.glob("*.json"):
        try:
            entry = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if entry["at"] >= cutoff:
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
    entries = load(store(args.dir))
    loop = [] if args.again else loop_of(entries, args.name, args.stage, material)
    rulings = [e for e in loop if e["kind"] == "ruling"]
    if rulings:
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
    folder = store(args.dir)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in folder.glob("*.json"):
        if old.stat().st_mtime < time.time() - WINDOW:
            old.unlink(missing_ok=True)
    now = time.time()
    entry = {
        "at": now,
        "name": args.name,
        "stage": args.stage,
        "kind": args.kind,
        "again": args.again,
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
    print(action)
    print(text)


if __name__ == "__main__":
    main()
