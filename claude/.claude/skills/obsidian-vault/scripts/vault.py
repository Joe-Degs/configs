#!/usr/bin/env python3
from __future__ import annotations

import argparse
import difflib
import fcntl
import hashlib
import json
import os
import re
import shlex
import socket
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional, Sequence


DATE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
CHECKBOX = re.compile(r"^\s*(?:[-+*]|\d+[.)])\s+\[([ xX])\](?:[ \t]+|$)(.*)")
BUCKETS = ("next", "blocked", "later")


@dataclass
class Metadata:
    status: str = ""
    owner: str = ""
    area: str = ""
    note_type: str = ""
    aliases: list[str] = field(default_factory=list)
    tracked: str = ""
    has_tracked: bool = False
    created: str = ""
    updated: str = ""


@dataclass
class Task:
    text: str
    path: str
    line: int
    bucket: str
    completed: bool
    done_date: Optional[date]
    due: Optional[date]
    high_priority: bool


@dataclass
class Waiting:
    person: str
    text: str
    path: str


@dataclass
class Note:
    path: str
    title: str
    headings: str
    body: str
    metadata: Metadata
    touched: Optional[date]
    tasks: list[Task]
    waiting: list[Waiting]
    state: str


@dataclass
class RecentNote:
    path: str
    title: str
    touched: Optional[date]


@dataclass
class Counts:
    next: int = 0
    blocked: int = 0
    later: int = 0

    @property
    def total(self) -> int:
        return self.next + self.blocked + self.later


@dataclass
class Session:
    id: str
    updated: str
    machine: str
    project: str
    state: str
    what: str
    decision: str
    ref: str
    override: bool
    path: str

    @property
    def timestamp(self) -> datetime:
        return datetime.fromisoformat(self.updated.replace("Z", "+00:00"))


@dataclass
class Project:
    name: str
    path: str
    main_note: Optional[str]
    aliases: list[str]
    status: str
    raw_status: str
    last_touched: Optional[date]
    last_tracked: Optional[date]
    left: Counts
    done: int
    unfiled: int
    tasks: list[Task]
    overdue: list[Task]
    high_priority: list[Task]
    waiting: list[Waiting]
    where_things_stand: str
    recent_notes: list[RecentNote]
    worked_since_tracked: bool
    area: str = "unset"
    attention: list[str] = field(default_factory=list)
    sessions: list[Session] = field(default_factory=list)


@dataclass
class SearchResult:
    path: str
    date: Optional[date]
    project: Optional[str]
    line: str


@dataclass
class SyncedChange:
    machine: str
    authored: Optional[str]


@dataclass
class SyncState:
    reference: Optional[str]
    machines: list[SyncedChange]


@dataclass
class Change:
    path: str
    kind: str
    opened: int = 0
    finished: int = 0
    metadata_only: bool = True
    update_activity: bool = False


@dataclass
class OverdueNote:
    path: str
    count: int


@dataclass
class Overdue:
    total: int
    recent: list[Task]
    older: list[OverdueNote]
    priority_inbox: list[Task]


@dataclass
class Update:
    project: str
    main_note: Optional[str]
    state: str
    opened: int
    finished: int
    waiting: list[Waiting]
    notes: list[str]
    sessions: list[Session] = field(default_factory=list)


@dataclass
class Status:
    projects: list[Project]
    overdue: Overdue


@dataclass
class OpenProject:
    name: str
    path: str
    attention: list[str]
    next_step: str
    tasks: list[Task] = field(default_factory=list)


@dataclass
class OpenArea:
    area: str
    sessions: list[Session] = field(default_factory=list)
    projects: list[OpenProject] = field(default_factory=list)


@dataclass
class OpenItems:
    count: int
    areas: list[OpenArea]


def needs_attention(project: Project, today: date, owner: str = "") -> list[str]:
    if project.status == "done":
        return []
    reasons: list[str] = []
    waiting = sum(item.person.casefold() == (owner or "vault owner").casefold() for item in project.waiting)
    if waiting:
        reasons.append(f"{waiting} waiting on {owner or 'vault owner'}")
    if project.status == "paused":
        return reasons
    overdue = [task for task in project.overdue if task.due]
    if overdue:
        reasons.append(f"{len(overdue)} overdue; oldest due {min(task.due for task in overdue)}")
    if project.status == "active":
        if project.last_touched is None:
            reasons.append("no last-touched date")
        elif (today - project.last_touched).days >= 30:
            reasons.append(f"untouched for {(today - project.last_touched).days} days")
    return reasons


def parse_date(value: str) -> Optional[date]:
    match = DATE.search(value)
    if match:
        try:
            return date.fromisoformat(match.group())
        except ValueError:
            return None
    return None


def dated_marker(text: str, marker: str) -> Optional[date]:
    match = re.search(re.escape(marker) + r"\s*(\d{4}-\d{2}-\d{2})", text)
    return parse_date(match.group(1)) if match else None


def scalar(value: str) -> str:
    value = value.strip()
    if value.startswith('"'):
        match = re.match(r'"((?:[^"\\]|\\.)*)"', value)
        if match:
            return str(json.loads(match.group()))
    if value.startswith("'"):
        match = re.match(r"'((?:[^']|'')*)'", value)
        if match:
            return match.group(1).replace("''", "'")
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def frontmatter_end(lines: list[str]) -> int:
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() in ("---", "..."):
                return index + 1
    return 0


def metadata_from(lines: list[str]) -> Metadata:
    result = Metadata()
    end = frontmatter_end(lines)
    in_aliases = False
    for line in lines[1:end - 1] if end else []:
        item = re.match(r"^\s+-\s+(.*)", line)
        if in_aliases and item:
            result.aliases.append(scalar(item.group(1)))
            continue
        match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)", line)
        if not match:
            continue
        key, raw = match.groups()
        in_aliases = key == "aliases"
        value = scalar(raw)
        if key == "aliases":
            if value.startswith("[") and value.endswith("]"):
                lexer = shlex.shlex(value[1:-1], posix=True)
                lexer.whitespace = ","
                lexer.whitespace_split = True
                lexer.commenters = ""
                result.aliases = [item.strip() for item in lexer if item.strip()]
            elif value:
                result.aliases = [value]
        elif key in ("status", "owner", "area", "note_type", "tracked", "created", "updated"):
            setattr(result, key, value)
            if key == "tracked":
                result.has_tracked = True
    return result


def visible_lines(text: str) -> Iterator[tuple[int, str]]:
    lines = text.splitlines(keepends=True)
    end = frontmatter_end(lines)
    fence = ""
    length = 0
    for index, raw in enumerate(lines):
        if index < end:
            continue
        line = raw.rstrip("\r\n")
        marker = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker.group(1)[0] == fence and len(marker.group(1)) >= length and not marker.group(2).strip():
                fence = ""
            continue
        if marker:
            fence = marker.group(1)[0]
            length = len(marker.group(1))
            continue
        yield index + 1, line


