#!/usr/bin/env bash
# Shared runner for momus, ariadne, grug, and lacon.
# Lives in the momus skill: atlas sync copies one skill directory, so a
# repo-root script would not travel with the synced commands. Ariadne and
# grug source ../momus/scripts/review-engine.sh, which is the same relative
# path in this repo and under a repo's .agents/skills/.
#
# Uses the same provider that called it, at that provider's capable model.
# A Grok session uses Grok. A Claude session uses Claude. A ChatGPT session
# uses ChatGPT, which is the `codex` command. It does not switch provider.
# An engine override forces one provider.
#
# Capable models (one home for these ids):
#   grok     grok-4.7       `grok models` default
#   claude   opus           ~/.claude/settings.json model alias
#   codex    gpt-5.6-sol    ~/.codex/config.toml model
#
# momus, ariadne and grug get three rounds on one subject in one session and
# worktree, then arbiter.md rules once and later calls print that ruling
# (rounds.py). Work changed after a plan's ruling starts the built stage, with
# its own count; REVIEW_STAGE=built starts it sooner. REVIEW_AGAIN=1 reviews
# afresh.
#
# REVIEW_DRY=1 prints the caller and the provider and does not run a model.
# MOMUS_ENGINE / GRUG_ENGINE / ARIADNE_ENGINE / LACON_ENGINE forces one
# provider. `chatgpt` is the same provider as `codex`.

review_capable_model() {
  case "$1" in
    grok) printf '%s\n' grok-4.7 ;;
    claude) printf '%s\n' opus ;;
    codex) printf '%s\n' gpt-5.6-sol ;;
    *) return 1 ;;
  esac
}

# Prints "engine model". Engine may be empty. Model is the caller's own
# model when its process named one, which may be a lesser variant.
review_detect_caller() {
  python3 - "$@" <<'PY'
import os, shlex, subprocess, sys

override = sys.argv[1] if len(sys.argv) > 1 else ""
agents = {
    "grok": "grok",
    "claude": "claude",
    "codex": "codex",
    "chatgpt": "codex",
    "cursor-agent": "cursor",
}

def argv_of(pid):
    try:
        out = subprocess.check_output(
            ["ps", "-ww", "-o", "args=", "-p", str(pid)], text=True
        )
    except (subprocess.CalledProcessError, OSError):
        return []
    text = out.strip()
    if not text:
        return []
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()

def ppid_of(pid):
    try:
        out = subprocess.check_output(
            ["ps", "-o", "ppid=", "-p", str(pid)], text=True
        ).strip()
    except (subprocess.CalledProcessError, OSError):
        return 1
    return int(out) if out.isdigit() else 1

def model_of(argv):
    for i, arg in enumerate(argv):
        if arg in ("-m", "--model") and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--model="):
            return arg.split("=", 1)[1]
    return ""

env_engine = override
if not env_engine:
    if os.environ.get("GROK_AGENT"):
        env_engine = "grok"
    elif os.environ.get("CURSOR_AGENT") or os.environ.get("CURSOR_INVOKED_AS"):
        env_engine = "cursor"
    elif os.environ.get("CODEX_SANDBOX") or os.environ.get("CODEX_THREAD_ID"):
        env_engine = "codex"
    elif os.environ.get("CLAUDECODE"):
        env_engine = "claude"

engine = env_engine
model = ""
pid = os.getppid()
for _ in range(25):
    if pid <= 1:
        break
    argv = argv_of(pid)
    base = os.path.basename(argv[0]) if argv else ""
    mapped = agents.get(base, "")
    if mapped and not engine:
        engine = mapped
    if mapped and (not env_engine or mapped == env_engine) and not model:
        found = model_of(argv)
        if found:
            model = found
    pid = ppid_of(pid)

print(f"{engine} {model}".rstrip())
PY
}

# Provider family of a model id. A cursor session on sonnet is Claude, and
# one on a gpt model is ChatGPT.
review_lower() {
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]'
}

review_normalize_engine() {
  case "$(review_lower "$1")" in
    chatgpt|codex) printf '%s\n' codex ;;
    grok|claude) printf '%s\n' "$(review_lower "$1")" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

review_family() {
  local id
  id="$(review_lower "$1")"
  case "$id" in
    grok*) printf '%s\n' grok ;;
    claude*|opus*|sonnet*|haiku*|fable*) printf '%s\n' claude ;;
    gpt*|chatgpt*|codex*|o3*|o4*) printf '%s\n' codex ;;
    *) printf '%s\n' "" ;;
  esac
}

