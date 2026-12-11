#!/bin/bash
# Runs sync-repo.sh against real git repositories: one bare repo stands in for
# GitHub and clones a, b and c stand in for machines that sync at different times.
# Usage: sync-repo-test.sh

set -uo pipefail

SYNC="$(cd "$(dirname "$0")/.." && pwd)/sync-repo.sh"
ROOT=$(mktemp -d "${TMPDIR:-/tmp}/sync-repo-test.XXXXXX")
trap 'rm -rf "$ROOT"' EXIT

export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.test
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.test
export SYNC_QUIET_MINUTES=0 SYNC_MAX_DELETIONS=20 SYNC_PUSH_ATTEMPTS=3

PASSED=0
FAILED=0
TEST_FAILED=0
W=""
RC=0

new_world() {
  W="$ROOT/$1"
  mkdir -p "$W"
  git init -q --bare -b main "$W/remote.git"
  git clone -q "$W/remote.git" "$W/seed" 2> /dev/null
  printf 'base\n' > "$W/seed/notes.md"
  for i in 1 2 3 4 5 6; do printf 'keep %s\n' "$i" > "$W/seed/file$i.md"; done
  printf '.obsidian/workspace.json\n' > "$W/seed/.gitignore"
  git -C "$W/seed" add -A
  git -C "$W/seed" commit -qm seed
  git -C "$W/seed" push -q origin main
  for peer in a b c; do git clone -q "$W/remote.git" "$W/$peer"; done
}

put() { printf '%s\n' "$3" > "$W/$1/$2"; }
commit_on() { git -C "$W/$1" add -A && git -C "$W/$1" commit -qm "$2"; }
run_sync() { "$SYNC" "$W/$1" "${2:-full}" >> "$W/$1.out" 2>&1; RC=$?; }
remote_file() { git --git-dir="$W/remote.git" show "main:$1" 2> /dev/null; }
local_file() { cat "$W/$1/$2" 2> /dev/null; }
head_of() { git -C "$W/$1" rev-parse HEAD; }
remote_head() { git --git-dir="$W/remote.git" rev-parse main; }
mid_operation() { [[ -e "$W/$1/.git/rebase-merge" || -e "$W/$1/.git/rebase-apply" ]]; }
index_clean() { git -C "$W/$1" diff --cached --quiet; }
tree_clean() { [[ -z $(git -C "$W/$1" status --porcelain) ]]; }
make_old() { touch -t 202001010000 "$@"; }
absent() { [[ ! -e "$1" ]]; }
not() { ! "$@" > /dev/null; }

eq() {
  [[ "$1" == "$2" ]] || { echo "    got '$1', want '$2'"; return 1; }
}

expect() {
  local desc=$1
  shift
  "$@" || { TEST_FAILED=1; echo "    expected: $desc"; }
}