def note_from(path: str, text: str, today: date) -> Note:
    metadata = metadata_from(text.splitlines(keepends=True))
    dates = [parse_date(value) for value in (metadata.created, metadata.updated)]
    dates.extend(parse_date(value) for value in DATE.findall(Path(path).name))
    tasks: list[Task] = []
    waiting: list[Waiting] = []
    headings: list[str] = []
    state: list[str] = []
    title = Path(path).stem
    section = ""
    section_name = ""
    bucket = ""
    for number, line in visible_lines(text):
        heading = HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            name = heading.group(2)
            headings.append(name)
            if level == 1 and title == Path(path).stem:
                title = name
            dates.extend(parse_date(value) for value in DATE.findall(re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", "", name)))
            if level <= 2:
                section = name.casefold() if level == 2 else ""
                section_name = name if level == 2 else ""
                bucket = ""
            elif level == 3:
                bucket = name.casefold() if section == "project tasks" else ""
            continue
        if re.match(r"^Updated:", line, re.IGNORECASE):
            dates.extend(parse_date(value) for value in DATE.findall(re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", "", line)))
        dates.append(dated_marker(line, "✅"))
        task = CHECKBOX.match(line)
        if task:
            tasks.append(Task(
                task.group(2), path, number,
                bucket if section == "project tasks" and bucket in BUCKETS else "unfiled",
                task.group(1).lower() == "x", dated_marker(line, "✅"),
                dated_marker(line, "📅"), "⏫" in line,
            ))
        plain = re.sub(r"^\s*[-+*]\s+(?:\[[ xX]\]\s+)?", "", line)
        if section == "where things stand":
            state.append(line)
            match = re.match(r"waiting on\s+([^:]+):\s*(.+)", plain, re.IGNORECASE)
            if match:
                waiting.append(Waiting(match.group(1).strip(), match.group(2), path))
        if section.startswith("waiting on ") and re.match(r"^\s*[-+*]\s+", line):
            if not task or task.group(1) == " ":
                waiting.append(Waiting(section_name[len("waiting on "):], plain, path))
        if task and task.group(1) == " " and section == "project tasks" and bucket == "blocked":
            match = re.match(r"waiting on\s+([^:]+):\s*(.+)", task.group(2), re.IGNORECASE)
            waiting.append(Waiting(match.group(1).strip() if match else "unassigned",
                                   match.group(2) if match else task.group(2), path))
    valid = [value for value in dates if value and value <= today]
    return Note(path, title, "\n".join(headings), text, metadata,
                max(valid) if valid else None, tasks, waiting, "\n".join(state).strip())


def note_paths(root: Path) -> Iterator[Path]:
    for directory, folders, files in os.walk(root, followlinks=False):
        folders[:] = sorted(name for name in folders if not name.startswith(".")
                            and not (Path(directory) / name).is_symlink())
        for name in sorted(files):
            path = Path(directory) / name
            if name.lower().endswith(".md") and not name.startswith(".") and not path.is_symlink():
                yield path


def read_note(path: Path, warn: bool = False) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        if warn:
            print(f"warning: invalid UTF-8 in {path}; using replacement characters", file=sys.stderr)
        return data.decode("utf-8", errors="replace")


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), "--no-optional-locks", *args],
        text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
        env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
    )


def git_text(root: Path, *args: str) -> str:
    result = git(root, *args)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "git command failed")
    return result.stdout


def git_touched(root: Path, path: str, today: date) -> Optional[date]:
    result = git(root, "log", "--format=%H %cs", "--before=" + str(today + timedelta(days=1)), "--", path)
    if result.returncode:
        return None
    for entry in result.stdout.splitlines():
        commit, stamp = entry.split()
        parents = git_text(root, "rev-list", "--parents", "-n", "1", commit).split()
        parent = parents[1] if len(parents) > 1 else ""
        paths = git_text(root, "diff-tree", "--root", "--no-commit-id", "--name-only",
                         "--no-renames", "-r", "-z", commit, "--", path).split("\0")
        for changed in paths:
            if not changed.endswith(".md") or generated_path(changed):
                continue
            before = blob(root, parent, changed) if parent else None
            after = blob(root, commit, changed)
            if not frontmatter_only(before, after):
                return parse_date(stamp)
    return None


def main_note(root: Path, path: Path) -> Optional[str]:
    if path.is_file():
        return path.relative_to(root).as_posix()
    for name in ("index.md", "project-overview.md"):
        candidate = path / name
        if candidate.is_file() and not candidate.is_symlink():
            return candidate.relative_to(root).as_posix()
    return None


def group_waiting(items: list[Waiting], owner: str) -> list[Waiting]:
    unique: dict[tuple[str, str, str], Waiting] = {}
    names = {owner.casefold(): owner} if owner else {}
    for item in items:
        name = names.setdefault(item.person.casefold(), item.person)
        item = Waiting(name, item.text, item.path)
        unique.setdefault((item.person.casefold(), item.text, item.path), item)
    return sorted(unique.values(), key=lambda item: (
        item.person.casefold() != owner.casefold(), item.person.casefold(), item.path, item.text,
    ))


def owns(project_path: str, note_path: str) -> bool:
    return note_path == project_path or note_path.startswith(project_path + "/")


def discover(root: Path, notes: list[Note], today: date, owner: str, *, history: bool = True) -> list[Project]:
    area = root / "Areas/Projects"
    candidates = [
        path for path in sorted(area.iterdir()) if not path.name.startswith(".")
        and not path.is_symlink() and (path.is_dir() or path.suffix.lower() == ".md")
        and path.name.casefold() != "readme.md"
    ] if area.is_dir() else []
    for note in notes:
        path = Path(note.path)
        if path.name not in ("index.md", "project-overview.md"):
            continue
        if path.parts[0] == "Archive" or path.parts[:2] == ("Resources", "Templates"):
            continue
        folder = root / path.parent
        if main_note(root, folder) == note.path and note.metadata.has_tracked and folder not in candidates:
            candidates.append(folder)
    paths = sorted(set(path.relative_to(root).as_posix() for path in candidates))
    by_path = {note.path: note for note in notes}
    projects: list[Project] = []
    for path in paths:
        main = main_note(root, root / path)
        metadata = by_path[main].metadata if main in by_path else Metadata()
        children = [note for note in notes if owns(path, note.path) and not any(
            other != path and owns(path, other) and owns(other, note.path) for other in paths
        )]
        tasks = [task for note in children for task in note.tasks]
        opened = [task for task in tasks if not task.completed]
        counts = Counts(*(sum(task.bucket == bucket for task in opened) for bucket in BUCKETS))
        touched = max((note.touched for note in children if note.touched), default=None)
        if history and touched is None:
            touched = git_touched(root, path, today)
        tracked = parse_date(metadata.tracked)
        status = metadata.status.casefold()
        project = Project(
            Path(path).stem if (root / path).is_file() else Path(path).name,
            path, main, metadata.aliases, status if status in ("active", "paused", "done") else "unset",
            metadata.status, touched, tracked, counts,
            sum(task.completed and task.done_date is not None and today - timedelta(days=13) <= task.done_date <= today
                for task in tasks),
            sum(task.bucket == "unfiled" for task in opened), tasks,
            [task for task in opened if task.due and task.due < today],
            [task for task in opened if task.high_priority],
            group_waiting([item for note in children for item in note.waiting], owner),
            by_path[main].state if main in by_path else "",
            [RecentNote(note.path, note.title, note.touched) for note in
             sorted(children, key=lambda note: (note.touched or date.min, note.path), reverse=True)[:5]],
            bool(touched and tracked and touched > tracked),
        )
        project.area = metadata.area.casefold() or "unset"
        project.attention = needs_attention(project, today, owner)
        projects.append(project)
    return sorted(projects, key=lambda project: project.name.casefold())


def project_key(value: str) -> str:
    return re.sub(r"[\s-]+", "", value.casefold())


def resolve_project(projects: list[Project], query: str, *, exact_only: bool = False) -> Project:
    name = project_key(query)
    exact = [project for project in projects if name in [
        project_key(value) for value in [project.name, Path(project.path).name, *project.aliases]
    ]]
    matches = exact or [project for project in projects if not exact_only and name and any(
        name in project_key(value) for value in [project.name, *project.aliases]
    )]
    if len(matches) == 1:
        return matches[0]
    reason = "ambiguous" if matches else "unknown"
    if not matches:
        matches = sorted(projects, key=lambda project: max(
            difflib.SequenceMatcher(None, name, project_key(value)).ratio()
            for value in [project.name, *project.aliases]
        ), reverse=True)[:5]
    raise ValueError(f"{reason} project {query!r}; candidates: " + ", ".join(project.name for project in matches)
                     + ". Type `vault.py project` to list projects.")


def project_for_note(projects: list[Project], path: str) -> Optional[Project]:
    matches = [project for project in projects if owns(project.path, path)]
    return max(matches, key=lambda project: len(project.path)) if matches else None


