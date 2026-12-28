---
name: obsidian-vault
description: Use for Obsidian and vault requests, including "what's left", "what am I tracking", "what is waiting on me", "find my note on", project folders, work plans, tasks, captures, spending, workouts, reviews, evidence and sync. Use vault.py for live project answers and ranked note search; use capture commands for writes.
---

# Obsidian vault

Read the vault's `AGENTS.md` for placement and note-protection rules. Use `OBSIDIAN_VAULT_PATH` for the vault and `DOTFILES_PATH` for configs. `{baseDir}/scripts/vault.py --help` explains the live tool.

## Everyday project commands

Use `vt add garden next "buy seeds"`, `vt move garden "buy seeds" later` or `vt done garden "buy seeds"`. The underlying `project-task.sh` accepts a project name or alias as well as a note path. `vt sync` runs the guarded Obsidian sync separately.

For `vt log garden "entry"` and `vt log garden:assign "entry"`, set destinations in the project main note's frontmatter:

```yaml
log: "Journal.md#Daily"
log-assign: "Team.md#Assignments"
```

Paths are relative to the project folder. Headings must match exactly once outside code fences. Use `--heading "Title"` for a different section or `--new-heading "Title"` to start one. See `vt help --all`.

## Live answers

| Request | Run |
|---|---|
| what's left, what am I tracking, what waits on me | `python3 {baseDir}/scripts/vault.py status` |
| what's left on a project, where are its notes | `python3 {baseDir}/scripts/vault.py project "name"` |
| which projects exist | `python3 {baseDir}/scripts/vault.py project` |
| find my note on a topic | `python3 {baseDir}/scripts/vault.py search words` |
| what should I finish before starting | `python3 {baseDir}/scripts/vault.py open --area personal` (use the new work's area; ask if unclear) |
| save where a project stands | `python3 {baseDir}/scripts/vault.py record "name" --state "what changed"` |
| save or update a session | `python3 {baseDir}/scripts/vault.py session --help` |

Substitute the user's name, topic or state, quoting arguments. Project names resolve through aliases, ignoring case, spaces and dashes. Read linked notes when the answer needs detail; report paths for location questions. For daily work plans, read the current inbox first, then the project notes.

`record` keeps omitted fields. `--waiting "Name: what"` adds or replaces that person's entry; `--not-waiting "Name"` removes it; `--link` adds. Check the printed saved section.

## Captures and reviews

Read the matching command in `$DOTFILES_PATH/claude/.claude/commands/` and follow it.

| Request | Command |
|---|---|
| note, thought, work note | `/note` |
| personal task or reminder | `/task` |
| add, move or finish a project task | `/project-task` |
| spent money, one-off expense | `/spend` |
| savings deposit | `/save` |
| workout | `/workout` |
| evening recap | `/evening` |
| reading list, idea, podcast capture | `/list` |
| finish a list item | `/done` |
| podcast suggestions or mark one loved | `/listen` |
| weekly review | `/weekly` |
| monthly review or statement reconciliation | `/month-review` |
| broader context for a topic | `/pull-context` |
| career evidence or missing evidence | `/evidence-pack`, `/evidence-gaps` |
| publish a note as a gist | `/gist` |
| sync vault or configs | `/sync obsidian`, `/sync configs` |

For project tasks, use the project name for its main note or an existing note path for a supporting note. Prefix work captures with the project name and a colon. Plan requests use normal planning, with durable notes in the project's folder.

## Capture scripts

Do not construct inbox entries by hand. `bash {baseDir}/scripts/inbox-path.sh` finds the current inbox. `add-entry.sh` validates entries and accepts an optional final date for historical captures:

| Section | Arguments |
|---|---|
| notes | `tag "content" [YYYY-MM-DD]` |
| tasks | `"description" [priority] [due-date]` |
| finance | `amount category "item" ["notes"] [YYYY-MM-DD]` |
| savings | `fund amount [YYYY-MM-DD]` |
| gym | `type duration "exercises" [YYYY-MM-DD]` |
| evening | `type [hours] "notes" [YYYY-MM-DD]` |
| lists | `tag "content" ["description"] [YYYY-MM-DD]` |

Example: `bash {baseDir}/scripts/add-entry.sh notes coding "garden: fixed the timer"`.
For exact fields, read [references/data-formats.md](references/data-formats.md).
