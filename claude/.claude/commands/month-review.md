---
description: Reconcile monthly statements and review the month. Usage: /month-review [YYYY-MM]
---

Use the requested month, defaulting to the last complete month. Read the vault's `AGENTS.md` for coverage and historical exclusions.

## Read first

Use `OBSIDIAN_VAULT_PATH` for the vault. Read `Config.md`, the relevant finance plan, `Areas/Finance-Plans/payees.md` if present, and any existing monthly review.

Set `MONTH` to the selected `YYYY-MM`, then run:

```bash
bash "$DOTFILES_PATH/claude/.claude/skills/obsidian-vault/scripts/get-month-data.sh" "$MONTH"
python3 "$DOTFILES_PATH/claude/.claude/skills/obsidian-vault/scripts/vault.py" status
```

Read `Areas/Finance-Plans/reconciliation-playbook.md` if present. On the first run, ask for current income, goals and category limits; do not carry expired targets forward.

## Reconcile statements

1. Ask which accounts to reconcile and for the month's statement paths. Read them where they are. Never copy statements, account identifiers, or raw exports into the vault.
2. Compare each statement with existing dated entries and any prior reconciliation record. Match transaction reference when available, otherwise date, amount, payee and occurrence count. Do not collapse two genuine purchases just because their values match.
3. Group unmatched spending by payee. Reuse confirmed categories from `payees.md`; ask only about unknown payees, ambiguous matches, transfers, refunds, or unexplained differences.
4. Show the proposed additions and totals for the user to check, especially for the first statement format. Separate transfers between owned accounts from spending so they are not counted twice. Do not force income or refunds into positive spending entries.
5. Log only confirmed, missing entries with the existing script. Set `TRANSACTION_DATE` to the statement transaction's `YYYY-MM-DD` date. For example:

   ```bash
   bash "$DOTFILES_PATH/claude/.claude/skills/obsidian-vault/scripts/add-entry.sh" finance 25 food "Market" "statement reference: sample-001" "$TRANSACTION_DATE"
   ```

6. Rerun `get-month-data.sh` for the month. Reconcile totals with the statements, listing unresolved items separately. A second run must add nothing already logged; reread the entries before each batch and after any interruption.
7. Write `Areas/Finance-Plans/YYYY-MM.md` with totals against confirmed limits, coverage, reconciliation differences, and remaining questions. Save confirmed payee/category answers in `Areas/Finance-Plans/payees.md`, preserving existing mappings. Mark `statements: reconciled` in the monthly note's frontmatter only after all supplied accounts agree and the user confirms coverage. Until then the statements reminder remains.

This is an instruction workflow, not a new parser. Read the first statement directly and let the user check the result. Consider a parser only if that proves slow or unreliable.

## Review the month

Summarize tasks, project progress, savings goals, workouts, evenings, notes and list items from that month's records. Use targets from the current plans. Label live `status` as current rather than historical. Missing logs mean unknown, not zero or presumed drift.

Ask what should change next month. Keep reflections in the user's words. Offer to save the review in `Journal/Monthly/YYYY-MM.md`; do not rewrite existing reflections or edit the inbox by hand.

Amounts belong in the finance plan and review, never NOW.md or the digest. `/spend` remains available for one-off expenses. Set `statementsStart: YYYY-MM` in the vault's `Config.md` to enable reminders from the following month.