def safe_path(root: Path, value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ValueError("note must be inside the vault")
    if candidate.is_symlink() or any(parent.is_symlink() for parent in candidate.parents if parent != root):
        raise ValueError("symlink notes are not supported")
    return resolved


def sessions_directory(root: Path, notes: list[Note], required: bool = False) -> Optional[Path]:
    configured = os.environ.get("VAULT_SESSIONS_DIR")
    if configured:
        directory = safe_path(root, configured)
        if not directory.is_dir():
            raise ValueError("VAULT_SESSIONS_DIR must name an existing vault folder")
        return directory
    folders = {Path(note.path).parent for note in notes if note.metadata.note_type == "sessions"}
    if len(folders) > 1:
        raise ValueError("multiple sessions folders; set VAULT_SESSIONS_DIR")
    if folders:
        return safe_path(root, str(next(iter(folders))))
    if required:
        raise ValueError("set VAULT_SESSIONS_DIR or add a note with note_type: sessions")
    return None


def inline_session_field(text: str, key: str) -> tuple[str, str]:
    prefix = f"[{key}:: "
    if not text.startswith(prefix):
        raise ValueError(f"expected {prefix}value]")
    depth = 1
    for index in range(len(prefix), len(text)):
        if text[index] == "[":
            depth += 1
        elif text[index] == "]":
            depth -= 1
        if depth == 0:
            return text[len(prefix):index], text[index + 1:]
    raise ValueError(f"unclosed {key} field")


def readable_session(row: Session) -> str:
    values = (row.id, row.updated, row.project, row.state, row.what, row.decision, row.ref)
    for value in values:
        if "\n" in value or "\r" in value or value != value.strip():
            raise ValueError("session fields must be single lines without surrounding whitespace")
        if re.search(r"\[(?:session|updated|project|state|decision|ref|override)::", value):
            raise ValueError("session text cannot contain reserved inline session fields")
        depth = 0
        for character in value:
            depth += (character == "[") - (character == "]")
            if depth < 0:
                raise ValueError("session fields must have balanced square brackets")
        if depth:
            raise ValueError("session fields must have balanced square brackets")
    line = f"- [session:: {row.id}] [updated:: {row.updated}] [project:: {row.project}] [state:: {row.state}] {row.what}"
    if row.decision:
        line += f" [decision:: {row.decision}]"
    if row.ref:
        line += f" [ref:: {row.ref}]"
    if row.override:
        line += " [override:: true]"
    return line


def parse_readable_session(path: str, line: str) -> Session:
    rest = line[2:]
    fields: list[str] = []
    for key in ("session", "updated", "project", "state"):
        value, rest = inline_session_field(rest, key)
        fields.append(value)
        if not rest.startswith(" "):
            raise ValueError(f"expected space after {key} field")
        rest = rest[1:]
    start = re.search(r" \[(?:decision|ref|override):: ", rest)
    what = rest[:start.start()] if start else rest
    rest = rest[start.start():] if start else ""
    options: dict[str, str] = {}
    while rest:
        match = re.match(r" \[(decision|ref|override):: ", rest)
        if not match or match[1] in options:
            raise ValueError("invalid or duplicate session field")
        key = match[1]
        options[key], rest = inline_session_field(rest[1:], key)
    if options.get("override", "false") not in ("true", "false"):
        raise ValueError("session override must be true or false")
    identifier, updated, project, state = fields
    return Session(identifier, updated, Path(path).stem.removeprefix("sessions-"), project,
                   state, what, options.get("decision", ""), options.get("ref", ""),
                   options.get("override") == "true", path)


def session_rows(path: str, text: str, strict: bool = False) -> list[Session]:
    rows: list[Session] = []
    lines = text.splitlines()
    end = frontmatter_end(lines)
    for number, line in enumerate(lines[end:], start=end + 1):
        if not line.strip() or HEADING.match(line):
            continue
        try:
            if line.startswith("- {"):
                values = json.loads(line[2:])
                keys = ("id", "updated", "machine", "project", "state", "what", "decision", "ref")
                if not isinstance(values, dict) or any(not isinstance(values.get(key), str) for key in keys):
                    raise ValueError("session fields must be strings")
                if not isinstance(values.get("override"), bool):
                    raise ValueError("session override must be a boolean")
                row = Session(*(values[key] for key in keys), values["override"], path)
            elif line.startswith("- [session:: "):
                row = parse_readable_session(path, line)
            else:
                raise ValueError("expected a session bullet")
            if row.state not in ("open", "waiting", "parked", "done") or not row.id.strip() or not row.project.strip() or not row.what.strip():
                raise ValueError("invalid session state, ID or project")
            if row.state == "waiting" and (not row.decision.strip() or not row.ref.strip()):
                raise ValueError("waiting requires decision and ref")
            if row.timestamp.tzinfo is None:
                raise ValueError("session time must include a timezone")
            if row.machine != Path(path).stem.removeprefix("sessions-"):
                raise ValueError("session machine does not match its note")
            readable_session(row)
            rows.append(row)
        except (ValueError, TypeError) as error:
            message = f"invalid session at {path}:{number}: {error}"
            if strict:
                raise ValueError(f"refusing to rewrite {message}")
            print(f"warning: {message}; skipped", file=sys.stderr)
    return rows


def newest_sessions(rows: list[Session]) -> list[Session]:
    newest: dict[str, Session] = {}
    for row in sorted(rows, key=lambda row: (row.timestamp, row.state == "done", row.machine)):
        newest[row.id] = row
    return sorted(newest.values(), key=lambda row: (row.timestamp, row.id), reverse=True)


def load_sessions(root: Path, notes: list[Note]) -> list[Session]:
    directory = sessions_directory(root, notes)
    if directory is None:
        return []
    rows = [row for note in notes if (root / note.path).parent == directory
            and Path(note.path).name.startswith("sessions-") for row in session_rows(note.path, note.body)]
    return newest_sessions(rows)


def attach_sessions(projects: list[Project], sessions: list[Session], today: date, owner: str) -> None:
    for project in projects:
        project.sessions = [row for row in sessions if row.project.casefold() == project.name.casefold()]
        project.waiting = group_waiting(project.waiting + [
            Waiting(owner or "vault owner", f"{row.what}; decision: {row.decision}; ref: {row.ref}", row.path)
            for row in project.sessions if row.state == "waiting"
        ], owner)
        project.attention = needs_attention(project, today, owner)


@contextmanager
def session_lock(root: Path, machine: str) -> Iterator[None]:
    key = hashlib.sha256((str(root.resolve()) + "\0" + machine).encode("utf-8")).hexdigest()
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    if not state.is_absolute():
        raise ValueError("XDG_STATE_HOME must be an absolute path")
    directory = state / "vault/sessions"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (key + ".lock")
    descriptor = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(descriptor, "a") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def set_session(root: Path, notes: list[Note], project: Project, identifier: str, state: str,
                what: str, decision: Optional[str], ref: Optional[str], override: Optional[bool]) -> Session:
    if not identifier.strip() or not what.strip():
        raise ValueError("session ID and --what must not be blank")
    directory = sessions_directory(root, notes, required=True)
    if directory is None:
        raise ValueError("sessions folder not configured")
    machine = re.sub(r"[^A-Za-z0-9_-]", "-", os.environ.get("VAULT_MACHINE", socket.gethostname().split(".")[0])).strip("-_")
    if not machine:
        raise ValueError("machine name must contain a letter or digit")
    path = safe_path(root, str(directory / f"sessions-{machine}.md"))
    relative = path.relative_to(root).as_posix()
    with session_lock(root, machine):
        text = path.read_bytes().decode("utf-8") if path.exists() else "---\nnote_type: sessions\n---\n\n# Sessions\n\n"
        rows = session_rows(relative, text, strict=True)
        all_rows = rows + [row for candidate in sorted(directory.glob("sessions-*.md"))
                    if candidate != path and not candidate.is_symlink()
                    for row in session_rows(candidate.relative_to(root).as_posix(), read_note(candidate))]
        previous = next((row for row in newest_sessions(all_rows) if row.id == identifier), None)
        decision = decision if decision is not None else previous.decision if previous else ""
        ref = ref if ref is not None else previous.ref if previous else ""
        override = override if override is not None else previous.override if previous else False
        if state == "waiting" and (not decision.strip() or not ref.strip()):
            raise ValueError("waiting requires --decision and --ref")
        now = datetime.now(timezone.utc).replace(microsecond=0)
        latest = max((row.timestamp for row in all_rows if row.id == identifier), default=now - timedelta(seconds=1))
        updated = max(now, latest + timedelta(seconds=1))
        row = Session(identifier, updated.isoformat(timespec="seconds"), machine, project.name,
                      state, what, decision or "", ref or "", override, relative)
        replacement = readable_session(row)
        lines = text.splitlines(keepends=True)
        entries = iter(rows)
        found = False
        for index in range(frontmatter_end(lines), len(lines)):
            if not lines[index].startswith(("- {", "- [session:: ")):
                continue
            entry = next(entries)
            if entry.id == identifier:
                ending = "\r\n" if lines[index].endswith("\r\n") else "\n" if lines[index].endswith("\n") else ""
                lines[index] = replacement + ending if not found else ""
                found = True
        if not found:
            newline = "\r\n" if "\r\n" in text else "\n"
            if text and not text.endswith("\n"):
                lines.append(newline)
            lines.append(replacement + newline)
        atomic_write(path, "".join(lines))
    return row


def session_line(row: Session) -> str:
    line = f"- {row.id} [{row.state}]: {row.what}"
    if row.decision:
        line += "; decision: " + row.decision
    if row.ref:
        line += "; ref: " + row.ref
    if row.override:
        line += "; started anyway"
    return line + f" ({wikilink(row.path)})"


def open_items(projects: list[Project], area: Optional[str], selected: Optional[Project] = None) -> OpenItems:
    groups: dict[str, OpenArea] = {}
    for project in projects:
        if (selected is not None and project is not selected) or (area is not None and project.area != area.casefold()):
            continue
        sessions = [row for row in project.sessions if row.state in ("open", "waiting")]
        included = selected is not None or project.status not in ("paused", "done")
        attention = project.attention if included else []
        next_step = state_line(project, "next") if selected is not None or project.status == "active" else ""
        tasks = [task for task in project.tasks if not task.completed] if selected is not None else []
        if not sessions and not attention and not next_step and not tasks:
            continue
        group = groups.setdefault(project.area, OpenArea(project.area))
        group.sessions.extend(sessions)
        if attention or next_step or tasks:
            group.projects.append(OpenProject(project.name, project.main_note or project.path,
                                              attention, next_step, tasks))
    areas = [groups[key] for key in sorted(groups)]
    return OpenItems(sum(len(group.sessions) + len(group.projects) for group in areas), areas)


def owner_label(owner: str) -> str:
    return f"you ({owner})" if owner else "you (vault owner)"


def attention_text(reason: str, owner: str) -> str:
    return reason.replace("waiting on " + (owner or "vault owner"), "waiting on " + owner_label(owner))


def render_open(items: OpenItems, owner: str = "") -> str:
    lines = [f"{items.count} unfinished items" if items.count else "nothing unfinished"]
    for group in items.areas:
        lines.extend(["", "## " + group.area])
        lines.extend(session_line(row) for row in sorted(group.sessions, key=lambda row: (row.project, row.id)))
        for project in group.projects:
            lines.append(f"### {wikilink(project.path, project.name)}")
            lines.extend("- " + attention_text(reason, owner) for reason in project.attention)
            if project.next_step:
                lines.append("- next: " + project.next_step)
            lines.extend(f"- {task.text} ({task.path}:{task.line})" for task in project.tasks)
    return "\n".join(lines)


def update_field(text: str, key: str, value: str) -> str:
    lines = text.splitlines(keepends=True)
    end = frontmatter_end(lines)
    newline = "\r\n" if "\r\n" in text else "\n"
    if not end:
        return f"---{newline}{key}: {value}{newline}---" + (newline + text if text else "")
    for index in range(1, end - 1):
        match = re.match(r"^(" + re.escape(key) + r":[ \t]*)(.*?)(\r?\n)?$", lines[index])
        if match:
            comment = re.search(r"(?:[ \t]+|^)#.*$", match.group(2))
            prefix = match.group(1)
            if prefix.endswith(":"):
                prefix += " "
            suffix = comment.group() if comment else ""
            if suffix.startswith("#"):
                suffix = " " + suffix
            lines[index] = prefix + value + suffix + (match.group(3) or "")
            return "".join(lines)
    lines.insert(end - 1, f"{key}: {value}{newline}")
    return "".join(lines)


def update_state(text: str, body: str) -> str:
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    headings = [(number - 1, len(match.group(1)), match.group(2).casefold())
                for number, line in visible_lines(text) if (match := HEADING.match(line))]
    section = next((item for item in headings if item[1:] == (2, "where things stand")), None)
    content = body.replace("\n", newline)
    final_newline = text.endswith("\n")
    if section:
        start = section[0]
        end = next((number for number, level, name in headings if number > start and level <= 2), len(lines))
        replacement = "## where things stand" + newline + newline + content
        replacement += newline + newline if end < len(lines) else (newline if final_newline else "")
        return "".join(lines[:start]) + replacement + "".join(lines[end:])
    at = next((number for number, level, name in headings if level == 2), len(lines))
    prefix = "".join(lines[:at])
    suffix = "".join(lines[at:])
    if prefix and not prefix.endswith("\n"):
        prefix += newline
    insertion = newline + "## where things stand" + newline + newline + content
    insertion += newline + newline if suffix else (newline if final_newline else "")
    return prefix + insertion + suffix


def atomic_write(path: Path, text: str) -> None:
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    descriptor, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def record(root: Path, project: Project, today: date, state: Optional[str],
           next_step: Optional[str], waiting: list[str], links: list[str],
           status: Optional[str], tracked_only: bool, not_waiting: Optional[list[str]] = None) -> str:
    if not project.main_note:
        raise ValueError(f"{project.name}: no main note")
    path = safe_path(root, project.main_note)
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"cannot record invalid UTF-8 note: {project.main_note}")
    if not tracked_only:
        values = [value for value in (state, next_step) if value is not None] + waiting + links + (not_waiting or [])
        if any("\n" in value or "\r" in value for value in values):
            raise ValueError("record fields must be single lines")
        if any(not value.strip() for value in values):
            raise ValueError("record fields must not be blank")
        if any(not re.fullmatch(r"[^:]+:\s*\S.*", value) for value in waiting):
            raise ValueError("--waiting must be Person: what")
        lines = saved_section(text).splitlines()
        for key, value in (("state", state), ("next", next_step)):
            if value is None:
                continue
            matches = [index for index, line in enumerate(lines) if re.match(r"^\s*(?:[-+*]\s+)?"
                       + key + r":", line, re.IGNORECASE)]
            if matches:
                lines[matches[0]] = f"{key}: {value}"
                lines = [line for index, line in enumerate(lines) if index not in matches[1:]]
            else:
                lines.append(f"{key}: {value}")
        for person in not_waiting or []:
            names = [match[1].strip() for line in lines
                     if (match := re.match(r"^\s*(?:[-+*]\s+)?waiting on\s+([^:]+):", line, re.IGNORECASE))]
            if person.strip().casefold() not in {name.casefold() for name in names}:
                raise ValueError(f"not waiting on {person!r}; recorded names: {', '.join(names) or '(none)'}. "
                                 "Type `vault.py record NAME --not-waiting \"RECORDED NAME\"`.")
            lines = [line for line in lines if not waiting_for(line, person)]
        for item in waiting:
            person, value = item.split(":", 1)
            matches = [index for index, line in enumerate(lines) if waiting_for(line, person)]
            entry = f"waiting on {person.strip()}: {value.strip()}"
            if matches:
                lines[matches[0]] = entry
                lines = [line for index, line in enumerate(lines) if index not in matches[1:]]
            else:
                lines.append(entry)
        for link in links:
            target = safe_path(root, link)
            if not target.is_file() and not target.suffix:
                target = target.with_suffix(".md")
            if not target.is_file():
                raise ValueError(f"linked note not found: {link}")
            entry = "- " + wikilink(target.relative_to(root).as_posix())
            if entry not in lines:
                lines.append(entry)
        if lines:
            text = update_state(text, "\n".join(lines))
        if status:
            text = update_field(text, "status", status)
    text = update_field(text, "tracked", str(today))
    atomic_write(path, text)
    return saved_section(text)


