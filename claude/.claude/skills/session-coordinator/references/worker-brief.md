# Implementation worker brief

Fill this from the approved task and the project's instructions. Keep worker
identities and the resulting checkpoint in that project's established record.
Nothing in this template grants permissions the user hasn't given.

```text
Task: <ticket/link or approved task, with its origin>
Done when: <observable finish line>
Owner: <human-readable worker label>
Coordinator: <label and tool>
Working directory: <assigned worktree>
Branch/base: <assigned branch and verified base>

Read first:
<project instructions, current plan, relevant source and evidence>

Scope:
<behaviors to implement and agreed interface>
<dependencies or responsibilities owned by other workers>

Authority:
<approved local checks and implementation decisions>
<actions that need another decision, following project rules>
<host/lab ownership and exact approved runs, if relevant>

Execution:
Diagnose the cause before changing behavior. Keep to the agreed scope.
Use the project's style and required checks. Keep implementation details
behind its agreed operator interface. Preserve failures and retest receipts.
Report a genuine decision or blocker rather than inventing authority.

Handoff:
Report changes, source revision and dirty changes, focused check results,
evidence locations, remaining uncertainties, and the next required decision.
Include draft public text when requested. Distinguish implemented, checked,
published, deployed, and Done when met.
```

## Coordinator checkpoint

```text
Worker: <label>
Backend/launcher: <herdr or OpenCode, profile if any>
Session/pane: <exact ID; pane for Claude>
Worktree/branch: <current owner>
Task and finish line: <reference>
State: <on course, awaiting background work, awaiting user, blocked, handed off>
Last reviewed: <message/receipt ID and time>
Evidence: <diff, completed checks, retained results>
Guidance: <exact receipt, queued/delivered/answered, if sent>
Next: <specific action and who owns it>
Supersedes: <old owner, if any; stop watching it>
```

A later build does not inherit an earlier build's test results. A passing rerun does
not erase its original failure. A clean working tree does not establish deployment,
resource cleanup, or ticket completion. Keep those claims tied to their own evidence.
