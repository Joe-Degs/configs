from __future__ import annotations

import argparse
from datetime import date, datetime
import os
from pathlib import Path
import sys

import vault


SCRIPTS = Path(__file__).resolve().parent
HELP = """Update project notes.

  vt log garden "entry"           Append a timestamped project log entry.
  vt log garden:assign "entry"    Record an assignment.
  vt log garden:works "entry"     Record what worked.
  vt log garden:issues "entry"    Record what went wrong.
  vt add garden next "task"       Add a project task.
  vt add garden later "task"      Save a task for later.
  vt move garden "task" blocked   Move an existing task.
  vt done garden "task"           Complete an existing task.
  vt sync                         Run the guarded Obsidian sync.

Use a project name or alias. Type vt help --all for more."""
DETAILS = """
  vt log PROJECT[:KEY] ENTRY [--heading TITLE | --new-heading TITLE]
  vt add PROJECT next|blocked|later TASK [high|medium|low] [YYYY-MM-DD]
  vt move PROJECT SEARCH next|blocked|later
  vt done PROJECT SEARCH [YYYY-MM-DD]

Set log: "Note.md#Heading" and log-KEY: "Note.md#Heading" in the project's
main note. --heading selects an existing section, --new-heading creates one.
Task commands also accept absolute or vault-relative note paths.
Run vault.py --help in the obsidian-vault scripts folder for more operations."""


def vault_root() -> Path:
    root = Path(os.environ.get("OBSIDIAN_VAULT_PATH") or Path.home() / "dev/Obsidian").expanduser().resolve()
    if not root.is_dir():
        raise ValueError("vault not found; set OBSIDIAN_VAULT_PATH")
    return root


def project_index(root: Path) -> tuple[list[vault.Project], dict[str, str]]:
    today = date.today()
    notes = [
        vault.note_from(path.relative_to(root).as_posix(), vault.read_note(path), today)
        for path in vault.note_paths(root)
        if path.name in ("index.md", "project-overview.md") or path.parent == root / "Areas/Projects"
    ]
    projects = vault.discover(root, notes, today, "", history=False)
    return projects, {note.path: note.body for note in notes}


def project_note(root: Path, name: str) -> Path:
    projects, _ = project_index(root)
    project = vault.resolve_project(projects, name, exact_only=True)
    if not project.main_note:
        raise ValueError(f"{project.name}: no main note")
    return vault.safe_path(root, project.main_note)


def log_target(root: Path, destination: str) -> tuple[Path, str]:
    name, sep, key = destination.partition(":")
    main = project_note(root, name)
    field = "log-" + key if sep else "log"
    lines = main.read_text(encoding="utf-8").splitlines()
    end = vault.frontmatter_end(lines)
    values = [vault.scalar(line.partition(":")[2]) for line in lines[1:end]
              if line.startswith(field + ":")]
    if len(values) != 1 or "#" not in values[0]:
        raise ValueError(f'set exactly one {field}: "Note.md#Heading" in {main.name}')
    filename, heading = values[0].split("#", 1)
    path = vault.safe_path(root, str(main.parent / filename))
    if (not filename.endswith(".md") or Path(filename).is_absolute() or ".." in Path(filename).parts
            or not path.is_relative_to(main.parent) or not path.is_file() or not heading.strip()):
        raise ValueError(f"invalid log target for {destination}; select a project note and heading")
    return path, heading.strip()


def append_entry(text: str, heading: str, entry: str, create: bool) -> str:
    if not heading.strip() or not entry.strip() or any(c in entry + heading for c in "\r\n"):
        raise ValueError("heading and entry must be nonempty single lines")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    headings = [(number - 1, len(match[1]), match[2]) for number, line in vault.visible_lines(text)
                if (match := vault.HEADING.match(line))]
    matches = [index for index, _, title in headings if title == heading]
    if create:
        if matches:
            raise ValueError(f"heading already exists: {heading}")
        index = next((i for i, level, _ in headings if level == 2), len(lines))
        prefix = f"## {heading}{newline}{newline}"
    else:
        if len(matches) != 1:
            raise ValueError(f"expected one heading named {heading!r}, found {len(matches)}")
        index = next((i for i, _, _ in headings if i > matches[0]), len(lines))
        prefix = ""
    while index and not lines[index - 1].strip():
        index -= 1
    before = "".join(lines[:index])
    if before and not before.endswith("\n"):
        before += newline
    if create or (index and vault.HEADING.match(lines[index - 1])):
        before += newline
    return before + prefix + entry + newline + "".join(lines[index:])


def log(root: Path, args: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="vt log")
    parser.add_argument("destination")
    parser.add_argument("entry")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--heading")
    group.add_argument("--new-heading")
    options = parser.parse_args(args)
    path, heading = log_target(root, options.destination)
    if options.new_heading is not None:
        heading = options.new_heading
    elif options.heading is not None:
        heading = options.heading
    with vault.session_lock(root, "log:" + str(path)):
        text = path.read_bytes().decode("utf-8")
        entry = f"- {datetime.now():%Y-%m-%d %H:%M}: {options.entry}"
        vault.atomic_write(path, append_entry(text, heading, entry, options.new_heading is not None))
    print(f"ok: {path.name} > {heading}")


def main(args: list[str]) -> int:
    if not args or args[0] in ("help", "-h", "--help"):
        print(HELP)
        if "--all" in args:
            print(DETAILS)
        return 0
    try:
        command, *rest = args
        if command in ("add", "move", "done"):
            os.execv(str(SCRIPTS / "project-task.sh"), ["project-task.sh", *args])
        root = vault_root()
        if command == "path" and len(rest) == 1:
            print(project_note(root, rest[0]))
        elif command == "log":
            log(root, rest)
        elif command == "sync" and not rest:
            if not (root / ".git").exists() or root == SCRIPTS.parents[4]:
                raise ValueError("expected a separate Obsidian Git checkout; check OBSIDIAN_VAULT_PATH")
            os.execv(str(SCRIPTS / "sync-repo.sh"), ["sync-repo.sh", str(root)])
        else:
            raise ValueError("invalid command; type vt help")
        return 0
    except (OSError, ValueError) as exc:
        print(f"vt: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
