#!/bin/bash
set -euo pipefail

scripts=$(cd "$(dirname "$0")" && pwd)
state=${VAULT_NIGHTLY_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/vault-nightly}
mkdir -p "$state"
results=$state/results
stamp=$(date '+%Y-%m-%dT%H:%M:%S%z')
today=${stamp:0:10}
message="nightly could not finish; run /sync"

record_result() {
  local code=$?
  trap - EXIT
  printf '%s\t%s\t%s\n' "$stamp" "$code" "$message" >> "$results"
  tail -n 100 "$results" > "$results.tmp"
  mv "$results.tmp" "$results"
  rm -f "$state/scan-errors"
  printf '%s\n' "$message"
  exit "$code"
}
trap record_result EXIT
trap 'message="nightly interrupted; run /sync"; exit 143' TERM
trap 'message="nightly interrupted; run /sync"; exit 130' INT

if [[ -f "$results" ]] && awk -F '\t' -v day="$today" \
    '$2 == 0 && substr($1,1,10) == day && substr($1,12,8) >= "21:00:00" {found=1} END {exit !found}' "$results"; then
  message="already finished tonight"
  exit 0
fi
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
export GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never
export GIT_SSH_COMMAND='ssh -oBatchMode=yes -oConnectTimeout=10 -oConnectionAttempts=1'
cd "${OBSIDIAN_VAULT_PATH:?Set OBSIDIAN_VAULT_PATH to the vault directory}"
branch=$(git symbolic-ref --short HEAD)
pattern='\b(BEGIN (RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY|AKIA[A-Z0-9]{16}|ASIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82}|xox[baprs]-[A-Za-z0-9-]{24,}|sk-(ant-|proj-|svcacct-)?[A-Za-z0-9_-]{32,}|AIza[A-Za-z0-9_-]{35}|ya29\.[A-Za-z0-9_-]{30,})'
message="key scan failed; inspect the git error and run /sync"
code=0
hits=$(git grep -nIE --null --untracked -e "$pattern" -- 2>"$state/scan-errors" |
    while IFS= read -r -d '' file && IFS= read -r -d '' line && IFS= read -r text; do
      printf '%s:%s\n' "$file" "$line"
    done) || code=$?
if [[ -s "$state/scan-errors" ]]; then
  cat "$state/scan-errors" >&2
  exit 2
fi
[[ $code -le 1 ]] || exit "$code"
if [[ -n "$hits" ]]; then
  printf '%s\n' "$hits" >&2
  message="key-shaped text found; review the reported locations before /sync"
  exit 7
fi
hits=$(git log -m -G"$pattern" --format='commit %H' --name-only "origin/$branch..HEAD" --)
if [[ -n "$hits" ]]; then
  printf '%s\n' "$hits" >&2
  message="key-shaped text in unpushed history; review the reported commits before /sync"
  exit 7
fi
subject="vault nightly: $today"
pending=$(git log --format=%H --grep="^$subject\$" "origin/$branch..HEAD")
if [[ -z "$pending" ]]; then
  export SYNC_QUIET_MINUTES=10
  if [[ ${stamp:11:5} > "21:19" ]]; then export SYNC_QUIET_MINUTES=0; fi
  message="sync did not finish; see the journal and run /sync"
  bash "$scripts/sync-repo.sh" "$OBSIDIAN_VAULT_PATH"
  message="generation did not finish; rerun vault-nightly.sh"
  python3 "$scripts/vault.py" nightly
  message="generated-file commit did not finish; rerun vault-nightly.sh"
  git add --intent-to-add -- NOW.md "Journal/Digests/$today.md"
  git commit --only -q -m "$subject" -- NOW.md "Journal/Digests/$today.md"
fi
message="push pending; run /sync"
bash "$scripts/sync-repo.sh" "$OBSIDIAN_VAULT_PATH" push
message="finished"
