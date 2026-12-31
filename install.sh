#!/usr/bin/env bash
# Wire this clone into the local machine. Links are absolute and stay uncommitted.
set -euo pipefail

repo=$(cd "$(dirname "$0")" && pwd -P)
atlas_main="${1:-}"

if [[ -n "$atlas_main" && ! -f "$atlas_main/atlas/scripts/sync-agents.py" ]]; then
  echo "install: $atlas_main has no atlas/scripts/sync-agents.py" >&2
  exit 1
fi

mkdir -p "$HOME/.local/bin"
for name in momus ariadne grug lacon descope-connectors; do
  chmod +x "$repo/skills/$name/$name"
  ln -sfn "$repo/skills/$name/$name" "$HOME/.local/bin/$name"
done
ln -sfn "$repo/skills/momus/momus" "$HOME/.local/bin/critic"
ln -sfn "$repo/skills/worktree-named-host/devstack" "$HOME/.local/bin/devstack"
ln -sfn "$repo/bin/atlas-worktree-setup" "$HOME/.local/bin/atlas-worktree-setup"
chmod +x "$repo/bin/budget-watch"
ln -sfn "$repo/bin/budget-watch" "$HOME/.local/bin/budget-watch"
chmod +x "$repo/bin/rag" "$repo/bin/rag-scan"
ln -sfn "$repo/bin/rag" "$HOME/.local/bin/rag"
ln -sfn "$repo/kits/atlas-location/atlas-location" "$HOME/.local/bin/atlas-location"
chmod +x "$repo/skills/momus/scripts/review-engine.sh"

# Point a harness's required filename at AGENTS.md. The repo keeps one file.
link_file() {
  local target="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  if [[ -L "$dest" || ! -e "$dest" ]]; then
    ln -sfn "$target" "$dest"
  elif [[ -f "$dest" ]]; then
    local bak="${dest}.bak.$(date +%Y%m%d%H%M%S)"
    mv "$dest" "$bak"
    ln -sfn "$target" "$dest"
    echo "install: moved previous $dest to $bak"
  else
    echo "install: $dest exists and is not a file or link" >&2
    exit 1
  fi
}

link_file "$repo/AGENTS.md" "$HOME/.claude/CLAUDE.md"
link_file "$repo/AGENTS.md" "$HOME/.codex/AGENTS.md"
link_file "$repo/AGENTS.md" "$HOME/.grok/AGENTS.md"

cursor_rule="$HOME/.cursor/rules/atlas-personal.mdc"
mkdir -p "$(dirname "$cursor_rule")"
cat >"$cursor_rule" <<EOF
---
description: Personal standing instructions live in AGENTS.md
alwaysApply: true
---

