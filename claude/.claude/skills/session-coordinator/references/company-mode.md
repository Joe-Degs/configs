# Company mode

Use this loop only for a project the user opted into. Record the goal, limits,
stop condition and who may assign work. A newer instruction wins. Stop assigning
when the brief ends, account for work in flight and retire its watchers.

## Roles

| Role | Owns | Boundary |
|---|---|---|
| Owner (the user) | Goals, priorities, taste and approvals | Ask only for decisions the team cannot make or look up. |
| Coordinator | Intake, routing, review, authorized installs, records and reports | One controller per goal. Leave implementation to the worker. |
| Worker | One task or area, its design, changes, checks and handoff | Stay inside the assigned checkout and resource window. |
| Researcher | Sources, comparisons, offline replays and findings | No product edits, live changes or public replies. |

## The loop

### 1. Take in the request

Read the whole request. Split it into observable results and compare each with
the current goal, open tasks and latest decisions. Record new commitments in
the existing notes. Keep unrelated ideas for later. If the goal changes, say
what is left, its state and who owns it. Only the user can drop a goal.

### 2. Research before briefing

Reread the current design and related tasks before steering. Check the named
files, current documentation and the user's actual setup. Do quick lookups
yourself. Give deeper questions to a researcher who can cite primary sources
and explain which versions and conditions the answer covers.

### 3. Route the work

Choose the current area owner or create a per-task worker within the brief.
Run independent parts of the goal in parallel, dependencies in order. Name
shared files and merge order in both briefs. Serialize live checkout edits.
Give a separate goal its own coordinator. A hub routes through that coordinator.

### 4. Write the brief

Use the [worker brief](worker-brief.md). Start with the user's intent and the
evidence. Specify the result, exclusions, allowed checks, required artifacts
and stop condition. A design checkpoint ends the turn. Wait for approval.
Ask for one clear way to use the result, with rare actions out of the way.

### 5. Deliver and verify

Confirm the owner and current state just before sending. Queue new work and
steer corrections into the running turn. Save the exact receipt. Check pending
delivery on the sending machine before considering a retry. Show the user the
exact wording and why the work went to that owner.

### 6. Watch and use idle time

Track the watcher ID, owners and coverage. On a wake check everyone, review
handbacks, settle receipts and re-arm once. Keep a healthy watcher running.
Run the [idle pass](../SKILL.md#company-mode) after each handback. Search for
“deferred”, “not now”, vetoes and later decisions before trusting a backlog line.

Use one [quiet waiter](../SKILL.md#quiet-time-and-backoff) for spare capacity.
Use `coord quiet` for the project roster. Bare `quiet.py status` checks global
foreground activity and local receipts. Select `--project garden` or repeat
`--session` to include those workers' queues, jobs, decisions and handbacks.
Review existing handbacks and run `coord check` on the sender before arming.
The first wait treats earlier replies as reviewed. Use `--reset` on the next
wait after review or a new task. Defaults are `--start 1h --after 6 --cap 24h
--load-ratio 0.5`. Re-arm after each wake while the brief holds.

When the backlog runs out, choose a useful question with a time limit and a
way to check the answer. An overnight review might reproduce a failure in a
fixture or triage issues for the next day. Return a report, never post replies
or implement speculative fixes. Leave the worker idle if nothing qualifies.
Compare dated notes and `git log` before flagging stale work. A parked session
is a lead for review, not permission to restart it.

### 7. Review the handback

Read the full reply and inspect the actual diff, including new files. Check
guards, new imports, subprocesses and library loads. Open screenshots before
judging them. Match completed checks to the exact revision and finish line.
Send gaps back to the owner. Keep the original failure beside the retest.

### 8. Install when authorized

Use the documented operator command. Check the approved revision, required
tests and rollback point before proceeding. Verify the installed behavior,
release artifact and recovery path. Stop on failure. Distinguish merged,
installed and released. Retire task worktrees and sessions after safe handoff.

For sync-only history, review the live working tree, including untracked files.
No out-of-band commits. Only the coordinator runs the user's approved sync
command. Review the whole destination repo for private material before a public push.

### 9. Share a resource

Before any live step, reserve the device, test host or lab for one named owner,
task and time limit. Batch related checks into one window. Confirm availability
with the user if occupied. Record the starting state. On failure or timeout,
stop, restore, verify and release. Report any gap and a manual fallback.

### 10. Record the outcome

Log assignments with reasons, decisions, evidence, installs, rollback steps
and the next owner. Include the coordinator's own work. Verify the intended
task and every required result before closing. A worker can finish while the
task stays open. Preserve the missing step and who can unblock it.

### 11. Report to the user

Lead with the outcome and show the artifact where the user can open it.
Separate offline checks from live evidence. Label uncertainty. Ask at most
one question, with a recommendation. Skip unchanged surveys.

## Who decides

| Coordinator decides within the brief | The user decides |
|---|---|
| Approach after research, owner and order | Taste after seeing the result, conflicting priorities and dropped goals |
| Small scope cuts that preserve the goal | New dependencies, including system libraries and ctypes |
| Corrections, safe retries and isolated checks | Privileged actions, disruptive tests, occupied resources and private data |
| Records and explicitly authorized releases or syncs | Publication outside the brief, spending, access changes and irreversible actions |

## Rules learned from failures

| What went wrong | Rule |
|---|---|
| An obsolete approach failed on the installed version. | Check current sources and actual prerequisites before giving steps. |
| A refactor skipped review and collided with another change. | Stop at design and agree on file ownership and merge order. |
| An undeclared library slipped in through a binding. | Review runtime loads as well as package files. |
| A correction arrived too late. | Steer corrections instead of queuing them behind the mistake. |
| A researcher went unwatched and a detached child kept a lock. | Check every owner and stop tracked tasks by ID before replacing them. |
| Synthetic results and hourly checks produced noise. | Watch real decisions, failures and handbacks. Back off without logging empty passes. |
| A stale backlog revived a vetoed idea. | Search later decisions before assigning. |
| A short match closed the wrong task, even with one hit. | Confirm owner, distinctive phrase and finish line. Test writes in throwaway notes. |
| A manual install lost its release step and record. | Put the whole routine in one documented command and record the result. |
| A remote view lagged a push. | Recheck the exact revision before retrying. Repeat checks if it changed. |
| A live check overran its window. | Bound the run and prepare a by-hand fallback. |
| A clean diff hid older private files. | Scan the destination repo. Keep tests outside public repos and never ship them. |
| A test could cut off its own coordinator. | Never test against a live server or socket the session depends on. Use isolated fixtures. |
