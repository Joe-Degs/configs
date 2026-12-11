---
name: obsidian-vault
description: |
  Use for Obsidian, vault, inbox, current inbox, project folder, project notes, work plans, add project task, note to self, capture note, add task, todo, spent, workout, sync vault, pull context, evidence pack, or evidence gaps. Routes to Obsidian slash commands and vault paths; note captures use /note, project tasks use /project-task, and inbox writes go through scripts. Project names resolve through the "Project shortcuts" section of the vault's AGENTS.md.
---

# Obsidian vault

Routes natural language capture, search, and context requests to the right Obsidian location or slash command.

Fast path examples:

- `project folder for <project>` -> path from the vault's AGENTS.md "Project shortcuts", else `Areas/Projects/`
- `work plans for <project>` -> current inbox from `{baseDir}/scripts/inbox-path.sh`, then the project folder, then `Areas/*-Plans/`
- `note to self: check the memory leak` -> `/note random "check the memory leak"`
- `add project task to fix the login bug for <project>` -> `/project-task add Areas/Projects/<project>/<note> next "fix the login bug"`

## Routing table

| User says | Route to | Example transformation |
|-----------|----------|------------------------|
| "spent 50 on lunch" | `/spend` | → /spend 50 food lunch |
| "remind me to call mom" | `/task` | → /task call mom |
| "add project task to fix the login bug" | `/project-task` | → /project-task add Areas/Projects/<project>/<note> next "fix the login bug" |
| "went swimming for an hour" | `/workout` | → /workout swim 60 |
| "productive night, worked on emulator" | `/evening` | → /evening build 2 emulator |
| "note: check the memory leak" | `/note` | → /note coding check the memory leak |
| "add to reading list: article.com" | `/list` | → /list reading article.com |
| "deposited 3000 to travel fund" | `/save` | → /save travel 3000 |
| "how was my week" | `/weekly` | → /weekly |
| "review december" | `/month-review` | → /month-review 2025-12 |
| "I'm bored" / "what should I do" | `/bored` | → /bored |
| "find me podcasts to listen to" / "any good episodes" | `/listen` | → /listen |
| "loved that clock sync episode" | `/listen` | → /listen loved clock sync |
| "finished reading that trust paper" | `/done` | → /done #reading trust |
| "done with the oxide podcast" | `/done` | → /done #podcast oxide |
| "sync my vault" / "push obsidian" | `/sync` | → /sync obsidian |
| "sync configs" / "sync dotfiles" | `/sync` | → /sync configs |
| "share my vector clocks note" / "publish that note as a gist" | `/gist` | → /gist vector clocks |
| "help me plan kubernetes setup" | `/deepplan` | → /deepplan kubernetes setup |
| "let's plan my trip to ireland" | `/deepplan` | → /deepplan ireland trip |
| "what do I have on emulator" | `/pull-context` | → /pull-context emulator |
| "find my notes on distributed systems" | `/pull-context` | → /pull-context distributed systems |
| "where are the project notes for <project>" | vault map | → path from AGENTS.md "Project shortcuts" |
| "work plans for <project>" | current inbox, then project folder | → current inbox from `{baseDir}/scripts/inbox-path.sh`, then the project folder |
| "what evidence do I have for platform roles" | `/evidence-pack` | → /evidence-pack platform engineer |
| "what gaps do I have in my career evidence" | `/evidence-gaps` | → /evidence-gaps |

## How to route

1. Parse user's natural language to identify intent
2. Extract relevant values (amount, category, duration, description, etc.)
3. Follow the corresponding command's instructions to execute
4. For work notes, prefix the content with the project name and a colon (example: `atlas-metrics: ...`). Do not add a literal `project:` prefix. Infer the project from context when possible. If unknown, ask for the project name.
5. For project-specific follow-ups, use `/project-task` when the target note is known or inferable. The target must be an existing markdown note, not a project folder. If only the project is known and several notes could match, inspect the project folder or ask which note to use. Use `/task` only for the global inbox.
6. For path or location questions, answer with the vault path. Do not route to `/pull-context` unless the user asks to search or summarize context.
7. For project work-plan questions, inspect the current inbox first because daily plans live under `#work plan:` or `#personal plan:` there, then inspect the project folder and `Areas/*-Plans/` if needed.
8. Do not invent command names. Note captures route to `/note`, never `/capture-note`. Project tasks route to `/project-task`, never `/add-project-task`, and never pass a directory as the note argument.

## Vault file placement rules

- Never create new files or folders at the Obsidian vault root unless the user explicitly asks for a root-level vault file.
- Project plans, implementation plans, design docs, and continuation notes belong inside the relevant project folder under `Areas/Projects/<project>/`.
- If no project folder exists for the work, ask where it belongs or create a project folder under `Areas/Projects/` before saving durable planning files.
- Use `ScratchPad/` only for temporary notes or explicitly scratchpad-style work, not durable project plans.

## Vault map