def waiting_for(line: str, person: str) -> bool:
    match = re.match(r"^\s*(?:[-+*]\s+)?waiting on\s+([^:]+):", line, re.IGNORECASE)
    return bool(match and match[1].strip().casefold() == person.strip().casefold())


def saved_section(text: str) -> str:
    lines = text.splitlines()
    start: Optional[int] = None
    for number, line in visible_lines(text):
        heading = HEADING.match(line)
        if not heading or len(heading[1]) > 2:
            continue
        if start is not None:
            return "\n".join(lines[start:number - 1]).strip("\r\n")
        if len(heading[1]) == 2 and heading[2].casefold() == "where things stand":
            start = number
    return "\n".join(lines[start:]).strip("\r\n") if start is not None else ""


def search_notes(notes: list[Note], projects: list[Project], words: str) -> list[SearchResult]:
    tokens = re.findall(r"[^\W_]+", words, re.UNICODE)
    if not tokens:
        return []
    query = " OR ".join('"' + token.replace('"', '""') + '"' for token in tokens)
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE VIRTUAL TABLE notes USING fts5(title, headings, body, tokenize='porter unicode61')")
        connection.executemany("INSERT INTO notes(rowid, title, headings, body) VALUES (?, ?, ?, ?)",
                               ((index + 1, note.title + " " + Path(note.path).stem, note.headings, note.body)
                                for index, note in enumerate(notes)))
        rows = connection.execute(
            "SELECT rowid, snippet(notes, -1, '', '', ' … ', 24) FROM notes WHERE notes MATCH ? "
            "ORDER BY bm25(notes, 10.0, 5.0, 1.0), rowid LIMIT 10", (query,),
        ).fetchall()
        results: list[SearchResult] = []
        for row in rows:
            note = notes[row[0] - 1]
            project = project_for_note(projects, note.path)
            results.append(SearchResult(note.path, note.touched, project.name if project else None,
                                        " ".join(row[1].split())))
        return results
    finally:
        connection.close()


