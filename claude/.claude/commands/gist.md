---
description: Publish a vault note as a GitHub gist to share. Usage: /gist <note> [--public]
---

Publish a note from the Obsidian vault as a GitHub gist, with the vault-only syntax stripped so it reads correctly to someone who has never seen the vault.

## Usage

- `/gist Resources/Notes/Distributed Systems/vector-clocks-and-protocols.md`
- `/gist vector clocks` (resolve through the vault map)
- `/gist my cloudformation note --public`

## Parse input

- **note**: required, either a path relative to the vault or a description to resolve through the vault map the way `/pull-context` does. If more than one note matches, list the candidates and ask which.
- **--public**: optional. Without it the gist is secret.

## Clean the note

```bash
bash ~/.claude/skills/obsidian-vault/scripts/note-to-gist.sh "<note-path>"
```

Writes the cleaned markdown to stdout. It drops the YAML frontmatter, turns `[[note]]` into `note` and `[[note|display]]` into `display`, and reduces `[field:: value]` to `value`. Warnings about `![[...]]` embeds, which cannot resolve in a gist, go to stderr. Pass those warnings on rather than swallowing them.

If the script exits non-zero, report the error and stop.

## Confirm before publishing

Always, regardless of what the note is. A gist URL is shareable the moment it exists and can be cached or indexed even after deletion, and vault notes routinely carry client, employer and personal detail.

Show the user, before creating anything:

- the resolved note path and how many lines the cleaned output runs to
- whether it will be secret or public
- the cleaned content itself, or its first 40 lines or so with a note of how much was trimmed, if it is long
- anything in it that looks like it should not travel: client or employer names, money, credentials, people's names, file paths that reveal infrastructure

Wait for an explicit yes. Never publish in the same turn as the preview.

## Execute

```bash
bash ~/.claude/skills/obsidian-vault/scripts/note-to-gist.sh "<note-path>" \
  | gh gist create - -f "<filename>.md" -d "<description>"
```

- **filename**: the note's own basename, so the gist file keeps a recognizable name
- **description**: the note's frontmatter `title` if it has one, otherwise its first H1, otherwise the basename
- add `--public` only when the user asked for it

## Confirm

Report the gist URL from the command output and whether it is secret or public. Example:

```
Published (secret): https://gist.github.com/Joe-Degs/abc123
vector-clocks-and-protocols.md, 121 lines
```

Mention that secret gists are unlisted rather than private, so anyone with the link can read it.
