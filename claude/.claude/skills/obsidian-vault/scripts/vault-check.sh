#!/bin/bash
set -u
set -o pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

export GIT_OPTIONAL_LOCKS=0 GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never
export GIT_SSH_COMMAND='ssh -oBatchMode=yes -oConnectTimeout=5 -oConnectionAttempts=1 -oServerAliveInterval=5 -oServerAliveCountMax=1'

previous_day() {
  local year month day days
  read -r year month day <<< "$(date '+%Y %m %d')"
  year=$((10#$year))
  month=$((10#$month))
  day=$((10#$day - 1))
  if [ "$day" -eq 0 ]; then
    month=$((month - 1))
    if [ "$month" -eq 0 ]; then month=12; year=$((year - 1)); fi
    case "$month" in
      4|6|9|11) days=30 ;;
      2)
        days=28
        if [ $((year % 4)) -eq 0 ] && { [ $((year % 100)) -ne 0 ] || [ $((year % 400)) -eq 0 ]; }; then days=29; fi
        ;;
      *) days=31 ;;
    esac
    day=$days
  fi
  printf '%04d-%02d-%02d\n' "$year" "$month" "$day"
}

probe() {
  local root branch dirty counts ahead behind state result night stamp code message yesterday
  root=${OBSIDIAN_VAULT_PATH:-}
  if [ -z "$root" ] || ! cd "$root" 2>/dev/null || ! git rev-parse --git-dir >/dev/null 2>&1; then
    printf 'checked=no\n'
    return
  fi
  if ! branch=$(git symbolic-ref --short HEAD 2>/dev/null); then
    printf 'checked=no\n'
    return
  fi
  printf 'checked=yes\n'
  if dirty=$(git status --porcelain 2>/dev/null); then
    if [ -n "$dirty" ]; then
      printf 'dirty=%s\n' "$(printf '%s\n' "$dirty" | wc -l | tr -d ' ')"
    else
      printf 'dirty=0\n'
    fi
  else
    printf 'checked=no\n'
  fi
  if git -c http.lowSpeedLimit=1 -c http.lowSpeedTime=10 fetch -q origin \
      "refs/heads/$branch:refs/remotes/origin/$branch" >/dev/null 2>&1 &&
      counts=$(git rev-list --left-right --count "HEAD...refs/remotes/origin/$branch" 2>/dev/null); then
    read -r ahead behind <<< "$counts"
    printf 'fetch=ok\nahead=%s\nbehind=%s\n' "$ahead" "$behind"
  else
    printf 'fetch=unknown\n'
  fi
  state=${VAULT_NIGHTLY_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/vault-nightly}
  yesterday=$(previous_day)
  result=$state/results
  if [ -f "$result" ]; then
    IFS="$(printf '\t')" read -r stamp code message <<< "$(tail -n 1 "$result")" || true
    night=${stamp:0:10}
    case "${code:-}" in
      ''|*[!0-9]*) printf 'night=unknown\n' ;;
      *)
        if [[ ! "${night:-}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || [ "${#code}" -gt 3 ]; then
          printf 'night=unknown\n'
        elif [[ "$night" < "$yesterday" ]]; then
          printf 'night=stale\n'
        else
          printf 'night=%s\n' "$code"
        fi
        ;;
    esac
  fi
}

quote_shell() {
  printf "'"
  printf '%s' "$1" | sed "s/'/'\\\\''/g"
  printf "'"
}

MESSAGE=""

append() {
  MESSAGE="${MESSAGE}${MESSAGE:+ }$1"
}

summarize() {
  local label data key value checked fetch ahead behind dirty night detail noun
  label=$1
  data=$2
  checked=no fetch=unknown ahead=0 behind=0 dirty=0 night=""
  while IFS='=' read -r key value; do
    case "$key" in
      checked) [ "$value" = yes ] && checked=yes || checked=no ;;
      fetch) [ "$value" = ok ] && fetch=ok ;;
      ahead|behind|dirty)
        case "$value" in ''|*[!0-9]*) checked=no ;; *)
          if [ "${#value}" -gt 9 ]; then checked=no
          else
            case "$key" in ahead) ahead=$value ;; behind) behind=$value ;; dirty) dirty=$value ;; esac
          fi ;;
        esac
        ;;
      night) night=$value ;;
    esac
  done <<< "$data"
  if [ "$checked" != yes ]; then append "$label: not checked."; return; fi
  detail=""
  if [ "$fetch" != ok ]; then detail="remote not checked"; fi
  if [ "$fetch" = ok ] && [ "$behind" -gt 0 ]; then
    noun=commits; [ "$behind" -eq 1 ] && noun=commit
    detail="${detail}${detail:+; }$behind $noun to pull"
  fi
  if [ "$fetch" = ok ] && [ "$ahead" -gt 0 ]; then
    noun=commits; [ "$ahead" -eq 1 ] && noun=commit
    detail="${detail}${detail:+; }$ahead $noun not pushed"
  fi
  if [ "$dirty" -gt 0 ]; then
    noun=files; [ "$dirty" -eq 1 ] && noun=file
    detail="${detail}${detail:+; }$dirty uncommitted $noun"
  fi
  case "$night" in
    ""|0) ;;
    stale) detail="${detail}${detail:+; }nightly result is old" ;;
    unknown) detail="${detail}${detail:+; }nightly result not checked" ;;
    2) detail="${detail}${detail:+; }last nightly run stopped on a conflict" ;;
    3) detail="${detail}${detail:+; }last nightly run was busy" ;;
    4) detail="${detail}${detail:+; }last nightly run waited for editing" ;;
    5) detail="${detail}${detail:+; }last nightly run stopped on too many deletions" ;;
    6) detail="${detail}${detail:+; }last nightly push is pending" ;;
    7) detail="${detail}${detail:+; }last nightly run found key-shaped text" ;;
    124) detail="${detail}${detail:+; }last nightly run timed out" ;;
    *) detail="${detail}${detail:+; }last nightly run failed" ;;
  esac
  if [ -n "$detail" ]; then append "$label: $detail."; fi
}

if [ "${1:-}" = --probe ]; then
  probe
  exit 0
fi

summarize "Local vault" "$(probe)"
if [ -n "${VAULT_SSH_TARGET:-}" ]; then
  if [ -z "${VAULT_REMOTE_PATH:-}" ]; then
    append "Other machine: not checked."
  else
    remote_command="OBSIDIAN_VAULT_PATH=$(quote_shell "$VAULT_REMOTE_PATH") VAULT_NIGHTLY_STATE_DIR=$(quote_shell "${VAULT_REMOTE_STATE_DIR:-}") bash -s -- --probe"
    if remote_output=$("${VAULT_CHECK_SSH:-ssh}" -oBatchMode=yes -oConnectTimeout=5 -oConnectionAttempts=1 \
        -oServerAliveInterval=5 -oServerAliveCountMax=1 -- "$VAULT_SSH_TARGET" "$remote_command" < "$0" 2>/dev/null); then
      summarize "Other machine" "$remote_output"
    else
      append "Other machine: not checked."
    fi
  fi
fi

if [ -n "$MESSAGE" ]; then
  append "Run /sync when ready."
  if [ "${VAULT_CHECK_PRINT:-0}" != 1 ] && command -v osascript >/dev/null 2>&1; then
    osascript - "$MESSAGE" <<'APPLESCRIPT' || printf '%s\n' "$MESSAGE"
on run argv
    display notification (item 1 of argv) with title "Vault sync"
end run
APPLESCRIPT
  else
    printf '%s\n' "$MESSAGE"
  fi
fi
