#!/bin/bash
# Usage: sync-repo.sh <repo-path> [status|commit|pull|push]
# Modes:
#   status - show what would be synced (no changes)
#   commit - stage and commit local changes
#   pull   - fetch and rebase onto remote changes
#   push   - push to remote
#   (no mode) - full sync: commit + pull + push
#
# Environment:
#   SYNC_QUIET_MINUTES  skip when a changed file was edited this recently (default 0, off)
#   SYNC_MAX_DELETIONS  refuse to commit more deletions than this (default 20)
#   SYNC_PUSH_ATTEMPTS  rebase and retry a rejected push this many times (default 3)
#
# Exit codes:
#   0 synced or nothing to do
#   1 usage error
#   2 conflict; files and remote untouched, local edits committed
#   3 skipped, another sync holds the lock
#   4 skipped, files edited within the quiet period
#   5 refused, too many deletions
#   6 push still rejected after all attempts
#   any other code is an unexpected git failure

set -euo pipefail

REPO="${1:-}"
MODE="${2:-full}"

QUIET_MINUTES="${SYNC_QUIET_MINUTES:-0}"
MAX_DELETIONS="${SYNC_MAX_DELETIONS:-20}"
PUSH_ATTEMPTS="${SYNC_PUSH_ATTEMPTS:-3}"

EXIT_CONFLICT=2
EXIT_LOCKED=3
EXIT_QUIET=4
EXIT_DELETIONS=5
EXIT_PUSH=6

if [[ -z "$REPO" ]]; then
  echo "Usage: sync-repo.sh <repo-path> [status|commit|pull|push]" >&2
  exit 1
fi

cd "$REPO" || { echo "Repository not found: $REPO" >&2; exit 1; }

if ! git rev-parse --git-dir > /dev/null 2>&1; then
  echo "Not a git repository: $REPO" >&2
  exit 1
fi

BRANCH=$(git rev-parse --abbrev-ref HEAD)
REPO_NAME=$(basename "$(pwd)")
HOST="${HOSTNAME%%.*}"
GIT_DIR_ABS=$(git rev-parse --absolute-git-dir)
LOCK_DIR="$GIT_DIR_ABS/sync.lock"
RECLAIM_DIR="$GIT_DIR_ABS/sync.lock.reclaim"
STATUS_FILE="$GIT_DIR_ABS/sync-status"
HOLDS_LOCK=0
RESULT_MSG=""

fail() {
  RESULT_MSG="$2"
  echo "$2" >&2
  exit "$1"
}

record_result() {
  local code=$1
  printf '%s %s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$HOST" "$code" "${RESULT_MSG:-ok}" > "$STATUS_FILE"
}

lock_holder_alive() {
  local pid
  pid=$(cat "$LOCK_DIR/pid" 2>/dev/null || true)
  if [[ -z "$pid" ]]; then
    [[ -z $(find "$LOCK_DIR" -maxdepth 0 -mmin +1 2>/dev/null) ]]
    return
  fi
  kill -0 "$pid" 2>/dev/null
}

acquire_lock() {
  if mkdir "$LOCK_DIR" 2>/dev/null; then
    echo $$ > "$LOCK_DIR/pid"
    return 0
  fi
  lock_holder_alive && return 1
  if [[ -n $(find "$RECLAIM_DIR" -maxdepth 0 -mmin +1 2>/dev/null) ]]; then
    rmdir "$RECLAIM_DIR" 2>/dev/null || true
  fi
  mkdir "$RECLAIM_DIR" 2>/dev/null || return 1
  if ! lock_holder_alive; then
    rm -rf "$LOCK_DIR"
  fi
  rmdir "$RECLAIM_DIR"
  mkdir "$LOCK_DIR" 2>/dev/null || return 1
  echo $$ > "$LOCK_DIR/pid"
}

release_lock() {
  if [[ "$HOLDS_LOCK" -eq 1 && "$(cat "$LOCK_DIR/pid" 2>/dev/null)" == "$$" ]]; then
    rm -rf "$LOCK_DIR"
  fi
}

on_exit() {
  local code=$1
  if [[ "$HOLDS_LOCK" -eq 1 ]]; then
    record_result "$code"
  fi
  release_lock
}

take_lock_or_skip() {
  if ! acquire_lock; then
    echo "Another sync is running on this machine (pid $(cat "$LOCK_DIR/pid" 2>/dev/null || echo unknown)), skipping" >&2
    exit "$EXIT_LOCKED"
  fi
  HOLDS_LOCK=1
}

operation_in_progress() {
  local marker
  for marker in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
    [[ -e "$GIT_DIR_ABS/$marker" ]] && { echo "$marker"; return 0; }
  done
  return 1
}

require_idle_repo() {
  local marker
  if marker=$(operation_in_progress); then
    fail "$EXIT_CONFLICT" "A git operation is already in progress ($marker). Finish or abort it by hand; nothing was changed."
  fi
  if [[ "$BRANCH" == "HEAD" ]]; then
    fail 1 "Detached HEAD, refusing to sync."
  fi
}

recently_edited_file() {
  local f
  [[ "$QUIET_MINUTES" -gt 0 ]] || return 1
  while IFS= read -r -d '' f; do
    [[ -e "$f" ]] || continue
    if [[ -n $(find "$f" -maxdepth 0 -mmin "-$QUIET_MINUTES" 2>/dev/null) ]]; then
      echo "$f"
      return 0
    fi
  done < <(git ls-files -z --modified --others --exclude-standard)
  return 1
}

