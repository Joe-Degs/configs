---
name: session-coordinator
description: Use when the user asks to coordinate Claude or OpenCode workers, start an implementation worker, check other sessions, review progress against an agreed scope, or hand work between sessions. Supports discovery, scoped worker setup, change-driven watching, verified guidance delivery, and evidence-based handoffs across projects.
---

# Session coordinator

Check what other sessions are doing against what the user approved, report it, and steer only when told to. Reading is free; starting a worker or writing into another session needs the user's go-ahead. Use the project's instructions for tickets, branches, tests, publication, and host access.

Keep one controlling coordinator for a piece of work, whichever tool it uses. A Claude coordinator can manage OpenCode workers through the API; an OpenCode coordinator can manage Claude workers through herdr. The worker's tool does not change its scope or permissions.

## Everyday OpenCode commands

Run `coord status` from the project checkout. When there is no local roster, `coord` uses the only roster in the vault. If several exist, choose one with `coord --project NAME status`. An explicit project never falls back.

Keep the private roster in the vault project's main note (`index.md`, or `project-overview.md` if there is no index). Under `## Workers`, use a Markdown table starting with `Label | Session`. Use one unique label and exact session ID per active owner. Move retired rows outside that heading. Set `OPENCODE_BIN` for a different launcher.

Run `coord watch` as one tracked background task. It exits after printing one line per changed worker. `coord watch design api` selects a subset. `coord read design` prints the last completed handback, which can predate current work. Check `coord status design` and `coord recent design` for newer activity.

With authorization, use `coord send design "new task"` or `coord steer design "correction"`. Run `coord check` on the sending machine to verify outstanding receipts, including multiple sends per worker. Exit 2 means still pending. Never resend on an uncertain receipt. `coord help --all` lists the underlying scripts.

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

## Set up an implementation worker

Follow this sequence when the user asks to delegate implementation:

1. Read the approved task or ticket and its finish line. Show the interface or design for agreement when the project requires it.
2. Give the worker its own branch and worktree. Check for existing work before creating either; never change another worker's checkout.
3. Create or choose a named session in that worktree. For OpenCode, use the creation recipe in [references/opencode.md](references/opencode.md). Use the configured agent/model unless the user specifies one.
4. Seed it with the task, finish line, sources, boundaries, allowed checks, and expected handoff. Use [references/worker-brief.md](references/worker-brief.md).
5. Record its exact ID and verify the seed was delivered. Watch only the enrolled owners, excluding the coordinator and historical sessions.
6. Review the handoff against the diff and completed check receipts. A successful agent turn is not proof the task's finish line is met.
7. Present the results and proposed next action. Keep any publication, deployment, merge, full-suite, or host approvals separate as the project requires.
8. Once the work is accepted or handed off, retire the watch target. Remove its worktree only under the project's cleanup rules and after accounting for uncommitted or unpushed work.

Keep implementation with its owner. Route dependencies through the coordinator; don't broadcast instructions to every worker or let two workers own the same test host or checkout. While a worker's own background job runs, it may continue independent work already within its approved scope.

## Check the actual work

Look at what changed, not only what the session says it did:

- the session's reported results and any blockers it raised
- `git -C <dir> status` and `git -C <dir> diff` in the session's working directory
- OpenCode: `opencode api session.diff --param sessionID=<id>` for the session's own changes; read completed messages for check receipts
- test or build output the session ran, if any

Stay read-only here. Don't run commands that change the repo or the session. An inspection request does not authorize new tests or remote host commands.

Preserve original failures and distinguish them from corrected retests. Keep fixture/setup, product assertion, review-driver, interruption, and missing-evidence failures separate. Record exact source and artifact provenance where it matters; don't transfer qualification to a different build. An empty log or missing cleanup receipt is an evidence gap, not success.

## Report

Lead with the verdict (on course, drifted, blocked, or done), then the evidence, then what you didn't check. Keep it short.

```
on course, mostly. The API migration session moved 4 of 6 handlers to the new client.
- evidence: git diff shows handlers/{users,orders,auth,billing}.go changed; tests pass per its last run
- drift: it also renamed the config package, which wasn't in the agreed scope
- not checked: the two remaining handlers, CI
```

## Steer, only when told

Send a message only after the user says to, and show them the exact text you sent.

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

## Watch for changes

When asked to watch, use a background one-shot watcher:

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
