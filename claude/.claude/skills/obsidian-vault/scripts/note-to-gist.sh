#!/bin/bash
# Usage: note-to-gist.sh <note-path>
#
# Writes a vault note to stdout with the vault-only syntax removed, so it reads correctly
# to someone who has never seen the vault:
#
#   YAML frontmatter      dropped
#   [[note]]              -> note
#   [[note|display]]      -> display
#   [field:: value]       -> value
#
# Warnings about things that cannot survive the trip go to stderr, so stdout stays clean
# enough to pipe straight into `gh gist create -`.

set -euo pipefail

die() { echo "note-to-gist: $*" >&2; exit 1; }

note="${1:-}"
[[ -n "$note" ]] || { echo "usage: note-to-gist.sh <note-path>" >&2; exit 1; }
[[ -f "$note" ]] || die "note not found: $note"

# Embeds point at vault-local files a gist reader cannot fetch.
if grep -q '!\[\[' "$note"; then
  echo "note-to-gist: warning, $note has ![[...]] embeds that will not resolve in a gist:" >&2
  grep -n '!\[\[' "$note" | sed 's/^/  /' >&2
fi

awk '
  # Drop a frontmatter block, but only when --- is the very first line.
  NR == 1 && $0 == "---" { in_fm = 1; next }
  in_fm && $0 == "---"   { in_fm = 0; skip_blanks = 1; next }
  in_fm                  { next }

  # Swallow blank lines left behind where the frontmatter used to be.
  skip_blanks && $0 == "" { next }
  { skip_blanks = 0 }

  { print }
' "$note" \
  | sed -E '
      s/!?\[\[([^]|]*)\|([^]]*)\]\]/\2/g
      s/!?\[\[([^]]*)\]\]/\1/g
      s/\[[A-Za-z0-9_-]+:: *([^]]*)\]/\1/g
    '