def synced_changes(root: Path, today: date, machines: Optional[str]) -> SyncState:
    branch = git(root, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    reference: Optional[str] = None
    for candidate in (f"refs/remotes/origin/{branch}", "refs/remotes/origin/HEAD"):
        if git(root, "rev-parse", "--verify", candidate).returncode == 0:
            reference = candidate
            break
    requested = list(dict.fromkeys(value.strip() for value in machines.split(",") if value.strip())) if machines is not None else None
    if not reference:
        return SyncState(None, [SyncedChange(name, None) for name in requested or []])
    found: dict[str, str] = {}
    for line in git_text(root, "log", reference, "--format=%aI%x09%s").splitlines():
        authored, subject = line.split("\t", 1)
        authored = authored.replace("Z", "+00:00")
        match = re.fullmatch(r"sync: (.+?) - .+", subject)
        authored_date = parse_date(authored)
        if not match or not authored_date or authored_date > today:
            continue
        machine = match.group(1)
        if requested is None and authored_date < today - timedelta(days=59):
            continue
        if machine not in found or datetime.fromisoformat(authored) > datetime.fromisoformat(found[machine]):
            found[machine] = authored
    names = requested if requested is not None else sorted(found)
    return SyncState(reference, [SyncedChange(name, found.get(name)) for name in names])


def wikilink(path: str, label: Optional[str] = None) -> str:
    target = path[:-3] if path.endswith(".md") else path
    return "[[" + target + ("|" + label if label else "") + "]]"


def summary_lines(project: Project, owner: str = "") -> list[str]:
    status = project.status if project.status != "unset" else f"unset (raw: {project.raw_status or 'missing'})"
    lines = [
        f"### {project.name}",
        f"- status: {status}" + ("; no main note" if not project.main_note else ""),
        f"- left: {project.left.total} (next {project.left.next}, blocked {project.left.blocked}, later {project.left.later})",
        f"- done in 14 days: {project.done}; unfiled: {project.unfiled}",
        f"- last touched: {project.last_touched or ''}; last tracked: {project.last_tracked or ''}".rstrip(),
    ]
    if project.worked_since_tracked:
        lines.append("- worked on since last tracked")
    lines.extend("- needs attention: " + attention_text(reason, owner) for reason in project.attention)
    if project.sessions:
        lines.extend(["#### Sessions", *(session_line(row) for row in project.sessions)])
    return lines


def render_project(project: Project, owner: str = "") -> str:
    lines = summary_lines(project, owner)
    state = "\n".join(re.sub(r"(?i)waiting on\s+[^:]+:", "waiting on " + owner_label(owner) + ":", line, count=1)
                      if waiting_for(line, owner or "vault owner") else line
                      for line in project.where_things_stand.splitlines())
    lines.extend(["", "## Where things stand", state or "Not recorded.", "", "## Tasks"])
    for bucket in (*BUCKETS, "unfiled"):
        lines.append(f"### {bucket}")
        lines.extend(f"- {task.text} ({task.path}:{task.line})" for task in project.tasks
                     if not task.completed and task.bucket == bucket)
    lines.extend(["", "## Waiting on " + owner_label(owner)])
    lines.extend(f"- {item.text} ({item.path})" for item in project.waiting
                 if item.person.casefold() == (owner or "vault owner").casefold())
    lines.extend(["", "## Waiting on others"])
    lines.extend(f"- {item.person}: {item.text} ({item.path})" for item in project.waiting
                 if item.person.casefold() != (owner or "vault owner").casefold())
    lines.extend(["", "## Recent notes"])
    lines.extend(f"- {note.touched or 'undated'}: {note.path}" for note in project.recent_notes)
    lines.extend(["", f"Open: {project.main_note or project.path}"])
    return "\n".join(lines)


def private_prose(text: str) -> str:
    months = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
              r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
    protected = re.compile(
        r"(\[\[[^\r\n]+?\]\]|\[[^\r\n]*?\]\([^\r\n]*?\)|(?:https?|obsidian)://[^\s<>]+|"
        r"\b\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\b|"
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+" + months + r"(?:,?\s+\d{4})?\b|"
        r"\b" + months + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b)",
        re.IGNORECASE,
    )
    number = r"[-+]?\d+(?:[,.]\d+)*"
    currency = (r"(?:[$€£¥₵₹₦]|(?<![A-Za-z])(?:USD|EUR|GBP|GHS|CAD|AUD|JPY|CNY|INR|CHF|NGN)"
                r"(?![A-Za-z])|(?:cedis?|dollars?|euros?|pounds?)\b)")
    monetary = re.compile(
        currency + r"\s*" + number + r"|" + number + r"\s*" + currency + r"|"
        + number + r"\s*/\s*(?:mo(?:nth)?|yr|year|week|day|hour|hr)\b",
        re.IGNORECASE,
    )
    financial = re.compile(
        r"\b(?:banks?|pay(?:ments?|ing|roll)?|paid|salar(?:y|ies)|savings?|standing orders?|"
        r"rents?|loans?|invoices?|budgets?|fees?|money|costs?|prices?|income|expenses?|refunds?)\b",
        re.IGNORECASE,
    )
    bare = re.compile(r"(?<![\w#./-])" + number + r"(?![\w./-])")
    lines: list[str] = []
    for line in text.splitlines(keepends=True):
        parts = protected.split(line)
        about_money = financial.search("".join(parts[::2])) is not None
        for index in range(0, len(parts), 2):
            parts[index] = monetary.sub(
                lambda match: re.sub(number, "[amount]", match.group()), parts[index],
            )
            if about_money:
                parts[index] = bare.sub("[amount]", parts[index])
        lines.append("".join(parts))
    return "".join(lines)


def generated_path(path: str) -> bool:
    return path == "NOW.md" or path.startswith("Journal/Digests/")


def changed_tasks(before: str, after: str, today: date) -> tuple[int, int]:
    old_tasks = note_from("", before, today).tasks
    new_tasks = note_from("", after, today).tasks
    old_open = Counter(task.text for task in old_tasks if not task.completed)
    new_open = Counter(task.text for task in new_tasks if not task.completed)
    old_done = Counter(task.text for task in old_tasks if task.completed)
    new_done = Counter(task.text for task in new_tasks if task.completed)
    return sum((new_open - old_open).values()), sum((new_done - old_done).values())


def digest_baseline(root: Path, today: date, existing: str) -> str:
    saved = re.search(r"^Since: (commit [0-9a-f]+|time [^\s]+)$", existing, re.MULTILINE)
    if saved:
        return saved.group(1)
    history = git_text(root, "log", "--format=%H", "--diff-filter=A", "--", "Journal/Digests")
    for commit in history.splitlines():
        paths = git_text(root, "diff-tree", "--root", "--no-commit-id", "--name-only",
                         "--diff-filter=A", "-r", "-z", commit).split("\0")
        if any(path.startswith("Journal/Digests/") and path.endswith(".md") and
               (parse_date(Path(path).stem) or date.max) < today for path in paths):
            return "commit " + commit
    now = datetime.now(timezone.utc)
    end = now if now.date() == today else datetime.combine(today, time.max, timezone.utc)
    return "time " + (end - timedelta(hours=24)).isoformat()


def blob(root: Path, revision: str, path: str) -> Optional[str]:
    result = git(root, "show", f"{revision}:{path}")
    if result.returncode:
        return None
    return result.stdout


def note_body(text: str) -> str:
    lines = text.splitlines(keepends=True)
    return "".join(lines[frontmatter_end(lines):]).strip()