Use `AGENTS.md` at the vault root as the source of truth for the vault map. It defines where things go and the priority search order.

`HOME.md` is a dashboard, not a source of truth. Do not use it as primary context.

Get the current inbox path with `{baseDir}/scripts/inbox-path.sh`. Do not guess the month manually unless the user names a specific `YYYY-MM` month.

Do not edit `Inbox/YYYY-MM.md` directly. Inbox entries must go through the capture commands and scripts so formats stay valid.

### where things go

- tasks, notes, lists, spending, workouts: `Inbox/YYYY-MM.md` through commands/scripts only
- daily plans: `#work plan:` or `#personal plan:` in the inbox notes section, through commands/scripts only
- active projects (work, personal, client): `Areas/Projects/`
- plans: `Areas/*-Plans/`
- subject notes: `Resources/Notes/`
- book notes: `Resources/Book-Notes/`
- scratch and drafts: `ScratchPad/`
- long-term archive: `Archive/`, `_Revista/`, `__Books/`, `__PDFs/`, `__Papers/`, `Excalidraw/`

### priority search order

- current inbox from `{baseDir}/scripts/inbox-path.sh`, `Areas/Context/`, `Config.md`
- `Areas/Projects/`, `Areas/*-Plans/`
- `Journal/Weekly/`, `Journal/Monthly/`
- `Resources/Notes/`, `Resources/Book-Notes/`, `ScratchPad/`
- `Archive/`, `_Revista/`, `__Books/`, `__PDFs/`, `__Papers/`, `Excalidraw/`

### project alias shortcuts

Project names and their folders live in the "Project shortcuts" section of `$OBSIDIAN_VAULT_PATH/AGENTS.md`. Read it before searching when the user names a project. If the name is not listed, check `Areas/Projects/` before a wider vault search.

## Command locations

Commands are in `~/.claude/commands/`.

Available commands:
- `task.md` - add tasks
- `project-task.md` - add or update project-scoped tasks
- `spend.md` - log spending
- `workout.md` - log workouts
- `evening.md` - log build/drift evenings
- `note.md` - capture notes
- `list.md` - add to lists
- `save.md` - log savings deposits
- `weekly.md` - weekly review
- `month-review.md` - monthly review
- `bored.md` - combat drift with suggestions
- `listen.md` - curate podcast episodes, or mark one loved
- `done.md` - mark list items complete
- `sync.md` - sync vault or configs to GitHub
- `gist.md` - publish a note as a GitHub gist
- `deepplan.md` - deep planning with research
- `pull-context.md` - pull vault context for a topic
- `evidence-pack.md` - build a role-focused evidence packet
- `evidence-gaps.md` - inspect gaps in the career evidence system

## Scripts (for command internals)

Commands use these scripts. Do not construct entry formats manually.

- `{baseDir}/scripts/add-entry.sh <section> <params...>` - validates, constructs, and inserts entries
- `{baseDir}/scripts/project-task.sh <add|move|done> <params...>` - manages project-scoped tasks inside project notes
- `{baseDir}/scripts/inbox-path.sh` - get current inbox path
- `{baseDir}/scripts/get-month-data.sh YYYY-MM` - extract month data
- `{baseDir}/scripts/sync-repo.sh <path> [status|commit|pull|push]` - git sync with safety
- `{baseDir}/scripts/lint-inbox.sh [YYYY-MM]` - audit inbox for format issues
- `{baseDir}/scripts/note-to-gist.sh <note-path>` - strip vault-only syntax for publishing, writes to stdout
- `{baseDir}/scripts/career-evidence/query.py` - query normalized evidence records
- `{baseDir}/scripts/career-evidence/pack.py` - build ranked evidence packets
- `{baseDir}/scripts/career-evidence/gaps.py` - report evidence gaps and weak spots
- `{baseDir}/scripts/career-evidence/stats.py` - summarize evidence counts and readiness

### add-entry.sh parameter reference

| section | args | example |
|---------|------|---------|
| notes | `<tag> <content>` | `notes coding "memory leak"` |
| tasks | `<description> [priority] [due]` | `tasks "fix bug" high 2026-01-10` |
| project task add | `<note> <next\|blocked\|later> <description> [priority] [due]` | `add note.md next "fix bug" high 2026-01-10` |
| project task move | `<note> <search> <next\|blocked\|later>` | `move note.md "fix bug" blocked` |
| project task done | `<note> <search> [done]` | `done note.md "fix bug" 2026-01-10` |
| finance | `<amount> <category> <item> [notes]` | `finance 50 food "lunch" "at work"` |
| savings | `<fund> <amount>` | `savings travel 3000` |
| gym | `<type> <duration> <exercises>` | `gym swim 60 "freestyle, drills"` |
| evening | `<type> [hours] <notes>` | `evening build 2 "worked on emulator"` |
| lists | `<tag> <content> [description]` | `lists reading "https://..." "article"` |

## Data formats

See `{baseDir}/references/data-formats.md` for entry specifications.
