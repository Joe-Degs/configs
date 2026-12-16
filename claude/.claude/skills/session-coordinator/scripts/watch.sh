#!/bin/bash
# Prints one line when an agent pane stops working (a question, a finished step or a
# stall) or gets messages stuck in its queue. Run it as a background job with --once:
# the loop is plain shell, and the coordinator wakes only on the first event.
#
# Each stop is keyed by herdr's state_change_seq and remembered in a state file, so a
# restart catches stops that happened while nothing was watching, and doesn't report
# the same stop twice.
set -euo pipefail

if [[ "${1:-}" == --backend ]]; then
  case "${2:-}" in
    opencode) exec python3 "$(dirname "$0")/opencode.py" watch "${@:3}" ;;
    herdr) shift 2 ;;
    *) echo "watch: --backend must be herdr or opencode" >&2; exit 1 ;;
  esac
fi

HERDR="${HERDR:-$HOME/.local/bin/herdr}"
SEEN="${XDG_STATE_HOME:-$HOME/.local/state}/session-coordinator/seen"
INTERVAL=10

die() { echo "watch: $*" >&2; exit 1; }
usage() { echo "usage: watch.sh [--backend herdr|opencode] [--cwd <prefix>] [--skip <pane>]... [--once] (opencode: --session <id> required)" >&2; exit 1; }

prefix="" skip=() once=0
while (( $# )); do
  case "$1" in
    --once) once=1; shift ;;
    --cwd) (( $# >= 2 )) || usage; prefix="$2"; shift 2 ;;
    --skip) (( $# >= 2 )) || usage; skip+=("$2"); shift 2 ;;
    -h|--help) usage ;;
    *) die "unexpected argument $1" ;;
  esac
done
[[ -x "$HERDR" ]] || die "herdr not found at $HERDR"
command -v jq >/dev/null || die "jq not found"
mkdir -p "$(dirname "$SEEN")"
touch "$SEEN"

skipped() { local p; for p in "${skip[@]}"; do [[ "$1" == "$p" ]] && return 0; done; return 1; }

declare -A seen queued
while read -r pane seq; do seen[$pane]="$seq"; done <"$SEEN"
remember() {
  seen[$1]="$2"
  local p
  for p in "${!seen[@]}"; do echo "$p ${seen[$p]}"; done >"$SEEN"
}

emitted=0
emit() { echo "$*"; emitted=1; }

# herdr reads stdin, so every call inside the loop gets /dev/null; otherwise the first
# call swallows the rest of the pane list.
read_pane() { "$HERDR" pane read "$1" --lines "$2" </dev/null 2>/dev/null || true; }

while true; do
  agents=$("$HERDR" agent list </dev/null 2>/dev/null \
    | jq -r --arg p "$prefix" '.result.agents[] | select(.cwd | startswith($p))
        | [.pane_id, .agent_status, (.state_change_seq | tostring), .terminal_title_stripped]
        | @tsv' 2>/dev/null) || agents=""
  while IFS=$'\t' read -r pane status seq title; do
    [[ -n "$pane" ]] || continue
    skipped "$pane" && continue

    if [[ "$status" != working && "${seen[$pane]:-}" != "$seq" ]]; then
      # Claude Code's feedback survey is a "●" line with a "?" of its own.
      screen=$(read_pane "$pane" 40 | grep -v -e 'How is Claude doing this session' -e '1: Bad' || true)
      # The agent's last reply: everything after its final "●" line, up to the input box.
      reply=$(awk '/^[[:space:]]*●/ {buf=""} {buf=buf"\n"$0} /^─+$/ {print buf; exit}' <<<"$screen")
      if grep -q 'Compacted while idle' <<<"$reply"; then
        :   # housekeeping on an idle session, nothing new to report
      elif grep -q '?' <<<"$reply"; then
        emit "$pane asks a question: $title"
      elif grep -qE 'shells? still running|[0-9]+ shells?$' <<<"$screen"; then
        :   # waiting on its own background run; it wakes itself when that ends
      else
        emit "$pane stopped ($status): $title"
      fi
      remember "$pane" "$seq"
    fi

    q=no
    grep -q "queued messages" <<<"$(read_pane "$pane" 15)" && q=yes
    [[ "$q" == yes && "${queued[$pane]:-no}" == no ]] && emit "$pane has queued messages: $title"
    queued[$pane]="$q"
  done <<<"$agents"
  (( once && emitted )) && exit 0
  sleep "$INTERVAL"
done
