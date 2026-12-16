---
description: Find relevant vault notes and project state. Usage: /pull-context <topic>
---

Infer the topic from the request, or ask if it is unclear.

1. Run `python3 "$DOTFILES_PATH/claude/.claude/skills/obsidian-vault/scripts/vault.py" search "$TOPIC"`, setting `TOPIC` to the requested words.
2. If a project is named, run the same tool with `project "$PROJECT"` to resolve its aliases, state, tasks, and source paths.
3. Read the best matching notes. For daily work plans, also read the current inbox found by `inbox-path.sh`.
4. Give a concise answer with source paths and any gaps. Distinguish saved plans from completed work.

Use `OBSIDIAN_VAULT_PATH` for the vault. If the tool is unavailable, read `AGENTS.md`, `NOW.md`, and the latest digest, then search the notes directly. Say when the snapshot is stale. No MCP is needed.
