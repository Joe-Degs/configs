---
name: session-context
description: Use when the user says to get context from, pick up from, or continue another Claude or opencode session ("get claude context", "read my opencode session about X", "what did the garden session decide"). Finds the session on this machine and reads its conversation, summaries, memory, and tool history.
---

# Session context

Read another session's conversation, compaction summaries, memory, and tool history, and use them as context. Never edit session files.

## Claude Code sessions

Stored as one JSONL file per session:

    C="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects"

Find:
- this directory's sessions: `ls -t "$C/$(pwd | sed 's/[^A-Za-z0-9]/-/g')"/*.jsonl | head`
- by id: `ls "$C"/*/<id>*.jsonl`
- by topic: `grep -l -i "<words>" "$C"/*/*.jsonl | xargs ls -t | head`
- most recent anywhere: `ls -t "$C"/*/*.jsonl | head`

Read:

    jq -r 'select(.type=="user" or .type=="assistant")
      | .type as $r | .message.content
      | if type=="string" then . else (map(select(.type=="text").text) | join("\n")) end
      | select(length>0) | "\($r): \(.)"' <file> | tail -n 400

## Claude memory and project context

    CC="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"; C="$CC/projects"

- global instructions: `$CC/CLAUDE.md`
- project memory: `$C/<slug>/memory/MEMORY.md` (index), then the files it links in the same folder
- project instructions: `CLAUDE.md` / `AGENTS.md` in the session's working dir (see `cwd` below)
- prompt history across all sessions: `$CC/history.jsonl` (`display`, `project`, `sessionId`), good for "which session did I ask about X"

## More from a Claude session file

    title:        jq -r 'select(.type=="ai-title").aiTitle' <file> | tail -1
    cwd:          jq -r 'select(.cwd).cwd' <file> | head -1
    summaries:    jq -r 'select(.isCompactSummary==true).message.content | if type=="string" then . else map(.text//"")|join("\n") end' <file>
    tool calls:   jq -r 'select(.type=="assistant").message.content[]? | select(.type=="tool_use") | "\(.name): \(.input|tostring|.[0:200])"' <file>
    files edited: jq -r 'select(.type=="assistant").message.content[]? | select(.type=="tool_use" and (.name=="Edit" or .name=="Write")).input.file_path' <file> | sort -u
    subagents:    ls $C/<slug>/<session-id>/subagents/ 2>/dev/null

Read compaction summaries first. They are the densest context. Pull tool calls only when the user asks how something was done.

## Never read

`$CC/sessions/`, `.credentials.json`, `settings*.json` env values, `backups/`: these hold auth tokens and keys.

## opencode sessions

Ask the CLI, never the storage files. Under a profile, use its launcher (`oc-<name>`) instead of `opencode`, so you get that account's sessions.

Find (lists sessions for the current project, so cd there first):

    opencode session list --format json | jq -r '.[] | "\(.id)\t\(.title)"'

Read:

    opencode session export <id> | jq -r '.messages[]
      | select(.type=="user" or .type=="assistant")
      | .type as $r | (if $r=="user" then .text else ([.content[]? | select(.type=="text").text] | join("\n")) end)
      | select(length>0) | "\($r): \(.)"' | tail -n 400

## How to use it

1. If the user didn't say which session, list candidates (id, title or first line, date) and ask which one.
2. Read the conversation, then summarize in a few lines what was decided and what is still open before acting on it.
3. If the transcript is long, read the tail first and go further back only if needed.