def frontmatter_only(before: Optional[str], after: Optional[str]) -> bool:
    return before is not None and after is not None and note_body(before) == note_body(after)


def activity_body(text: str) -> str:
    lines = note_body(text).splitlines()
    omitted: set[int] = set()
    start: Optional[int] = None
    for number, line in visible_lines("\n".join(lines)):
        heading = HEADING.match(line)
        if not heading or len(heading[1]) > 2:
            continue
        if start is not None:
            omitted.update(range(start, number - 1))
            start = None
        if len(heading[1]) == 2 and heading[2].strip().casefold() == "where things stand":
            start = number - 1
    if start is not None:
        omitted.update(range(start, len(lines)))
    return "\n".join(line for index, line in enumerate(lines) if index not in omitted and line.strip())


def accumulate_change(changes: dict[str, Change], path: str, before: Optional[str],
                      after: Optional[str], today: date) -> None:
    change = changes.setdefault(path, Change(path, "changed" if before is not None else "added"))
    change.metadata_only = change.metadata_only and frontmatter_only(before, after)
    if not (before is None and Path(path).name == "index.md"):
        change.update_activity = change.update_activity or activity_body(before or "") != activity_body(after or "")
    opened, finished = changed_tasks(before or "", after or "", today)
    change.opened += opened
    change.finished += finished
    if after is None:
        change.kind = "deleted"


