#!/bin/bash
# Sends a message to an agent pane as coordinator guidance, then checks the agent's
# transcript to see whether it arrived. Pick how it joins a busy session:
#   --queue (default)  a separate task; the agent sees it after its current turn
#   --steer            part of the work in progress; ctrl+enter pushes it into the
#                      running turn at the next tool step
#
# exit 0: landed   exit 2: still waiting   exit 1: error
set -euo pipefail

if [[ "${1:-}" == --backend ]]; then
  case "${2:-}" in
    opencode) exec python3 "$(dirname "$0")/opencode.py" send "${@:3}" ;;
    herdr) shift 2 ;;
    *) echo "send: --backend must be herdr or opencode" >&2; exit 1 ;;
  esac
fi

HERDR="${HERDR:-$HOME/.local/bin/herdr}"
PROJECTS="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects"
FROM="Coordinator guidance (authorized by the user): "
WAIT=30

die() { echo "send: $*" >&2; exit 1; }
usage() { echo "usage: send.sh [--backend herdr|opencode] <target> <message> [--steer|--queue]" >&2; exit 1; }

pane="" message="" steer=0
while (( $# )); do
  case "$1" in
    --steer) steer=1; shift ;;
    --queue) steer=0; shift ;;
    -h|--help) usage ;;
    *)
      if [[ -z "$pane" ]]; then pane="$1"
      elif [[ -z "$message" ]]; then message="$1"
      else die "unexpected argument $1"
      fi
      shift ;;
  esac
done
[[ -n "$pane" && -n "$message" ]] || usage
[[ -x "$HERDR" ]] || die "herdr not found at $HERDR"
command -v jq >/dev/null || die "jq not found"

text="$FROM$message"
session=$("$HERDR" agent prompt "$pane" "$text" | jq -r '.result.agent.agent_session.value // empty') \
  || die "herdr rejected the message for $pane"
[[ -n "$session" ]] || die "no agent session behind $pane"

transcript=$(ls "$PROJECTS"/*/"$session".jsonl 2>/dev/null | head -1)
[[ -n "$transcript" ]] || die "no transcript for session $session"

# A message counts once the agent has it: as its own user turn, or pushed into a
# running turn (a queued_command attachment). A bare queue record doesn't count.
needle="${message:0:60}"
landed() {
  jq -r '
    if .type=="user" then .message.content
      | if type=="string" then . else (map(select(.type=="text").text) | join(" ")) end
    elif .type=="attachment" and .attachment.type=="queued_command" then .attachment.prompt
    else empty end' \
    "$transcript" 2>/dev/null | grep -qF -- "$needle"
}

wait_landed() {
  local waited=0
  until landed; do
    (( waited >= WAIT )) && return 1
    sleep 2
    waited=$(( waited + 2 ))
  done
}

if wait_landed; then
  echo "landed  $pane  \"${text:0:100}\""
  exit 0
fi

if (( steer )); then
  "$HERDR" pane send-keys "$pane" ctrl+enter
  if wait_landed; then
    echo "landed  $pane  \"${text:0:100}\" (pushed with ctrl+enter)"
    exit 0
  fi
fi

if (( steer )); then
  echo "steering  $pane  not in the running turn yet; check the pane before resending"
else
  echo "queued  $pane  starts after the agent finishes its current turn"
  echo "        to fold it into the current work instead: herdr pane send-keys $pane ctrl+enter"
fi
exit 2
