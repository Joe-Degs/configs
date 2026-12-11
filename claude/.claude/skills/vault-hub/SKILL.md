---
name: vault-hub
description: Use for the Obsidian vault hub. Triggers on hub, vault hub, mini, herdr, workspace, pane, resume session, resume my session, which sessions are running, start a session, kill a session, session is gone, session did not come back, remote control, claude app, not logged in, or anything about Claude sessions running on the hub machine. Surveys herdr workspaces, picks the right conversation, and starts or stops sessions.
---

# Vault hub

The hub machine runs persistent Claude sessions in herdr workspaces. This skill surveys
them, resumes the right conversation in the right pane, and diagnoses the handful of
things that go wrong.

Design notes live in `Areas/Projects/Vault-Hub/vault-hub-design-2026-08-15.md`.

## Where to run commands

Decide this first, every time.

- **On the hub** (a herdr pane, or ssh'd in): run commands directly.
- **Anywhere else** (laptop, another tailnet node): prefix with
  `tailscale ssh <user>@<hub-host> '<command>'`, with the user and host from the
  design note above.

Check with `command -v herdr`. If it is missing, you are not on the hub.

Never ssh with plain `ssh`; `~/.ssh/authorized_keys` on the hub is empty and Tailscale
SSH does the auth.

## Survey first

Always look before acting.

```bash
herdr workspace list | jq -r '.result.workspaces[] | "\(.workspace_id) \(.label)"'
herdr agent list | jq -r '.result.agents[] | "\(.pane_id) \(.agent_status) :: \(.terminal_title_stripped) :: \(.agent_session.value // "none")"'
herdr pane list | jq -r '.result.panes[] | "\(.pane_id) \(.workspace_id) \(.cwd)"'
```

A pane that appears in `pane list` but not `agent list` is a bare shell with no Claude.

To check Remote Control and login state, read the pane footer:

```bash
herdr pane read <pane> | tail -c 400
```

`/rc` means connected, `/rc failed` means it dropped, `Not logged in · Run /login` means
the claude.ai credentials expired.

## Choosing a conversation

Claude keys conversations by directory, not by workspace. Several workspaces can share
one directory and therefore one conversation store.

```bash
claude-sessions <dir>          # newest first, with message counts and first/last message
claude-sessions <dir> --json   # same, for programmatic use
```

Show the user the candidates and ask which one belongs in which pane. Do not guess from
titles alone; the first and last message are the reliable signal.

## Starting a session

The commands are mechanism and take no view on which conversation to open. Deciding that
is this skill's job, so always pass the choice explicitly.

```bash
herdr pane run <pane> vault-claude --resume <full-session-id>   # vault workspace
herdr pane run <pane> claude --resume <full-session-id>         # anywhere else
```

`vault-claude [claude args...]` sources the environment, prints read-only sync status,
cds to the vault, then passes every argument straight to claude. With no arguments it
starts a fresh conversation.

Prefer `--resume <id>` over `--continue`. `--continue` means "newest conversation in this
directory", a mutable property that any new session silently repoints. That is how a
session appears to vanish. Use it only when the directory has exactly one conversation
that matters, or when there is nobody to ask.

Before starting, check `agent_session.value` across panes. Never start a second Claude on
a conversation another pane already has open; two processes on one conversation risks
corrupting it.

Other entry points:

- `claude-topic <label> [dir]` for a thread that deserves its own workspace
- `vault-hub-ensure-pane` guarantees the vault workspace has Claude, safe to rerun. It
  carries the unattended default (resume newest if history exists, else fresh) because
  at boot there is nobody to ask.

## Restarting a session

There is no reset command. Stop, then start with the arguments you want:

```bash
herdr pane send-text <pane> "/exit" && herdr pane send-keys <pane> Enter
herdr pane run <pane> vault-claude            # fresh
herdr pane run <pane> vault-claude --resume <id>
```

A session that has grown past roughly 100k tokens is worth restarting fresh; Claude will
otherwise warn at startup that resuming costs a large share of the usage limits.

## Stopping a session

```bash
herdr pane send-text <pane> "/exit" && herdr pane send-keys <pane> Enter
```

`Ctrl+C` does not exit Claude Code. Do not kill the pane or the herdr server to stop one
session; the server owns every workspace and stopping it takes them all down.

## Known failures

**`Not logged in · Run /login`.** The claude.ai refresh token expired, roughly monthly.
`~/.claude/.credentials.json` will show empty `accessToken` and `refreshToken` with the
metadata intact. Fix: `claude auth login` from a plain ssh shell, never a herdr pane,
because herdr captures the clipboard during OAuth. Then restart the pane's Claude.

**`/rc failed` after downtime.** Remote Control sessions expire about four hours after
the server stops. Reconnect with `/remote-control` in the pane. It cannot be automated;
reconnection happens inside the session.

**A long-lived token disables Remote Control.** `CLAUDE_CODE_OAUTH_TOKEN` is
inference-only and takes precedence over the credentials file, so one left in `.profile`
silently overrides a fresh login. It is parked as `disabled_CLAUDE_CODE_OAUTH_TOKEN`.

**A pane shell predates a config change.** A long-running shell does not see later edits
to `.profile`, and plain `exec bash` inherits the current environment. Use
`herdr pane run <pane> exec env -u VAR bash` to drop a variable.

**Panes missing after a reboot.** herdr resumes agent panes only once a client attaches.
Only the vault workspace is guaranteed at boot, by `vault-hub-ensure-pane`. Attach with
`herdr` to bring the rest back, or start them explicitly.