Follow the standing instructions in \`$repo/AGENTS.md\`. Read that file. It applies in every harness.
EOF

# Every-repo skills, and kits (skills with their own tooling).
# A skills/<repo>/<name> directory stays for atlas sync.
link_skill() {
  local src="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  if [[ -L "$dest" || ! -e "$dest" ]]; then
    ln -sfn "$src" "$dest"
  else
    echo "install: left existing $dest in place"
  fi
}

for skill in "$repo"/skills/* "$repo"/kits/*; do
  [[ -f "$skill/SKILL.md" ]] || continue
  name=$(basename "$skill")
  for root in \
    "$HOME/.agents/skills" \
    "$HOME/.claude/skills" \
    "$HOME/.grok/skills" \
    "$HOME/.codex/skills" \
    "$HOME/.cursor/skills"
  do
    link_skill "$skill" "$root/$name"
  done
done

# Claude Code sub-agents only. Codex and Grok start light enough without one.
for agent in "$repo"/agents/*.md; do
  [[ -f "$agent" ]] || continue
  link_skill "$agent" "$HOME/.claude/agents/$(basename "$agent")"
done

python3 - "$HOME/.zshenv" "$repo" <<'PY'
import pathlib, shlex, sys

path, repo = sys.argv[1], sys.argv[2]
file = pathlib.Path(path)
text = file.read_text() if file.exists() else ""
begin, end = "# atlas-personal:begin", "# atlas-personal:end"
# Grok imports ~/.claude/skills although the links above already put every
# personal skill in ~/.grok/skills. The import costs about 4.4k tokens a session.
block = (
    f"{begin}\nexport ATLAS_PERSONAL_DIR={shlex.quote(repo)}\n"
    f"export GROK_CLAUDE_SKILLS_ENABLED=false\n{end}\n"
)
if begin in text and end in text:
    pre, _, rest = text.partition(begin)
    _, _, post = rest.partition(end)
    if post.startswith("\n"):
        post = post[1:]
    file.write_text(pre + block + post)
elif "ATLAS_PERSONAL_DIR" in text:
    print("install: ~/.zshenv already sets ATLAS_PERSONAL_DIR; left it unchanged")
else:
    prefix = text
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    if prefix.strip():
        prefix += "\n"
    file.write_text(prefix + block)
PY

# budget-watch prompt hooks. Each harness keeps its own hooks; this adds one
# entry and backs the file up first. Re-running finds the entry and stops.
python3 - "$HOME/.local/bin/budget-watch" "$repo/bots/budget-watch-rule.md" <<'PY'
import json, pathlib, shutil, sys, time

bw, rule_file = sys.argv[1], pathlib.Path(sys.argv[2])
home = pathlib.Path.home()
stamp = time.strftime("%Y%m%d%H%M%S")

def backup(path):
    if path.exists():
        shutil.copy2(path, f"{path}.bak.{stamp}")

def add_prompt_hook(path, entry):
    if not path.is_file():
        print(f"install: {path} is absent; no budget-watch hook added there")
        return False
    data = json.loads(path.read_text())
    groups = data.setdefault("hooks", {}).setdefault("UserPromptSubmit", [])
    if any(bw in h.get("command", "") for g in groups for h in g.get("hooks", [])):
        return False
    backup(path)
    groups.append({"hooks": [entry]})
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(f"install: added the budget-watch prompt hook to {path}")
    return True

add_prompt_hook(home / ".claude/settings.json",
                {"type": "command", "command": f"{bw} hook claude", "timeout": 30})
if add_prompt_hook(home / ".codex/hooks.json",
                   {"type": "command", "command": f"{bw} hook codex", "timeout": 30,
                    "statusMessage": "Checking provider budget"}):
    print("install: Codex runs a new hook only once trusted: open codex, run /hooks, trust the budget-watch hook")

grok = home / ".grok/hooks/budget-watch.json"
grok_hooks = {"hooks": {
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{bw} hook grok", "timeout": 30}]}],
    "Stop": [{"hooks": [{"type": "command", "command": f"{bw} grok-stop", "timeout": 10}]}],
    "StopFailure": [{"hooks": [{"type": "command", "command": f"{bw} grok-failure", "timeout": 30}]}],
}}
text = json.dumps(grok_hooks, indent=2) + "\n"
if (home / ".grok").is_dir() and (not grok.exists() or grok.read_text() != text):
    grok.parent.mkdir(parents=True, exist_ok=True)
    backup(grok)
    grok.write_text(text)
    print(f"install: wrote {grok}")

# An hourly recheck tells Jonathon a blocked pool has reset when no prompt runs around the reset.
# It is launchd and not an Orca automation, which would spend an agent run on every check.
if sys.platform == "darwin":
    import os, plistlib, subprocess
    label = "com.jonathonbroughton.budget-watch-recheck"
    job = home / f"Library/LaunchAgents/{label}.plist"
    path = [home / ".local/bin", home / ".local/share/mise/shims", "/opt/homebrew/bin", "/usr/local/bin",
            "/usr/bin", "/bin"]
    plist = plistlib.dumps({
        "Label": label,
        "ProgramArguments": [bw, "recheck"],
        "EnvironmentVariables": {"PATH": ":".join(map(str, path))},
        "StandardErrorPath": str(home / "Library/Logs/budget-watch-recheck.log"),
        "StartInterval": 3600,
        "RunAtLoad": True,
    })
    domain = f"gui/{os.getuid()}"
    loaded = subprocess.run(["launchctl", "print", f"{domain}/{label}"], capture_output=True).returncode == 0
    if not loaded or not job.exists() or job.read_bytes() != plist:
        job.parent.mkdir(parents=True, exist_ok=True)
        job.write_bytes(plist)
        if loaded:
            subprocess.run(["launchctl", "bootout", f"{domain}/{label}"], capture_output=True)
        done = subprocess.run(["launchctl", "bootstrap", domain, str(job)], capture_output=True, text=True)
        print(f"install: loaded the hourly budget-watch recheck ({job})" if done.returncode == 0
              else f"install: could not load {job}: {done.stderr.strip()}")

# The report-only home bots get the rule in their own SOUL.md. Ulmo's lives in this repo.
begin, end = "<!-- budget-watch:begin -->", "<!-- budget-watch:end -->"
block = f"{begin}\n{rule_file.read_text().strip()}\n{end}\n"
for name in ("poppins", "wassup", "replies-you-owe"):
    soul = home / ".orca/bots" / name / "SOUL.md"
    if not soul.is_file() or soul.is_symlink():
        continue
    text = soul.read_text()
    if begin in text and end in text:
        pre, _, rest = text.partition(begin)
        new = pre + block + rest.partition(end)[2].lstrip("\n")
    else:
        new = text.rstrip("\n") + "\n\n" + block
    if new != text:
        backup(soul)
        soul.write_text(new)
        print(f"install: budget-watch rule in {soul}")
PY

# Puts its session-start hook back if it went missing. It stays off until
# `atlas-location enable`, and after `atlas-location disable`.
"$repo/kits/atlas-location/atlas-location" ensure || echo "install: atlas-location could not check its hook"

if [[ -n "$atlas_main" ]]; then
  dest="$atlas_main/personal"
  if [[ -L "$dest" ]]; then
    ln -sfn "$repo" "$dest"
  elif [[ -e "$dest" ]]; then
    moved="${dest}.bak.$(date +%Y%m%d%H%M%S)"
    mv "$dest" "$moved"
    ln -sfn "$repo" "$dest"
    echo "install: moved $dest to $moved"
  else
    ln -sfn "$repo" "$dest"
  fi

  # setup owns this file. Add one key to [env] and leave every other personal
  # value where it is, including keys written after setup.
  python3 - "$atlas_main/mise.local.toml" "$repo" <<'PY'
import pathlib, re, sys

path, repo = sys.argv[1], sys.argv[2]
file = pathlib.Path(path)
if not file.is_file():
    print(f"install: {path} is absent — run mise run setup in the atlas checkout, then re-run install")
    sys.exit(0)
text = file.read_text()
begin, end = "# atlas-personal:begin", "# atlas-personal:end"
quoted = '"' + repo.replace("\\", "\\\\").replace('"', '\\"') + '"'
block = f"{begin}\nATLAS_PERSONAL_DIR = {quoted}\n{end}\n"
if begin in text and end in text:
    pre, _, rest = text.partition(begin)
    _, _, post = rest.partition(end)
    if post.startswith("\n"):
        post = post[1:]
    new = pre + block + post
elif re.search(r"(?m)^ATLAS_PERSONAL_DIR\s*=", text):
    print("install: mise.local.toml already sets ATLAS_PERSONAL_DIR; left it unchanged")
    sys.exit(0)
elif re.search(r"(?m)^\[env\]\s*$", text):
    new = re.sub(r"(?m)^\[env\]\s*$", "[env]\n" + block.rstrip("\n"), text, count=1)
    if not new.endswith("\n"):
        new += "\n"
else:
    new = "[env]\n" + block + ("\n" if text and not text.startswith("\n") else "") + text
mode = file.stat().st_mode
file.write_text(new)
file.chmod(mode)
print(f"install: set ATLAS_PERSONAL_DIR in {path}")
PY
fi

if [[ -n "$atlas_main" ]]; then
  # Claude Code only: switch off the claude.ai connectors atlas sessions do not
  # use, for the checkout and each of its worktrees.
  atlas_paths=()
  while IFS= read -r line; do
    atlas_paths+=("$line")
  done < <(git -C "$atlas_main" worktree list --porcelain | sed -n 's/^worktree //p')
  "$repo/skills/descope-connectors/descope-connectors" "$atlas_main" "${atlas_paths[@]}" ||
    echo "install: descope-connectors did not finish; run it again"
fi

echo "install: commands on ~/.local/bin, harnesses pointed at AGENTS.md, ATLAS_PERSONAL_DIR=$repo"
if [[ -n "$atlas_main" ]]; then
  echo "install: next, from the atlas checkout: mise run agents-sync"
fi
