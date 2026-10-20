---
description: Curate podcast episodes worth listening to, or mark one loved. Usage: /listen [loved <search>]
---

Find podcast episodes worth listening to, matched against what the user actually reads and what has landed before. Episodes are the unit here, not shows: he follows shows in Spotify, and the vault only tracks individual episodes.

## Usage

- `/listen` - curate new episodes
- `/listen distributed systems` - curate, narrowed to a topic
- `/listen loved clock synchronization` - mark an already-captured episode as loved

## Curating

Read both signals before searching. Current inbox plus the two previous months, same window `/bored` uses:

```bash
bash ~/.claude/skills/obsidian-vault/scripts/inbox-path.sh
```

- **topic signal**: `#reading` entries. What he is reading now is what he wants to listen to.
- **taste signal**: `#podcast` entries carrying `[loved::]`. Shows are emergent, so if three loved episodes share a show, weight that show.

Then search the web for specific episodes. Rules that matter:

- name real episodes with real titles and guests, verified against a source. Never infer an episode from a show's general subject matter. He has caught invented titles before and it costs trust.
- match to something concrete in his lists and say which. "Technical and in-depth" is not a match, "you read the ARM vs x86 memory model piece and this is the hardware half of it" is.
- three or four at a time, not a survey.
- do not capture anything yet. Present, then ask.

On his yes, capture each through the script:

```bash
bash ~/.claude/skills/obsidian-vault/scripts/add-entry.sh lists podcast "<episode title, show>" "<why it matches>"
```

## Marking one loved

`[done::]` means listened and says nothing about quality, which is the whole reason this field exists. Loved episodes are the curation signal, so the marker has to be separate.

Find the entry the way `/done` does, over the current and two previous months:

```bash
rg -i "^\s*- \[added::.*#podcast.*$SEARCH" "$VAULT/Inbox" --type md
```

Then add both fields, since loving it implies having listened to it:

```
- [added:: 2026-10-04] #podcast <episode> - why
```

becomes

```
- [added:: 2026-10-04] [done:: 2026-10-11] [loved:: 2026-10-11] #podcast <episode> - why
```

If the line already carries `[done::]`, add only `[loved::]` and leave the original completion date alone. Use today's date for a new marker.

On multiple matches, list them and ask which. On none, say so rather than guessing.

## Confirm

For curation, report what was captured, one line each. For a loved marker:

```
Loved: <episode> (also marked listened)
```