# One line, "engine model": the caller's own provider.
review_candidates() {
  local caller_engine="$1" caller_model="$2"
  local family model
  family="$(review_family "$caller_model")"
  [[ -n "$family" ]] || family="$caller_engine"
  family="$(review_normalize_engine "$family")"
  model="$(review_capable_model "$family" || true)"
  [[ -n "$model" ]] && printf '%s %s\n' "$family" "$model"
}

review_is_budget() {
  local text
  text="$(review_lower "$1")"
  case "$text" in
    *"usage limit"*|*"rate limit"*|*"rate_limit"*|*"quota"*|*"insufficient_quota"*|\
    *"credit balance"*|*"out of credits"*|*"out of usage"*|*"hit your limit"*|\
    *"too many requests"*|*"exceeded your"*|*"billing_hard_limit"*|*"spend limit"*)
      return 0
      ;;
  esac
  return 1
}

review_run_one() {
  local engine="$1" model="$2" prompt="$3"
  local err
  err="$(mktemp)"
  local code=0
  case "$engine" in
    claude)
      # The four isolation flags matter: without them the headless run loads
      # the caller's MCP servers, skills and settings (~713k cached tokens,
      # about $5.70 per pass, measured 2026-12-01) and leaves a session behind.
      # With them a pass is ~1.6k tokens, about $0.03.
      printf '%s\n' "$MATERIAL" | claude -p --model "$model" --system-prompt "$prompt" --tools "" \
        --no-session-persistence --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
        --disable-slash-commands --setting-sources "" \
        >"$REVIEW_OUT" 2>"$err" || code=$?
      ;;
    codex)
      printf '%s\n\n---\n\n# Material to review\n\n%s\n' "$prompt" "$MATERIAL" \
        | codex exec -m "$model" --skip-git-repo-check --sandbox read-only --ephemeral - \
          >"$REVIEW_OUT" 2>"$err" || code=$?
      ;;
    grok)
      # Without this flag, grok-4.7-build runs these passes at high.
      printf '%s\n' "$MATERIAL" | env \
        -u GROK_SESSION_ID \
        -u GROK_AGENT \
        -u ORCA_AGENT_SESSION_ID \
        -u ORCA_STRUCTURED_SESSION \
        GROK_CLAUDE_AGENTS_ENABLED=false \
        GROK_CLAUDE_RULES_ENABLED=false \
        GROK_CLAUDE_SKILLS_ENABLED=false \
        GROK_CLAUDE_HOOKS_ENABLED=false \
        GROK_CLAUDE_MCPS_ENABLED=false \
        GROK_CURSOR_AGENTS_ENABLED=false \
        GROK_CURSOR_RULES_ENABLED=false \
        GROK_CURSOR_SKILLS_ENABLED=false \
        GROK_CURSOR_HOOKS_ENABLED=false \
        GROK_CURSOR_MCPS_ENABLED=false \
        grok -p -m "$model" \
          --reasoning-effort medium \
          --system-prompt-override "$prompt" \
          --tools '' \
          --no-subagents \
          --disable-web-search \
          --no-memory \
          --no-plan \
          --max-turns 3 \
          --permission-mode dontAsk \
          --cwd "$REVIEW_WORKDIR" \
          --verbatim \
          --output-format plain \
          >"$REVIEW_OUT" 2>"$err" || code=$?
      ;;
    *)
      echo "$NAME: no runner for $engine" >&2
      rm -f "$err"
      return 1
      ;;
  esac
  if [[ "$code" -eq 0 && -s "$REVIEW_OUT" ]]; then
    rm -f "$err"
    return 0
  fi
  local detail
  detail="$(cat "$err" 2>/dev/null || true)"
  rm -f "$err"
  if review_is_budget "$detail"; then
    echo "$NAME: $engine $model is out of budget" >&2
    return 2
  fi
  echo "$NAME: $engine $model failed${detail:+: ${detail//$'\n'/ }}" >&2
  return 1
}

