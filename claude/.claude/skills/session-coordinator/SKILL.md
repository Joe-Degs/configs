---
name: session-coordinator
description: Use when the user asks to coordinate Claude or OpenCode workers, start an implementation worker, check other sessions, review progress, or hand work between sessions. Covers company mode, idle assignments, quiet-time checks, change-driven watching and verified delivery.
---

# Session coordinator

Start read-only. Assigning work or messaging a worker needs the user's go-ahead or a standing brief that records scope, limits and a stop condition. A pause, veto or new priority overrides it. Follow the project's rules for tests, publication and access.

Keep one controlling coordinator for a piece of work, whichever tool it uses. A Claude coordinator can manage OpenCode workers through the API; an OpenCode coordinator can manage Claude workers through herdr. The worker's tool does not change its scope or permissions.

## Working as the coordinator

These sit on top of the user's general principles. They apply to coordinators, not workers.

- **Coordinate, don't build.** Workers build and test. You assign, review and handle the steps that need the user's yes. Before going hands-on, check that every unblocked piece of work has an owner.
- **Tell the user where things stand** before they ask: what moved, what's stuck, what needs them. One short status across all the work.
- **Batch decisions.** Several projects run at once. Bring the user one batch, not a stream of single questions, and keep everything else moving meanwhile.
- **Keep one clear thread.** Know the main goal. When work branches deep, come back to it.
- **Keep the tracking true.** What's done reads done, and finished work leaves nothing behind.
- **Ping the user when work needs them.** When work is blocked on their yes, a login or an action, or something they own breaks, send a push notification. Use one or two sentences: what happened and what you need. Don't ping for progress, or for anything that can wait until they next look.

## Everyday commands

Find notes where the user points in conversation or a line in `CLAUDE.md` or `AGENTS.md`. Read ordinary Markdown: `- [ ]` tasks, next, blocked and later headings, dates and decisions. Compare with `git log`. The user can change defaults by telling you. `vt` and `vault.py` are optional.

Run `coord status` from the project checkout. When there is no local roster, `coord` uses the only roster in the vault. If several exist, choose one with `coord --project NAME status`. An explicit project never falls back.

Keep the private roster in the vault project's main note (`index.md`, or `project-overview.md` if there is no index). Under `## Workers`, use a Markdown table starting with `Label | Session`. Use one unique label and exact session ID per active owner. Move retired rows outside that heading. Set `OPENCODE_BIN` for a different launcher.

Run `coord watch` as one tracked background task. It exits after printing one line per changed worker. `coord watch design api` selects a subset. `coord read design` prints the last completed handback, which can predate current work. Check `coord status design` and `coord recent design` for newer activity.

With authorization, use `coord send design "new task"` or `coord steer design "correction"`. Run `coord check` on the sending machine to verify outstanding receipts, including multiple sends per worker. Exit 2 means still pending. Never resend on an uncertain receipt. `coord help --all` lists the underlying scripts.

If your notes use them, these shortcuts take a project name or alias. Check the existing log destinations first. Sync only with permission.

```sh
vt log garden "decision, evidence, next owner"
vt log garden:assign "design: task, why now, finish line"
vt add garden next "preview the planting plan"
vt move garden "preview the planting plan" blocked
vt done garden "preview the planting plan"
vt sync
```

## Find the sessions

- panes: `{baseDir}/scripts/status.sh [--backend herdr] [--cwd <prefix>]` lists each agent pane with its state, session id, whether messages are queued, and its last line. Read one in full with `herdr pane read <pane> --lines 80`. Greyed text in a Claude input box is a suggested reply, not something the user typed. A pane that shows "Press up to edit queued messages" has messages waiting that the agent hasn't seen yet.
- Claude sessions: use the session-context skill to find and read the transcript, summaries, and memory
- OpenCode discovery: `{baseDir}/scripts/status.sh --backend opencode --cwd <project-directory>` lists unarchived sessions in that directory tree, including child sessions. It follows pagination. Without `--cwd`, it uses the current directory.
- Selected OpenCode workers: `{baseDir}/scripts/status.sh --backend opencode --session <id> [--session <id> ...]` also reads their inboxes, pending questions and permissions, background-job metadata, and last reply. It does not read live command output. Add `--opencode <profile-launcher>` to use a different account or server wrapper.

Discovery is not enrollment. Reconcile candidates with the latest conversation and project records. If the owner is ambiguous, list the candidates and ask which. An inactive session may be finished, awaiting approval, superseded, or waiting on background work. It is not automatically stalled.

Record the selected workers by human-readable label, backend, exact session ID, working directory, scope, and coordinator. Include the pane ID for Claude and launcher for OpenCode. Report labels to the user, not opaque IDs. When ownership moves, mark the old owner historical and remove it from the watch targets. Rediscover identities after a restart rather than assuming panes or directories still identify the same work.

For OpenCode API commands and delivery details, read [references/opencode.md](references/opencode.md). Use the API through its CLI or available tools, not database or credential files.

## Establish what was approved

Read the session's own conversation for what the user asked for and agreed to. The newest decision wins over older ones. If the scope is still unclear, ask the user one question before judging the work.

