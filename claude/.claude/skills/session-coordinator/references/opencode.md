# OpenCode workers

Use the installed V2 API through `opencode api`. A profile launcher can replace
`opencode` throughout. The scripts take `--opencode <launcher>` or `OPENCODE_BIN`;
the value is one executable path, not a shell expression. The launcher owns server
discovery and authentication. No direct database or credential access is needed.

## Discover and inspect

```sh
status.sh --backend opencode --cwd <project-directory>
status.sh --backend opencode --session <worker-id>
opencode api session.get --param sessionID=<worker-id>
opencode api session.message.list --param sessionID=<worker-id> --param order=desc --param limit=20
opencode api session.diff --param sessionID=<worker-id>
```

The script names above live in this skill's `scripts/` directory.

`session.list` and `session.message.list` return `data` and `cursor`.
Follow `cursor.next` with `--param cursor=<cursor>` for another page. When paging
messages, retain any `type` filter and omit `order` after the first page.
Discovery includes children, since implementation workers can be child sessions.
Directory filtering uses path boundaries, so a project doesn't select a sibling
whose name merely starts with the same letters.

Current execution and last outcome are different:

```sh
opencode api session.active
opencode api session.inbox.list --param sessionID=<worker-id>
opencode api session.form.list --param sessionID=<worker-id>
opencode api session.permission.list --param sessionID=<worker-id>
opencode api experimental.job.list --param sessionID=<worker-id> --param descendants=true
```

`session.active` maps IDs to current foreground executions. An absent ID is inactive,
not necessarily done. `Session.Info.outcome` and idle messages describe the last
execution, not whether the ticket is complete. Background jobs can outlive a turn.
Read their metadata for status, not their live output. Forms and permissions expose
pending decisions even while a session remains active.

The installed API has no `session.status` operation. If an upgrade changes these
routes, read `opencode api get /openapi.json` and the official API reference before
changing the adapter. Don't guess request shapes.

## Create a worker after approval

Use the live checkout for sync-only history. Otherwise create a branch and
worktree using the project's conventions. Create a session in that exact directory:

```sh
opencode api session.create --data '{
  "title": "<short task label>",
  "location": {"directory": "<absolute worktree directory>"}
}'
```

Save the returned `data.id`. Creation alone does not start implementation. Send the
approved brief using `send.sh`; the first prompt starts the worker.

For a child of an OpenCode coordinator, `session.create` also accepts `parentID`.
A child inherits its parent's location, so move it to its assigned worktree and
verify `session.get` before sending the brief. Use `session.move` with
`--param sessionID=<child-id> --data '{"directory":"<absolute worktree directory>"}'`.
The child sends a handback to its OpenCode parent on each completed round.
A Claude coordinator has no OpenCode parent ID; use a root session and the watcher.

Don't set agent/model fields unless the task calls for a specific choice. Creation,
worktree assignment, and a brief should not override the project's permissions.

## Send and verify

```sh
send.sh --backend opencode <worker-id> "<approved guidance>" --steer   # part of the current work
send.sh --backend opencode <worker-id> "<approved guidance>" --queue   # separate, after this turn
send.sh --backend opencode <worker-id> --check <message-id>
```

The adapter prefixes the message with
`Coordinator guidance (authorized by the user): ` and calls `session.prompt` with
`{"text":"...","delivery":"steer"}` or `"queue"` (the default). It returns the admitted message ID, checks the
inbox for that exact ID, and, when absent there, checks `session.message.get`.

- `accepted` means the API admitted the input.
- `steering` (exit 2) means a steered receipt is still in the inbox. It joins the running turn at the next safe boundary, usually within seconds. A long command delays it. Check again; don't resend.
- `queued` (exit 2) means a queued receipt is still in the inbox. The worker sees it after the current turn.
- `landed` (exit 0) means the receipt is a projected user message. It doesn't mean the worker answered.
- Exit 1 means an error or unconfirmed admission/delivery. Inspect before retrying.

`--check` only reads an existing receipt; it never resends. The same text appearing
in an older conversation is not proof of this delivery. If the CLI times out while
submitting, admission is unknown; inspect the inbox and recent user messages before
deciding whether to retry.

Steering applies at a safe boundary and does not interrupt the worker. Stopping
foreground execution is a separate explicit action:

```sh
opencode api session.interrupt --param sessionID=<worker-id>
opencode api session.active
```

Then inspect background-job metadata separately. Never infer that interrupting a
session stopped its remote work or cleaned up its resources.

## Watch selected owners

```sh
watch.sh --backend opencode --session <worker-id> --once
```

Run this as a background command. Re-arm only after its completion notification and
after handling the event. Multiple `--session` flags enroll multiple owners.
`--skip` removes an ID; no directory-wide watch automatically enrolls old sessions.

The watcher surveys metadata every 10 seconds, emitting only changed signals.
It does not invoke a model, prompt a worker, answer permissions, or read live command
output. An initial inactive worker is reported for review, not labeled stalled.
`--check` does one survey and exits even if nothing changed.

Only `user` inbox items (including coordinator guidance) still waiting on the
next survey wake the coordinator. Synthetic notices, compactions, moves and
successful job completions do not. Forms, permissions and worker stops are
reported without settling. An inactive worker's failed or cancelled jobs
also surface. `status.sh` counts the full inbox.

Cursors live under `$XDG_STATE_HOME/session-coordinator/` (default
`~/.local/state/session-coordinator/`). Their names include a hash of the launcher
and selected IDs. `--state <path>` selects an explicit file, useful for distinct
coordinators or tests. Use only one watcher for a given worker set; the file lock
rejects duplicate users of the same state file. The file also records its launcher
and targets and rejects accidental reuse for another set.

API errors stop the watcher with a nonzero exit instead of treating missing data as
no change. After a backend change or disconnect, inspect the gap and re-arm. A
watcher's configured interval is not proof of uninterrupted coverage.