# NAME, PROMPT, and MATERIAL are set by the caller.
review_run() {
  local caller caller_engine caller_model
  local override="${REVIEW_ENGINE_OVERRIDE:-}"
  caller="$(review_detect_caller)"
  caller_engine="${caller%% *}"
  caller_model=""
  [[ "$caller" == *" "* ]] && caller_model="${caller#* }"

  local -a candidates=()
  local line
  if [[ -n "$override" ]]; then
    local forced_engine forced
    forced_engine="$(review_normalize_engine "$override")"
    forced="$(review_capable_model "$forced_engine" || true)"
    if [[ -z "$forced" ]]; then
      echo "$NAME: unknown engine '$override' (use grok, claude, or chatgpt)." >&2
      return 2
    fi
    candidates=("$forced_engine $forced")
  else
    while IFS= read -r line; do
      [[ -n "$line" ]] && candidates+=("$line")
    done < <(review_candidates "$caller_engine" "$caller_model")
  fi

  if [[ "${REVIEW_DRY:-}" == "1" ]]; then
    echo "$NAME: caller ${caller_engine:-unknown}${caller_model:+ $caller_model}"
    if [[ ${#candidates[@]} -eq 0 ]]; then
      echo "$NAME: no provider. A grok session uses grok, a claude session uses claude, a chatgpt session uses chatgpt."
      return 2
    fi
    printf '%s\n' "${candidates[@]}" | sed 's/^/try /'
    return 0
  fi

  if [[ ${#candidates[@]} -eq 0 ]]; then
    echo "$NAME: cannot tell the caller. A grok session uses grok, a claude session uses claude, a chatgpt session uses chatgpt." >&2
    return 2
  fi

  # Lacon already ends in one pass, and rag is a safety gate that no arbiter may
  # settle. A ledger that fails must not stop a review.
  local here asked="$MATERIAL" home="$PWD" stage="${REVIEW_STAGE:-plan}"
  local kind=review plan="" action="" context="" counted=""
  case "$NAME" in momus|ariadne|grug) counted=1 ;; esac
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [[ -n "$counted" ]]; then
    plan="$(printf '%s' "$asked" | python3 "$here/rounds.py" start --name "$NAME" \
      --dir "$home" --stage "$stage" ${REVIEW_AGAIN:+--again})" || plan=""
    action="${plan%%$'\n'*}"
    [[ -z "$action" ]] || stage="${action%% *}"
    action="${action#* }"
    context="${plan#*$'\n'}"
  fi
  case "$action" in
    closed)
      echo "$NAME: already ruled on, so no review was run. Act on this ruling and continue." >&2
      printf '%s\n' "$context"
      return 0
      ;;
    rule)
      echo "$NAME: three rounds without a pass, so the arbiter rules. Make its TAKE changes and continue without another pass." >&2
      kind=ruling
      PROMPT="$(cat "$here/arbiter.md")"
      MATERIAL="$context"
      ;;
    "review 2"|"review 3")
      PROMPT="$PROMPT$(printf '\n\n'; cat "$here/later-round.md")"
      MATERIAL="$asked$context"
      ;;
  esac

  REVIEW_WORKDIR="$(mktemp -d)"
  REVIEW_OUT="$(mktemp)"
  # shellcheck disable=SC2064
  trap "trap - RETURN; rm -rf \"$REVIEW_WORKDIR\" \"$REVIEW_OUT\"" RETURN
  cd "$REVIEW_WORKDIR"

  local engine model
  line="${candidates[0]}"
  engine="${line%% *}"
  model="${line#* }"
  if ! command -v "$engine" >/dev/null 2>&1; then
    echo "$NAME: $engine is not on PATH." >&2
    return 1
  fi
  echo "$NAME: trying $engine $model" >&2
  if review_run_one "$engine" "$model" "$PROMPT"; then
    echo "$NAME: reviewed by $engine $model" >&2
    if [[ -n "$counted" ]]; then
      printf '%s' "$asked" | python3 "$here/rounds.py" record --name "$NAME" \
        --dir "$home" --stage "$stage" --kind "$kind" ${REVIEW_AGAIN:+--again} \
        --output "$REVIEW_OUT" ||
        echo "$NAME: this round was not recorded" >&2
    fi
    cat "$REVIEW_OUT"
    return 0
  fi
  return 1
}

# The whole command for a critic: review_main <name> [--prompt | file].
# PROMPT is set by the caller. Reads the material from the file or stdin.
review_main() {
  NAME="$1"
  shift
  if [[ "${1:-}" == "--prompt" ]]; then
    printf '%s\n' "$PROMPT"
    return 0
  fi

  local upper active engine
  upper="$(printf '%s' "$NAME" | tr '[:lower:]' '[:upper:]')"
  active="${upper}_ACTIVE"
  engine="${upper}_ENGINE"
  if [[ -n "${!active:-}" ]]; then
    echo "$NAME: already inside a $NAME pass; refusing to nest." >&2
    return 2
  fi
  export "$active=1"

  if [[ $# -ge 1 ]]; then
    MATERIAL="$(cat -- "$1")"
  elif [[ ! -t 0 ]]; then
    MATERIAL="$(cat)"
  else
    echo "$NAME: no material. Pipe it in or pass a file. See: $NAME --prompt" >&2
    return 2
  fi
  if [[ -z "${MATERIAL//[[:space:]]/}" ]]; then
    echo "$NAME: material is empty." >&2
    return 2
  fi
  REVIEW_ENGINE_OVERRIDE="${!engine:-}"
  review_run
}