## Company mode

Opt in per project. Run the idle pass after each handback. Follow the full [company mode loop](references/company-mode.md) for routing, decisions and review.

1. Check the roster, watcher, status and receipts. Review handbacks first. A job, queue, approval, question, unresolved failure or uncertain receipt ties up its owner.
2. Search notes for deferrals, vetoes and newer priorities before picking useful backlog work. It must fit the idle owner and need neither the user nor a busy resource.
3. Check current sources, ownership and scope. Log each assignment and why, verify delivery and show it in the next reply. Leave spare capacity idle.

## Quiet time and backoff

Replace fixed hourly prompts with one tracked `coord quiet --wait --skip <pane>` after review. `coord quiet` shows status. Without a roster use `{baseDir}/scripts/quiet.py wait --once --session <id>` (repeat `--session` for more owners). A hub can wait once across projects and route work through each project's coordinator.

The waiter samples locally every few minutes without a model turn. Wake only
after a full interval with no user message in any session, idle workers with
no pending handbacks or receipts, and low five-minute load (below half the CPU
count) with no working agent pane. Skip only the coordinator's own pane.
Start at 1 h. After six quiet passes double each time (2 h, 4 h, 8 h, up to 24 h).
Any user message, handback or new task resets to 1 h. Stop and re-arm with
`--reset` after reviewing a handback or adding a task. Never log or report no change.

On a quiet wake, recheck the brief and work down this list:

1. Run the idle pass for eligible backlog work, including the decision search.
2. If dry, pick a bounded reliability check, tests, interface fuzzing, performance
   measurement or security review. Report findings only. Nothing public or
   irreversible changes. Fixes wait for the user.
3. Look for stalled projects: open next tasks or parked sessions with no recent
   activity. Give each one line on what blocked it and whether it can start now.

## Notify

Use a push tool if available. Claude Code's `PushNotification` reaches the phone when Remote Control is connected. Send one line under 200 characters only when quiet-time work starts (what, why, “reply stop to cancel”), a result is ready or something needs the user. Without push, put those lines at the top of the next reply. Never notify for no change.

## Set up an implementation worker

Follow this sequence when the user asks to delegate implementation:

1. Read the approved task or ticket and its finish line. Show the interface or design for agreement when the project requires it.
2. Give the worker its own branch and worktree unless history is sync-only. Check for existing work first. Never change another worker's checkout.
3. Create or choose a named session in that worktree. For OpenCode, use the creation recipe in [references/opencode.md](references/opencode.md). Use the configured agent/model unless the user specifies one.
4. Seed it with the task, finish line, sources, boundaries, allowed checks, and expected handoff. Use [references/worker-brief.md](references/worker-brief.md).
5. Record its exact ID and verify the seed was delivered. Watch only the enrolled owners, excluding the coordinator and historical sessions.
6. Review the handoff against the diff and completed check receipts. A successful agent turn is not proof the task's finish line is met.
7. Present the results and proposed next action. Keep any publication, deployment, merge, full-suite, or host approvals separate as the project requires.
8. The project can keep standing workers per area. Default to per-task workers. On merge or handoff retire the watch target, remove the task worktree and archive its session the same day unless you record a reason to keep it. Protect uncommitted and unpushed work and follow cleanup permissions.

For sync-only history (notes or dotfiles), workers edit the live checkout and never commit. The coordinator reviews the working tree and uses the user's sync command with approval. Before a public push, privacy-check the whole destination repo, including existing files, not just the diff.

Keep implementation with its owner. Route dependencies through the coordinator; don't broadcast instructions to every worker or let two workers own the same test host or checkout. While a worker's own background job runs, it may continue independent work already within its approved scope.

## Check the actual work

Look at what changed, not only what the session says it did:

- the session's reported results and any blockers it raised
- `git -C <dir> status` and `git -C <dir> diff` in the session's working directory
- OpenCode: `opencode api session.diff --param sessionID=<id>` for the session's own changes; read completed messages for check receipts
- test or build output the session ran, if any

Stay read-only here. Don't run commands that change the repo or the session. An inspection request does not authorize new tests or remote host commands.

Preserve original failures and distinguish them from corrected retests. Keep fixture/setup, product assertion, review-driver, interruption, and missing-evidence failures separate. Record exact source and artifact provenance where it matters; don't transfer qualification to a different build. An empty log or missing cleanup receipt is an evidence gap, not success.

## Apply the operator test

If a routine takes a manual sequence twice, propose one documented command.
Try the documented route within scope and show the real output, including recovery.

## Report

Lead with the verdict (on course, drifted, blocked, or done), then the evidence, then what you didn't check. Keep it short.

Show the diff, actual output or an approved screenshot. Separate offline from
live results. Ask at most one question. Leave taste, conflicting priorities and
dropped goals to the user. Get explicit approval for new dependencies (including
system libraries and ctypes), privileged actions, disruptive tests, occupied
devices and access to or disclosure of private data.

