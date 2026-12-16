#!/bin/bash
# One line per agent pane: what it is, what state it's in, whether messages are
# waiting in its queue, and the last thing it said.
set -euo pipefail

if [[ "${1:-}" == --backend ]]; then
  case "${2:-}" in
    opencode) exec python3 "$(dirname "$0")/opencode.py" status "${@:3}" ;;
    herdr) shift 2 ;;
    *) echo "status: --backend must be herdr or opencode" >&2; exit 1 ;;
  esac
fi

HERDR="${HERDR:-$HOME/.local/bin/herdr}"

die() { echo "status: $*" >&2; exit 1; }
usage() { echo "usage: status.sh [--backend herdr|opencode] [--cwd <prefix>] (opencode: --help for session options)" >&2; exit 1; }

prefix=""
while (( $# )); do
  case "$1" in
    --cwd) (( $# >= 2 )) || usage; prefix="$2"; shift 2 ;;
    -h|--help) usage ;;
    *) die "unexpected argument $1" ;;
  esac
done

[[ -x "$HERDR" ]] || die "herdr not found at $HERDR"
command -v jq >/dev/null || die "jq not found"

# Read the list first and loop over a here-string, with herdr kept off stdin, so no
# call inside the loop can swallow the rest of the list.
agents=$("$HERDR" agent list </dev/null \
  | jq -r --arg p "$prefix" '.result.agents[]
      | select(.cwd | startswith($p))
      | [.pane_id, .agent_status, (.agent_session.value // "-"), .terminal_title_stripped]
      | @tsv')

while IFS=$'\t' read -r pane state session title; do
       [[ -n "$pane" ]] || continue
       screen=$("$HERDR" pane read "$pane" --lines 60 </dev/null 2>/dev/null || true)
      queued=no
      grep -q "queued messages" <<<"$screen" && queued=yes
      last=$(grep -E '^[[:space:]]*●' <<<"$screen" | tail -1 \
        | sed -E 's/^[[:space:]]*●[[:space:]]*//' | cut -c1-100 || true)
      printf '%s  %-8s  queued: %-3s  %s\n' "$pane" "$state" "$queued" "$title"
      printf '      session %s\n' "$session"
      if [[ -n "$last" ]]; then printf '      "%s"\n' "$last"; fi
done <<<"$agents"
