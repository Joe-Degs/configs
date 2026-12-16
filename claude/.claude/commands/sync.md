---
description: Sync vault or configs to GitHub. Usage: /sync <obsidian|configs>
---

Sync a git repository with GitHub. The script guards against data loss, so the vault syncs without a confirmation step. The configs repo is public, so it still waits for a yes.

If the nightly job is installed, it syncs the vault and publishes NOW.md and the digest. Every other machine syncs only when the user asks; the reminder script never syncs. A request for `/sync` is that permission, not a reason to enable a schedule.

## Usage

- `/sync obsidian` - sync Obsidian vault
- `/sync configs` - sync dotfiles/configs repo
- `/sync vault` - alias for obsidian
- `/sync dotfiles` - alias for configs

## Parse input

- **target**: obsidian/vault or configs/dotfiles
- Map target to repo path:
  - obsidian/vault → `$OBSIDIAN_VAULT_PATH` (default: `~/dev/Obsidian`)
  - configs/dotfiles → `$DOTFILES_PATH` (default: `~/dev/configs`)

## Process

### Step 1: Show status

```bash
bash ~/.claude/skills/obsidian-vault/scripts/sync-repo.sh "$REPO_PATH" status
```

Present local changes, remote changes, and the last sync result.

### Step 2: Confirm (configs only)

- vault: skip this step
- configs: the repo is public. Read the diff for personal details (names, employers, clients, hostnames, account or record IDs, emails) and report any you find. Ask "Proceed with sync?" and wait for a yes

### Step 3: Execute sync

```bash
bash ~/.claude/skills/obsidian-vault/scripts/sync-repo.sh "$REPO_PATH"
```

### Step 4: Act on the exit code

| code | meaning | what to do |
|------|---------|------------|
| 0 | synced or nothing to do | report the confirmation below |
| 2 | conflict, or a git operation already in progress; files and remote untouched, local edits committed | report the files, then follow step 5 |
| 3 | another sync on this machine holds the lock | say it was skipped and offer to retry |
| 4 | a changed file was edited within `SYNC_QUIET_MINUTES` (only when that is set) | say it was skipped and offer to retry |
| 5 | too many deletions; nothing was committed | list the deleted files and ask whether they were meant to go |
| 6 | push still rejected after retries; local commits intact | report it and offer to retry |
| other | unexpected git failure | show the output and stop |

### Step 5: Handle conflicts

- never resolve a conflict without the user, even on an automated run
- show both versions of each conflicting file before discussing options; picking one side discards the other
- discuss options together (keep ours, keep theirs, manual merge)
- local commits stay intact; when a rebase was attempted, the output names a `refs/sync-backup/...` ref holding the pre-rebase state

## Confirm

```
Synced: [repo-name] → origin/[branch]
```

Or if nothing to sync:

```
Already up to date: [repo-name]
```