def digest_changes(root: Path, today: date, baseline: str, existing: str) -> list[Change]:
    changes: dict[str, Change] = {}
    kind, value = baseline.split(" ", 1)
    if kind == "commit":
        commits = git_text(root, "rev-list", "--reverse", "--first-parent", value + "..HEAD").splitlines()
    else:
        commits = git_text(root, "rev-list", "--reverse", "--first-parent", "--since=" + value, "HEAD").splitlines()
    for commit in commits:
        parents = git_text(root, "rev-list", "--parents", "-n", "1", commit).split()
        parent = parents[1] if len(parents) > 1 else ""
        paths = git_text(root, "diff-tree", "--root", "--no-commit-id", "--name-only",
                         "--no-renames", "-r", "-z", commit).split("\0")
        for path in paths:
            if not path.endswith(".md") or generated_path(path):
                continue
            before = blob(root, parent, path) if parent else None
            after = blob(root, commit, path)
            accumulate_change(changes, path, before, after, today)
    paths = set(git_text(root, "diff", "--name-only", "-z", "HEAD").split("\0"))
    paths.update(git_text(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0"))
    for path in sorted(paths):
        if not path.endswith(".md") or generated_path(path):
            continue
        target = safe_path(root, path)
        before = blob(root, "HEAD", path)
        after = read_note(target) if target.is_file() else None
        accumulate_change(changes, path, before, after, today)
    pattern = r"^- \[\[(.+?)\]\]: (added|changed|deleted); tasks opened (\d+), finished (\d+)$"
    for match in re.finditer(pattern, existing, re.MULTILINE):
        path = match.group(1) + ".md"
        previous = Change(path, match.group(2), int(match.group(3)), int(match.group(4)), False, True)
        if path in changes:
            changes[path].opened = max(changes[path].opened, previous.opened)
            changes[path].finished = max(changes[path].finished, previous.finished)
        else:
            changes[path] = previous
    return sorted(changes.values(), key=lambda change: change.path)


def eligible_note(note: Note, projects: list[Project]) -> bool:
    path = Path(note.path)
    if "Archive" in path.parts or path.parts[:2] == ("Resources", "Templates"):
        return False
    if any(part.startswith(".") for part in path.parts):
        return False
    project = project_for_note(projects, note.path)
    return project is None or project.status not in ("paused", "done")


def overdue_tasks(notes: list[Note], projects: list[Project], today: date) -> Overdue:
    tasks = [task for note in notes if eligible_note(note, projects) for task in note.tasks if not task.completed]
    overdue = [task for task in tasks if task.due and task.due < today]
    cutoff = today - timedelta(days=120)
    recent = sorted([task for task in overdue if task.due and task.due >= cutoff],
                    key=lambda task: (task.due or date.min, task.path, -task.line), reverse=True)
    older = Counter(task.path for task in overdue if task.due and task.due < cutoff)
    priority = sorted([task for task in tasks if task.path.startswith("Inbox/") and
                       task.high_priority and task.due is None], key=lambda task: (task.path, -task.line),
                      reverse=True)[:10]
    return Overdue(len(overdue), recent, [OverdueNote(path, count) for path, count in sorted(older.items())], priority)


def overdue_lines(overdue: Overdue) -> list[str]:
    lines = ["## Overdue", f"- {overdue.total} overdue tasks"]
    lines.extend(f"- {task.due}: {task.text} ({wikilink(task.path)})" for task in overdue.recent)
    if overdue.older:
        lines.extend(["", "### Older than 120 days"])
        lines.extend(f"- {wikilink(item.path)}: {item.count} overdue" for item in overdue.older)
    if overdue.priority_inbox:
        lines.extend(["", "### High-priority inbox tasks without a due date"])
        lines.extend(f"- {task.text} ({wikilink(task.path)})" for task in overdue.priority_inbox)
    return lines


def state_line(project: Project, key: str) -> str:
    match = re.search(r"^" + re.escape(key) + r":\s*(.*)$", project.where_things_stand, re.MULTILINE)
    return match.group(1) if match else ""


def project_updates(root: Path, projects: list[Project], notes: list[Note], today: date, owner: str) -> list[Update]:
    since = datetime.combine(today - timedelta(days=6), time.min, timezone.utc).isoformat()
    changes = digest_changes(root, today, "time " + since, "") if git(root, "rev-parse", "--verify", "HEAD").returncode == 0 else []
    by_path = {note.path: note for note in notes}
    updates: list[Update] = []
    for project in projects:
        entries = [change for change in changes if change.update_activity and project_for_note(projects, change.path) is project
                   and (change.path not in by_path or by_path[change.path].metadata.note_type != "sessions")]
        sessions = [row for row in project.sessions if today - timedelta(days=6) <= row.timestamp.date() <= today]
        if not entries and not sessions:
            continue
        paths = sorted((entry.path for entry in entries), key=lambda path: (
            by_path[path].touched or date.min if path in by_path else date.min, path,
        ), reverse=True)[:3]
        updates.append(Update(
            project.name, project.main_note, state_line(project, "state"),
            sum(entry.opened for entry in entries), sum(entry.finished for entry in entries),
            [item for item in project.waiting if item.person.casefold() not in
             ("unassigned", (owner or "vault owner").casefold())], paths, sessions,
        ))
    return updates


def note_link(path: str, label: str = "") -> str:
    return wikilink(path, label or Path(path).stem)


def short_links(text: str) -> str:
    return re.sub(r"\[\[([^]|]+)(?:\|([^]]+))?\]\]",
                  lambda match: match[0] if match[2] or "/" not in match[1]
                  else "[[" + match[1] + "|" + Path(match[1]).name + "]]", text)


def visible_length(text: str) -> int:
    text = re.sub(r"\[\[([^]|]+)(?:\|([^]]+))?\]\]", lambda match: match[2] or match[1], text)
    text = re.sub(r"\[([^]]*)\]\([^)]*\)", lambda match: match[1], text)
    return len(text)


def clip_item(text: str, limit: int = 160) -> str:
    text = short_links(private_prose(text))
    links: list[str] = []

    def protect(match: re.Match[str]) -> str:
        links.append(match[0])
        return f"\0{len(links) - 1}\0"

    def restore(value: str) -> str:
        return re.sub(r"\0(\d+)\0", lambda match: links[int(match[1])], value)

    protected = re.sub(r"\[\[.*?\]\]|\[[^]]*\]\((?:[^()]|\([^()]*\))*\)|https?://\S+", protect, text)
    tokens = protected.split()
    if visible_length(restore(" ".join(tokens))) <= limit:
        return restore(" ".join(tokens))
    kept: list[str] = []
    for token in tokens:
        if visible_length(restore(" ".join([*kept, token]))) + 2 > limit:
            break
        kept.append(token)
    return restore(" ".join(kept)) + (" …" if kept else "…")


def compact_item(text: str, source: str = "", prefix: str = "- ") -> str:
    suffix = " (" + note_link(source) + ")" if source else ""
    return prefix + clip_item(text, max(1, 160 - len(prefix) - visible_length(suffix))) + suffix


def task_prose(task: Task, keep_due: bool = False) -> str:
    text = re.sub(r"[⏫🔼🔽⏬🔺]", "", task.text)
    if not keep_due:
        text = re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def compact_inbox(notes: list[Note], today: date, overdue: Overdue) -> list[str]:
    current_month = today.year * 12 + today.month
    priority = {(task.path, task.line) for task in overdue.priority_inbox}
    lines = [compact_item(task_prose(task), task.path) for task in overdue.priority_inbox]
    older: list[str] = []
    for note in sorted(notes, key=lambda note: note.path):
        month = re.fullmatch(r"Inbox/(\d{4})-(0[1-9]|1[0-2])\.md", note.path)
        if not month:
            continue
        month_number = int(month.group(1)) * 12 + int(month.group(2))
        opened = [task for task in note.tasks if not task.completed
                  and not (task.due and task.due < today) and (task.path, task.line) not in priority]
        if not opened or month_number > current_month:
            continue
        if month_number < current_month - 2:
            older.append(f"{note_link(note.path)} ({len(opened)})")
        else:
            lines.extend(compact_item(task_prose(task, keep_due=True), task.path) for task in opened)
    if older:
        lines.append("- older months: " + " · ".join(older))
    return lines


def statements_due(notes: list[Note], today: date) -> list[str]:
    by_path = {note.path: note.body for note in notes}
    setting = re.search(r"^statementsStart:\s*(\d{4}-\d{2})\s*$", by_path.get("Config.md", ""), re.MULTILINE)
    if not setting:
        return []
    month = date.fromisoformat(setting[1] + "-01")
    due: list[str] = []
    while month < today.replace(day=1):
        text = by_path.get(f"Areas/Finance-Plans/{month:%Y-%m}.md", "")
        lines = text.splitlines()
        frontmatter = "\n".join(lines[1:frontmatter_end(lines) - 1]) if frontmatter_end(lines) else ""
        if not re.search(r"^statements:\s*reconciled\s*$", frontmatter, re.MULTILINE):
            due.append(f"- {month:%B} statements due ({month.year})")
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return due


def now_lines(projects: list[Project], notes: list[Note], today: date, owner: str,
              updates: list[Update], sync: SyncState, stamp: str, moved: set[str]) -> list[str]:
    lines = ["# Now", "", f"Generated: {stamp}", f"As of: {today}"]

    def section(title: str, items: list[str]) -> None:
        if items:
            lines.extend(["", "## " + title, *items])

    waiting = group_waiting([item for project in projects if project.status != "done" for item in project.waiting
                             if item.person.strip() and item.person.casefold() != "unassigned"], owner)
    section("Waiting on " + (owner or "vault owner"), [
        compact_item(item.text, item.path) for item in waiting
        if item.person.casefold() == (owner or "vault owner").casefold()
    ])
    overdue = overdue_tasks(notes, projects, today)
    overdue_items = [compact_item(f"{task.due}: {task_prose(task)}", task.path) for task in overdue.recent]
    if overdue.older:
        overdue_items.append(f"- older than 120 days: {sum(item.count for item in overdue.older)} total; " + " · ".join(
            f"{note_link(item.path)} ({item.count})" for item in overdue.older))
    section("Overdue", overdue_items)
    def reasons(project: Project) -> list[str]:
        return [reason.split("; oldest due ", 1)[0].replace("untouched for", "quiet for") for reason in project.attention
                if not re.match(r"^\d+ waiting on |^oldest due ", reason)]

    entries: list[str] = []
    updates_by_name = {update.project: update for update in updates}
    shown = [project for project in projects if project.status == "active"
             or (project.status == "paused" and project.name in moved)]
    for project in sorted(shown, key=lambda project: (not bool(reasons(project)), project.name.casefold())):
        link = note_link(project.main_note or project.path, project.name)
        if project.status == "paused":
            entries.append(compact_item(link + ": paused; changed since last digest"))
            continue
        attention = reasons(project)
        entries.append(compact_item(link + (": " + ", ".join(attention) if attention else "")))
        entries.append(compact_item("next: " + (state_line(project, "next") or "not recorded"), prefix="  - "))
        update = updates_by_name.get(project.name)
        counts = [f"{label} {count}" for label, count in
                  (("left", project.left.next + project.left.blocked + project.left.later),
                   ("blocked", project.left.blocked), ("done in 14 days", project.done),
                   ("opened", update.opened if update else 0)) if count]
        counts.append(f"last touched {project.last_touched or 'unknown'}")
        entries.append(compact_item("; ".join(counts), prefix="  - "))
    section("Projects", entries)
    others: list[str] = []
    for person in dict.fromkeys(item.person for item in waiting
                                if item.person.casefold() != (owner or "vault owner").casefold()):
        others.append("### " + person)
        others.extend(compact_item(item.text, item.path) for item in waiting if item.person == person)
    section("Waiting on others", others)
    for status in ("paused", "done"):
        links = [note_link(project.main_note or project.path, project.name) for project in projects
                 if project.status == status and not (status == "paused" and project.name in moved)]
        section(status.capitalize(), [" · ".join(links)] if links else [])
    section("Inbox", compact_inbox(notes, today, overdue) + statements_due(notes, today))
    sync_lines = [compact_item(f"{machine.machine}: {machine.authored or ('none found' if sync.reference else 'not checked')}")
                  for machine in sync.machines]
    previous = previous_nightly_result(today)
    if previous:
        sync_lines.append(compact_item(previous))
    section("Sync", sync_lines)
    return lines


def previous_nightly_result(today: date) -> str:
    state = Path(os.environ.get("VAULT_NIGHTLY_STATE_DIR") or
                 Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "vault-nightly")
    previous = str(today - timedelta(days=1))
    path = state / "results"
    if not path.is_file():
        return ""
    for line in reversed(read_note(path).splitlines()):
        fields = line.split("\t", 2)
        if fields[0][:10] != previous:
            continue
        if len(fields) != 3 or not fields[1].isdigit():
            return "previous night: result not checked"
        return f"previous night ({previous}): {fields[2]} (exit {fields[1]}; {fields[0]})"
    return ""


def nightly(root: Path, projects: list[Project], notes: list[Note], today: date,
            owner: str, machines: Optional[str]) -> tuple[Path, Path]:
    if git(root, "rev-parse", "--verify", "HEAD").returncode:
        raise ValueError("nightly requires a git repository with a commit")
    now_path = safe_path(root, "NOW.md")
    digest_path = safe_path(root, f"Journal/Digests/{today}.md")
    existing = read_note(digest_path) if digest_path.exists() else ""
    baseline = digest_baseline(root, today, existing)
    changes = digest_changes(root, today, baseline, existing)
    sync = synced_changes(root, today, machines)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    moved = {project.name for change in changes if change.update_activity
             for project in [project_for_note(projects, change.path)] if project}
    lines = now_lines(projects, notes, today, owner, project_updates(root, projects, notes, today, owner), sync, stamp, moved)
    digest = [f"# Digest for {today}", "", f"Generated: {stamp}", f"Since: {baseline}"]
    grouped: dict[str, list[Change]] = {}
    for change in changes:
        if change.metadata_only:
            continue
        project = project_for_note(projects, change.path)
        grouped.setdefault(project.name if project else "Other notes", []).append(change)
    for name, entries in sorted(grouped.items()):
        digest.extend(["", "## " + name])
        digest.extend(f"- {wikilink(change.path)}: {change.kind}; tasks opened {change.opened}, finished {change.finished}"
                      for change in entries)
    if not changes:
        digest.extend(["", "- no note changes"])
    metadata_count = sum(change.metadata_only for change in changes)
    if metadata_count:
        digest.extend(["", f"- frontmatter-only changes: {metadata_count} notes"])
    digest_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(now_path, private_prose("\n".join(lines)) + "\n")
    atomic_write(digest_path, private_prose("\n".join(digest)) + "\n")
    return now_path, digest_path


def render_json(value: object) -> str:
    return json.dumps(value, default=str, ensure_ascii=False, indent=2)


def path_project(projects: list[Project], value: str) -> Optional[Project]:
    path = Path(os.path.abspath(Path(value).expanduser()))
    for candidate in (path, *path.parents):
        matches = [project for project in projects
                    if project_key(candidate.name) in {project_key(name) for name in (project.name, *project.aliases)}]
        if len(matches) == 1:
            return matches[0]
        if matches:
            return None
    return None


def path_area(projects: list[Project], value: str) -> Optional[str]:
    project = path_project(projects, value)
    return project.area if project else None


class VaultParser(argparse.ArgumentParser):
    def format_help(self) -> str:
        formatter = self._get_formatter()
        formatter.add_text(self.description)
        for group in self._action_groups:
            if group is self._optionals:
                continue
            formatter.start_section(group.title)
            formatter.add_arguments(group._group_actions)
            formatter.end_section()
        formatter.add_text(self.epilog)
        formatter.add_usage(self.usage, self._actions, self._mutually_exclusive_groups)
        formatter.start_section("options")
        formatter.add_arguments(self._optionals._group_actions)
        formatter.end_section()
        return formatter.format_help()

    def error(self, message: str) -> None:
        super().error(message + f"\nType `{self.prog} --help` for options and examples.")


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--vault", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--today", type=date.fromisoformat, default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--owner", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    result = VaultParser(
        prog="vault.py", parents=[common], formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Read your vault's projects and notes, and record where work stands.",
        epilog="""Examples:
  vault.py
  vault.py project "Moon Garden"
  vault.py search irrigation schedule
  vault.py record "Moon Garden" --state "Beds planted" --next "Check soil"
  vault.py session watering --project "Moon Garden" --state open --what "Test timer"

Set OBSIDIAN_VAULT_PATH to your vault folder. No command means status.
Use vault.py COMMAND --help for that command's options.""")
    commands = result.add_subparsers(dest="command", title="Questions", metavar="COMMAND")
    questions = {
        "status": "What is left, done, waiting, or overdue across my projects?",
        "project": "Where does one project stand, or which projects exist?",
        "find": "Which ten notes best answer these words? (also: search)",
        "record": "What should this project's saved state and next step say?",
        "nightly": "What goes in NOW.md and today's digest? Writes both.",
        "session": "What am I working on, waiting for, shelving, or finishing?",
        "open": "What unfinished work should I see before starting more?",
    }
    result.set_defaults(command="status", json=False)
    for name, question in questions.items():
        command = commands.add_parser(name, parents=[common], help=question, description=question,
                                      aliases=["search"] if name == "find" else [])
        if name in ("status", "project", "find", "open"):
            command.add_argument("--json", action="store_true", help="print structured data instead of text")
        if name in ("project", "record"):
            command.add_argument("name", nargs="?" if name == "project" else None,
                                 help="project name or alias; omit to list projects" if name == "project"
                                 else "project name, or note path with --tracked-only")
        if name == "find":
            command.add_argument("words", nargs="+", help="words to search for in note titles, headings, and text")
        if name == "record":
            command.add_argument("--state", help="replace current state; omitted fields stay as saved")
            command.add_argument("--next", dest="next_step", help="replace next step; omit to keep it")
            command.add_argument("--waiting", action="append", default=[], help="'Person: what'; add or replace that person's entry")
            command.add_argument("--not-waiting", action="append", default=[], help="remove this person's waiting entry; repeat for each person")
            command.add_argument("--link", action="append", default=[], help="add an existing vault note link; previous links stay")
            command.add_argument("--status", choices=("active", "paused", "done"), help="change the project's status")
            command.add_argument("--tracked-only", action="store_true", help="only update the owning project's tracked date")
        if name == "session":
            command.add_argument("id", help="stable session ID; reuse it to update or close this work")
            command.add_argument("--project", dest="project_name", required=True, help="project name or alias")
            command.add_argument("--state", choices=("open", "waiting", "parked", "done"), required=True,
                                 help="open work, await a decision, shelve it, or finish it")
            command.add_argument("--what", required=True, help="one-line description of the work")
            command.add_argument("--decision", help="decision needed; omit to keep it; required for new waiting sessions")
            command.add_argument("--ref", help="where to resume; omit to keep it; required for new waiting sessions")
            command.add_argument("--override", action="store_true", default=None, help="record that you started despite unfinished work; omit to keep it")
        if name == "open":
            selection = command.add_mutually_exclusive_group()
            selection.add_argument("--project", dest="project_name", help="show everything unfinished in this project, even if paused")
            selection.add_argument("--area", help="show only this area, such as work or personal")
            selection.add_argument("--path", help="infer area from a project folder or its ancestors")
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    root = Path(getattr(args, "vault", os.environ.get("OBSIDIAN_VAULT_PATH", "~/dev/Obsidian"))).expanduser().resolve()
    today = getattr(args, "today", date.today())
    try:
        if not root.is_dir():
            raise ValueError("vault directory does not exist")
        notes = [note_from(path.relative_to(root).as_posix(), read_note(path, warn=True), today)
                 for path in note_paths(root)]
        configured_owner = next((note.metadata.owner for note in notes if note.path == "Config.md"), "")
        owner = getattr(args, "owner", None) or os.environ.get("VAULT_OWNER") or configured_owner
        projects = discover(root, notes, today, owner)
        if args.command != "session":
            attach_sessions(projects, load_sessions(root, notes), today, owner)
        if args.command == "status":
            projects.sort(key=lambda project: (
                ("active", "paused", "unset", "done").index(project.status), project.name.casefold(),
            ))
            if args.json:
                print(render_json(asdict(Status(projects, overdue_tasks(notes, projects, today)))))
            else:
                waiting = group_waiting([item for project in projects for item in project.waiting
                                         if item.person.casefold() == (owner or "vault owner").casefold()], owner)
                print("## Waiting on " + owner_label(owner))
                for item in waiting:
                    print(f"- {item.text} ({item.path})")
                if not waiting:
                    print("- nothing waiting on you")
                print()
                for project in projects:
                    print("\n".join(summary_lines(project, owner)))
                    for person in dict.fromkeys(item.person for item in project.waiting):
                        count = sum(item.person == person for item in project.waiting)
                        label = owner_label(owner) if person.casefold() == (owner or "vault owner").casefold() else person
                        print(f"- waiting on {label}: {count} item(s)")
                    print()
                print("\n".join(overdue_lines(overdue_tasks(notes, projects, today))))
        elif args.command == "project":
            if args.name:
                project = resolve_project(projects, args.name)
                print(render_json(asdict(project)) if args.json else render_project(project, owner))
            else:
                print(render_json([asdict(project) for project in projects]) if args.json else
                      "\n".join(f"{project.name}: {project.status} ({project.main_note or project.path})" for project in projects))
        elif args.command in ("find", "search"):
            results = search_notes(notes, projects, " ".join(args.words))
            if args.json:
                print(render_json([asdict(item) for item in results]))
            else:
                for item in results:
                    print(f"{item.path}\n  {item.date or 'undated'} | {item.project or 'no project'}\n  {item.line}")
        elif args.command == "session":
            project = resolve_project(projects, args.project_name)
            row = set_session(root, notes, project, args.id, args.state, args.what, args.decision, args.ref, args.override)
            print(f"ok: recorded session {row.id} in {row.path}")
        elif args.command == "open":
            sessions_directory(root, notes, required=True)
            area = args.area
            selected = None
            if args.project_name:
                selected = resolve_project(projects, args.project_name)
            elif args.path:
                area = path_area(projects, args.path)
                if area is None and not args.json:
                    print("Path did not match a project; use --area work, personal, or freelance for the new work.")
            items = open_items(projects, area, selected)
            print(render_json(asdict(items)) if args.json else render_open(items, owner))
        elif args.command == "record":
            if args.tracked_only:
                if args.state or args.next_step or args.waiting or args.not_waiting or args.link or args.status:
                    raise ValueError("--tracked-only cannot be combined with record fields")
                target = safe_path(root, args.name)
                if not target.is_file():
                    raise ValueError("note not found")
                project = project_for_note(projects, target.relative_to(root).as_posix())
                if project is None:
                    raise ValueError("note belongs to no project")
            else:
                project = resolve_project(projects, args.name)
            section = record(root, project, today, args.state, args.next_step, args.waiting, args.link, args.status,
                             args.tracked_only, args.not_waiting)
            print(f"ok: tracked {project.name} on {today}")
            print("\n## where things stand\n\n" + (section or "(not recorded)"))
        else:
            paths = nightly(root, projects, notes, today, owner, os.environ.get("VAULT_MACHINES"))
            for path in paths:
                print(f"ok: wrote {path.relative_to(root)}")
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"error: {error}\nType `vault.py {args.command} --help` for options.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