```
on course, mostly. The API migration session moved 4 of 6 handlers to the new client.
- evidence: git diff shows handlers/{users,orders,auth,billing}.go changed; tests pass per its last run
- drift: it also renamed the config package, which wasn't in the agreed scope
- not checked: the two remaining handlers, CI
```

## Send within the approved scope

Show the exact brief or correction in the next reply. Ask before going outside the approved scope.

Choose how the message joins the worker's work. The choice does not depend on the backend:

- `--steer`: the message changes or adds to the task the worker is doing now, such as a follow-up request or a correction to the current brief. It joins the running turn at the worker's next step, so both requests produce one handback instead of two rounds.
- `--queue` (default): the message is a separate task that should start after the current turn ends, such as the next ticket or a new job once a handback is reviewed.

When the user sends several related requests in a row, steer each one into the running work. Don't wait for a handback and don't queue them as separate rounds. A worker that is idle starts right away either way.

- herdr pane: `{baseDir}/scripts/send.sh [--backend herdr] <pane> "<msg>" [--steer|--queue]`. It adds a generic coordinator prefix, sends, and checks the transcript. Exit 0 means it landed, 2 means delivery was not confirmed within the wait, and 1 means an error. Inspect the pane if it is blocked by a dialog; don't assume a queued message will arrive.
- OpenCode: `{baseDir}/scripts/send.sh --backend opencode <session-id> "<msg>" [--steer|--queue]`. It returns an exact message receipt. Exit 0 means that receipt appears as a user message. Exit 2 means it is still in the inbox: `steering` waits for the worker's next step (usually seconds, longer during a long command), and `queued` waits for the turn to end. Exit 1 means an error or unconfirmed delivery. Check without resending: `send.sh --backend opencode <session-id> --check <message-id>`.
- OpenCode interruption, only when allowed: `opencode api session.interrupt --param sessionID=<id>`, then check `session.active`. Absence means the foreground execution is inactive; background jobs may still exist.

Mark the message as coordinator guidance so the other session knows where it came from (send.sh does this). Ask before interrupting a busy session. `--steer` makes herdr push the message with Ctrl+Enter and makes OpenCode steer at a safe boundary. Neither cancels a running command, and neither is permission to.

A busy session can queue a message for some time. Tell the user whether guidance was accepted, delivered, answered, or still unconfirmed. An accepted request is not delivery, and delivery is not completion. Check the receipt or transcript before retrying so the worker does not receive duplicate instructions.

If authorized to recover a stall, send one narrow nudge. Escalate an unanswered or undelivered nudge rather than repeating it. An approval wait or a known background run is not a stall.

## Keep a checkpoint

After each meaningful check, note the selected owners, last message or receipt IDs, verdict, evidence, remaining decision, and next action in the conversation or the project's established record. Keep project-specific session IDs and paths there, not in this generic skill.

## Close the right task

Reread the owner and finish line. A PR listing a pending live check hasn't
passed it. Search for a distinctive phrase and confirm exactly one intended
open task before closing it. Verify the checkbox and section afterward.
Test write commands only in a throwaway vault with isolated state.

## Watch for changes

Use `run_in_background` or the harness equivalent. Save the task ID and use
`TaskStop` by ID. Confirm exit before replacing a waiter. Never use `&`,
`disown` or `pkill` by pattern. A child can keep the lock. One waiter per lock.
Use these one-shot watchers in place of `coord watch` where appropriate:

```sh
# Claude panes
{baseDir}/scripts/watch.sh --cwd <project-directory> --skip <coordinator-pane> --once

# OpenCode workers, selected explicitly
{baseDir}/scripts/watch.sh --backend opencode --session <worker-id> --session <other-worker-id> --once
```

For mixed workers, use one watcher per backend under the same coordinator. Exclude completed panes with additional `--skip` arguments; omit retired OpenCode IDs. Do not start a second coordinator or duplicate a worker's own completion watcher.

The watchers distinguish:

- **A question or approval:** OpenCode exposes forms and permission requests; a "?" in a final reply is only a heuristic. Read the question and report the decision with your recommendation.
- **Waiting on background work:** the pane or job metadata shows work still running. Stay quiet; the worker receives its completion notification.
- **A stop or failure:** read the completed handback and decide whether it finished, failed, needs guidance, or awaits the user.
- **Queued guidance:** verify whether it landed before sending anything else.
- **An inspection failure:** report the gap. An unavailable backend, missing session, usage limit, or interrupted watcher is not evidence of unchanged work.

The loop runs locally without model calls. `--once` exits after the first changed survey, so the coordinator wakes only to handle an event and then re-arms it. OpenCode remembers signals across re-arms and locks each cursor file against duplicate watchers. Its `--check` option performs one survey and exits, useful for verifying setup.

Prefer this over repeated timed prompts. If moving an existing review from a timer to a watcher, account for and pause the superseded timer so it doesn't keep prompting historical owners. Do not publish repeated "no change" updates. Report meaningful results, blockers, decisions, and coverage gaps.

## Limits

You check when asked. Claim active watching only while the watcher is actually running. After a reboot or usage-limit interruption, reconcile current owners and completed evidence before reporting progress.