require_quiet_tree() {
  local f
  if f=$(recently_edited_file); then
    fail "$EXIT_QUIET" "Skipping: $f was edited less than $QUIET_MINUTES minute(s) ago."
  fi
}

check_deletions() {
  local max=$1 deleted
  deleted=$(git diff --cached --name-only -M --diff-filter=D | wc -l | tr -d ' ')
  if [[ "$deleted" -gt "$max" ]]; then
    echo "$deleted files deleted, limit is $max (SYNC_MAX_DELETIONS)" >&2
    return 1
  fi
}

commit_local() {
  local stats
  if [[ -z $(git status --porcelain) ]]; then
    echo "No local changes to commit"
    return 0
  fi
  git add -A
  if ! check_deletions "$MAX_DELETIONS"; then
    git reset -q
    fail "$EXIT_DELETIONS" "Refusing to commit: too many deletions. Nothing was committed; your files are as you left them."
  fi
  stats=$(git diff --cached --stat | tail -1 | sed 's/^ *//')
  git commit -q -m "sync: $HOST - $stats"
  echo "Committed: sync: $HOST - $stats"
}

conflicting_files() {
  git merge-tree --write-tree --name-only --no-messages HEAD "origin/$BRANCH" | tail -n +2
}

integrate_remote() {
  local behind ahead conflicts backup
  git fetch -q origin "$BRANCH"
  behind=$(git rev-list --count HEAD.."origin/$BRANCH")
  if [[ "$behind" -eq 0 ]]; then
    echo "Already up to date with origin/$BRANCH"
    return 0
  fi
  ahead=$(git rev-list --count "origin/$BRANCH"..HEAD)
  if [[ "$ahead" -eq 0 ]]; then
    echo "Fast-forwarding $behind commit(s)..."
    git merge -q --ff-only "origin/$BRANCH"
    return 0
  fi
  if ! conflicts=$(conflicting_files); then
    fail "$EXIT_CONFLICT" "Conflict with origin/$BRANCH in: $(echo "$conflicts" | tr '\n' ' ')- your files and the remote are unchanged, local edits are committed; resolve by hand."
  fi
  backup="refs/sync-backup/$HOST/$(date -u +%Y%m%dT%H%M%SZ)-$$"
  git update-ref "$backup" HEAD
  echo "Rebasing $ahead local commit(s) onto $behind remote commit(s) (backup: $backup)..."
  if ! git rebase -q "origin/$BRANCH"; then
    if operation_in_progress > /dev/null; then
      git rebase --abort
    fi
    fail "$EXIT_CONFLICT" "Rebase stopped and was aborted; local commits are intact (backup: $backup)."
  fi
}

push_with_retry() {
  local attempt=1
  while ! git push -q origin "$BRANCH"; do
    if [[ "$attempt" -ge "$PUSH_ATTEMPTS" ]]; then
      fail "$EXIT_PUSH" "Push rejected after $attempt attempt(s); local commits are intact, the next sync will retry."
    fi
    attempt=$((attempt + 1))
    echo "Push rejected, integrating remote changes (attempt $attempt of $PUSH_ATTEMPTS)..."
    integrate_remote
  done
}

case "$MODE" in
  status)
    echo "=== Repo: $REPO_NAME ==="
    echo "=== Branch: $BRANCH ==="
    echo ""
    if [[ -n $(git status --porcelain) ]]; then
      echo "Local changes:"
      git status --short
      echo ""
      STATS=$(git diff --stat | tail -1)
      echo "Summary: $STATS"
    else
      echo "No local changes"
    fi
    echo ""
    git fetch origin "$BRANCH" 2>/dev/null || true
    BEHIND=$(git rev-list HEAD..origin/"$BRANCH" --count 2>/dev/null || echo "0")
    if [[ "$BEHIND" -gt 0 ]]; then
      echo "Remote has $BEHIND new commit(s):"
      git log --oneline HEAD..origin/"$BRANCH"
    else
      echo "Remote is up to date"
    fi
    if [[ -f "$STATUS_FILE" ]]; then
      echo ""
      echo "Last sync: $(cat "$STATUS_FILE")"
    fi
    ;;

  commit)
    trap 'on_exit $?' EXIT
    take_lock_or_skip
    require_idle_repo
    require_quiet_tree
    commit_local
    ;;

  pull)
    trap 'on_exit $?' EXIT
    take_lock_or_skip
    require_idle_repo
    integrate_remote
    echo "Pull complete"
    ;;

  push)
    trap 'on_exit $?' EXIT
    take_lock_or_skip
    require_idle_repo
    push_with_retry
    echo "Pushed to origin/$BRANCH"
    ;;

  full)
    trap 'on_exit $?' EXIT
    take_lock_or_skip
    require_idle_repo
    require_quiet_tree
    commit_local
    integrate_remote
    push_with_retry
    echo "$REPO_NAME synced to origin/$BRANCH"
    ;;

  *)
    echo "Unknown mode: $MODE" >&2
    echo "Usage: sync-repo.sh <repo-path> [status|commit|pull|push]" >&2
    exit 1
    ;;
esac