run_test() {
  local name=$1 f
  TEST_FAILED=0
  "$name"
  if [[ "$TEST_FAILED" -eq 0 ]]; then
    PASSED=$((PASSED + 1))
    echo "ok   $name"
  else
    FAILED=$((FAILED + 1))
    echo "FAIL $name"
    for f in "$W"/*.out; do
      [[ -f "$f" ]] && sed "s|^|      $(basename "$f"): |" "$f"
    done
  fi
}

test_nothing_to_do() {
  new_world nothing
  local before
  before=$(head_of a)
  run_sync a
  expect "exit 0" eq "$RC" 0
  expect "no new commit" eq "$(head_of a)" "$before"
  expect "status file records success" grep -q ' 0 ok$' "$W/a/.git/sync-status"
}

test_edit_reaches_remote_and_other_machines() {
  new_world reach
  put a notes.md "from a"
  run_sync a
  expect "a exits 0" eq "$RC" 0
  expect "remote has a's edit" eq "$(remote_file notes.md)" "from a"
  run_sync b
  expect "b exits 0" eq "$RC" 0
  expect "b has a's edit" eq "$(local_file b notes.md)" "from a"
}

test_machines_syncing_at_different_times_converge() {
  new_world stagger
  put a a.md "a"
  run_sync a
  put b b0.md "b offline commit"
  commit_on b "offline work"
  put b b1.md "b uncommitted"
  put c c.md "c"
  run_sync c
  run_sync b
  expect "late machine exits 0" eq "$RC" 0
  expect "remote has a" eq "$(remote_file a.md)" "a"
  expect "remote has b's offline commit" eq "$(remote_file b0.md)" "b offline commit"
  expect "remote has b's uncommitted edit" eq "$(remote_file b1.md)" "b uncommitted"
  expect "remote has c" eq "$(remote_file c.md)" "c"
  run_sync a
  run_sync c
  expect "a matches remote" eq "$(head_of a)" "$(remote_head)"
  expect "b matches remote" eq "$(head_of b)" "$(remote_head)"
  expect "c matches remote" eq "$(head_of c)" "$(remote_head)"
}

test_backup_ref_kept_before_rebase_and_never_pushed() {
  new_world backup
  put a a.md "a"
  run_sync a
  put b b.md "b"
  commit_on b "b local"
  local before
  before=$(head_of b)
  run_sync b
  expect "exit 0" eq "$RC" 0
  local backup
  backup=$(git -C "$W/b" for-each-ref --format='%(objectname)' refs/sync-backup/)
  expect "backup ref points at the pre-rebase commit" eq "$backup" "$before"
  expect "backup refs stay off the remote" eq "$(git --git-dir="$W/remote.git" for-each-ref refs/sync-backup/ | wc -l | tr -d ' ')" 0
}

test_conflict_changes_nothing() {
  new_world conflict
  put a notes.md "A"
  run_sync a
  local remote_before
  remote_before=$(remote_head)
  put b notes.md "B"
  put b other.md "b other"
  run_sync b
  expect "exit 2" eq "$RC" 2
  expect "b keeps its version" eq "$(local_file b notes.md)" "B"
  expect "b keeps its other edit" eq "$(local_file b other.md)" "b other"
  expect "b's edit is committed" eq "$(git -C "$W/b" show HEAD:notes.md)" "B"
  expect "no rebase left in progress" not mid_operation b
  expect "b working tree clean" tree_clean b
  expect "remote untouched" eq "$(remote_head)" "$remote_before"
  expect "conflicting file named" grep -q 'notes.md' "$W/b.out"
  expect "status file records the conflict" grep -q ' 2 Conflict' "$W/b/.git/sync-status"
  run_sync b
  expect "lock released, second run reports the conflict again" eq "$RC" 2
}

test_conflict_inside_earlier_local_commit_is_aborted_safely() {
  new_world midrebase
  put a notes.md "remote change"
  run_sync a
  put b notes.md "temporary"
  commit_on b "b step 1"
  put b notes.md "base"
  put b extra.md "b extra"
  commit_on b "b step 2"
  local before
  before=$(head_of b)
  run_sync b
  expect "exit 2" eq "$RC" 2
  expect "b's commits intact" eq "$(head_of b)" "$before"
  expect "b's extra file kept" eq "$(local_file b extra.md)" "b extra"
  expect "no rebase left in progress" not mid_operation b
  expect "remote untouched" eq "$(remote_file notes.md)" "remote change"
}

test_users_own_rebase_is_left_alone() {
  new_world userrebase
  put a notes.md "A"
  run_sync a
  put b notes.md "B"
  commit_on b "b"
  git -C "$W/b" fetch -q origin
  git -C "$W/b" rebase -q origin/main > /dev/null 2>&1
  run_sync b
  expect "exit 2" eq "$RC" 2
  expect "user's rebase still in progress" mid_operation b
  git -C "$W/b" rebase --abort
}

test_lock_held_by_running_sync_skips() {
  new_world lockheld
  mkdir "$W/a/.git/sync.lock"
  sleep 30 &
  local holder=$!
  echo "$holder" > "$W/a/.git/sync.lock/pid"
  local before
  before=$(head_of a)
  put a notes.md "edit"
  run_sync a
  expect "exit 3" eq "$RC" 3
  expect "nothing committed" eq "$(head_of a)" "$before"
  expect "edit still on disk" eq "$(local_file a notes.md)" "edit"
  expect "lock still belongs to holder" eq "$(cat "$W/a/.git/sync.lock/pid")" "$holder"
  kill "$holder"
  wait "$holder" 2> /dev/null
}

test_stale_lock_is_reclaimed() {
  new_world stalelock
  ( : ) &
  local dead=$!
  wait "$dead"
  mkdir "$W/a/.git/sync.lock"
  echo "$dead" > "$W/a/.git/sync.lock/pid"
  put a notes.md "after crash"
  run_sync a
  expect "exit 0" eq "$RC" 0
  expect "remote has the edit" eq "$(remote_file notes.md)" "after crash"
  expect "lock removed" absent "$W/a/.git/sync.lock"
}

test_parallel_syncs_on_one_machine() {
  new_world parallel
  local round i rc zeros
  for round in 1 2 3; do
    put a "round$round.md" "round $round"
    for i in 1 2 3 4 5; do
      ( "$SYNC" "$W/a" > "$W/a.$round.$i.out" 2>&1; echo $? > "$W/a.$round.$i.rc" ) &
    done
    wait
    zeros=0
    for i in 1 2 3 4 5; do
      rc=$(cat "$W/a.$round.$i.rc")
      expect "round $round run $i exits 0 or 3" eval "[[ $rc == 0 || $rc == 3 ]]"
      [[ "$rc" == 0 ]] && zeros=$((zeros + 1))
    done
    expect "round $round: at least one run synced" eval "[[ $zeros -ge 1 ]]"
    run_sync a
    expect "round $round: edit reached remote" eq "$(remote_file "round$round.md")" "round $round"
  done
  expect "working tree clean" tree_clean a
  expect "a matches remote" eq "$(head_of a)" "$(remote_head)"
  expect "no lock left behind" absent "$W/a/.git/sync.lock"
}

test_parallel_syncs_across_machines() {
  new_world crossparallel
  local peer
  for peer in a b c; do put "$peer" "$peer.md" "from $peer"; done
  for peer in a b c; do
    ( SYNC_PUSH_ATTEMPTS=10 "$SYNC" "$W/$peer" > "$W/$peer.out" 2>&1; echo $? > "$W/$peer.rc" ) &
  done
  wait
  for peer in a b c; do
    expect "$peer exits 0" eq "$(cat "$W/$peer.rc")" 0
    expect "remote has $peer's file" eq "$(remote_file "$peer.md")" "from $peer"
  done
}

install_racing_hook() {
  cat > "$W/a/.git/hooks/pre-push" << EOF
#!/bin/bash
unset \$(git rev-parse --local-env-vars)
[ -e "$W/hook-ran" ] && exit 0
touch "$W/hook-ran"
cd "$W/b" && printf 'raced\n' > race.md && git add race.md && git commit -qm race && git push -q origin main
EOF
  chmod +x "$W/a/.git/hooks/pre-push"
}

test_push_race_is_retried() {
  new_world pushrace
  install_racing_hook
  put a notes.md "from a"
  run_sync a
  expect "exit 0" eq "$RC" 0
  expect "remote has a's edit" eq "$(remote_file notes.md)" "from a"
  expect "remote has the racing commit" eq "$(remote_file race.md)" "raced"
  expect "retry was logged" grep -q 'Push rejected' "$W/a.out"
}

test_push_race_without_retries_keeps_commits() {
  new_world pushrace1
  install_racing_hook
  put a notes.md "from a"
  export SYNC_PUSH_ATTEMPTS=1
  run_sync a
  export SYNC_PUSH_ATTEMPTS=3
  expect "exit 6" eq "$RC" 6
  expect "a's commit kept locally" eq "$(git -C "$W/a" show HEAD:notes.md)" "from a"
  expect "remote has only the racing commit" eq "$(remote_file notes.md)" "base"
  run_sync a
  expect "next sync exits 0" eq "$RC" 0
  expect "next sync delivers a's edit" eq "$(remote_file notes.md)" "from a"
}

test_quiet_period_skips_fresh_edits() {
  new_world quiet
  local before
  before=$(head_of a)
  put a notes.md "typing"
  export SYNC_QUIET_MINUTES=5
  run_sync a
  expect "exit 4" eq "$RC" 4
  expect "nothing committed" eq "$(head_of a)" "$before"
  expect "edit still on disk" eq "$(local_file a notes.md)" "typing"
  make_old "$W/a/notes.md"
  mkdir -p "$W/a/.obsidian"
  put a .obsidian/workspace.json "{}"
  run_sync a
  export SYNC_QUIET_MINUTES=0
  expect "old edit syncs, ignored files don't block" eq "$RC" 0
  expect "remote has the edit" eq "$(remote_file notes.md)" "typing"
}

test_deletion_guard() {
  new_world deletions
  local before
  before=$(head_of a)
  rm "$W/a/file1.md" "$W/a/file2.md" "$W/a/file3.md" "$W/a/file4.md"
  export SYNC_MAX_DELETIONS=3
  run_sync a
  expect "exit 5" eq "$RC" 5
  expect "nothing committed" eq "$(head_of a)" "$before"
  expect "index left clean" index_clean a
  expect "deleted files stay deleted on disk" absent "$W/a/file1.md"
  expect "remote still has the files" eq "$(remote_file file1.md)" "keep 1"
  git -C "$W/a" checkout -q -- file4.md
  run_sync a
  export SYNC_MAX_DELETIONS=20
  expect "deleting up to the limit syncs" eq "$RC" 0
  expect "remote no longer has file1" not remote_file file1.md
  expect "remote still has file4" eq "$(remote_file file4.md)" "keep 4"
}

test_renames_do_not_count_as_deletions() {
  new_world renames
  local i
  mkdir "$W/a/moved"
  for i in 1 2 3 4 5 6; do mv "$W/a/file$i.md" "$W/a/moved/file$i.md"; done
  export SYNC_MAX_DELETIONS=3
  run_sync a
  export SYNC_MAX_DELETIONS=20
  expect "moving 6 files with a limit of 3 syncs" eq "$RC" 0
  expect "remote has the moved file" eq "$(remote_file moved/file6.md)" "keep 6"
  expect "remote no longer has the old path" not remote_file file6.md
}

test_never_rewrites_remote_history() {
  new_world rewrite
  put a notes.md "v1"
  run_sync a
  local pushed
  pushed=$(remote_head)
  put a notes.md "v1 amended"
  git -C "$W/a" add -A
  git -C "$W/a" commit -q --amend --no-edit
  run_sync a
  expect "exit 2" eq "$RC" 2
  expect "remote commit survives" eq "$(remote_head)" "$pushed"
}

run_test test_nothing_to_do
run_test test_edit_reaches_remote_and_other_machines
run_test test_machines_syncing_at_different_times_converge
run_test test_backup_ref_kept_before_rebase_and_never_pushed
run_test test_conflict_changes_nothing
run_test test_conflict_inside_earlier_local_commit_is_aborted_safely
run_test test_users_own_rebase_is_left_alone
run_test test_lock_held_by_running_sync_skips
run_test test_stale_lock_is_reclaimed
run_test test_parallel_syncs_on_one_machine
run_test test_parallel_syncs_across_machines
run_test test_push_race_is_retried
run_test test_push_race_without_retries_keeps_commits
run_test test_quiet_period_skips_fresh_edits
run_test test_deletion_guard
run_test test_renames_do_not_count_as_deletions
run_test test_never_rewrites_remote_history

echo ""
echo "$PASSED passed, $FAILED failed"
[[ "$FAILED" -eq 0 ]]
