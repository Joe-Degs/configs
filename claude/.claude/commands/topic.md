---
description: Spin the current thread out into its own persistent Claude session. Usage: /topic <label> [dir]
---

Split a thread out of this conversation into a Claude session of its own, for work that is going to run over several days instead of cluttering the session it started in.

## Usage

- `/topic vault-hub-topic-sessions`
- `/topic riscv-emulator ~/dev/nt-mips`
- `/topic clrs-chapter-4`

## Parse input

- **label**: required, kebab-case, names the herdr workspace and is how the session is found again
- **dir**: optional path, defaults to the Obsidian vault

If no label is given, propose one from the thread and confirm it before spawning.

## Write the handoff

Summarize the thread being split off, and write it to the session scratchpad as a plain markdown file. Cover:

- what this thread is and why it was spun out
- where the thinking got to, including decisions already made and why
- what happens next
- any files, paths, or links already involved

Write it as a briefing for a session that has none of this conversation's context. Do not assume it can see anything discussed here. Keep the voice plain and skip preamble.

The file is only a courier for the opening message. It is not a vault note, so do not write it into the vault. If the thread later earns a real note or a project folder, that is a separate decision to make then.

## Execute

```bash
claude-topic <label> [dir] --prompt-file <scratchpad-path>
```

The script creates a herdr workspace, starts `claude --remote-control` in it, waits for the agent to come up, then submits the handoff as the opening prompt. When dir is somewhere other than the vault it also passes `--add-dir` for the vault so the session can still reach the notes.

If a workspace with that label already exists the script says so and exits without spawning a second one. Report that rather than picking a new label.

## Confirm

Report the workspace id from the script output, and that the session is reachable from the Claude app and claude.ai/code as well as locally. Example:

```
Spun out 'clrs-chapter-4' into w3:p1, seeded with where we got to.
Reachable from the Claude app, or attach locally with: herdr
```
