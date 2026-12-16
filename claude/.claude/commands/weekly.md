---
description: Review a week of vault activity. Usage: /weekly [YYYY-WNN]
---

Use the requested ISO week, or the current week. Read the vault's `AGENTS.md`, then:

```bash
python3 "$DOTFILES_PATH/claude/.claude/skills/obsidian-vault/scripts/vault.py" status
bash "$DOTFILES_PATH/claude/.claude/skills/obsidian-vault/scripts/inbox-path.sh"
```

Read the inbox months covering Monday through Sunday and the existing `Journal/Weekly/YYYY-WNN.md`, if present. Use `Config.md` and the relevant finance and fitness plans for targets.

Summarize completed work, overdue tasks, waiting items, workouts, evenings, notes, and new list items. Label `status` as current, not historical. Missing records mean unknown, not zero or presumed inactivity. Finance totals may be incomplete until statement reconciliation.

Ask whether to save the review to `Journal/Weekly/YYYY-WNN.md`. Keep reflections in the user's words and preserve existing text.
