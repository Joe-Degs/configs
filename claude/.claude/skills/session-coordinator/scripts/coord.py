from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from typing import Iterator

import opencode as oc

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "obsidian-vault/scripts"))


HELP = """Coordinate workers on this project.

  coord status [WORKER ...]   Show workers and what needs attention.
  coord watch [WORKER ...]    Wait for changes. Print one line per changed worker and exit.
  coord quiet [WORKER ...]    Show user, worker and load signals. Add --wait to wake once.
  coord read WORKER           Print only the last completed handback.
  coord recent WORKER         Show recent messages and activity.
  coord send WORKER "text"    Queue a new assignment.
  coord steer WORKER "text"   Correct the current assignment.
  coord check [WORKER ...]    Check outstanding receipts without resending.

Worker names are case-insensitive. Omit names for the whole roster.
Type coord help --all for project selection and plumbing."""
DETAILS = """
  coord --project NAME status    Select a vault project outside its checkout.
  coord watch design api         Watch just these two workers.
  coord quiet --wait --skip PANE Wait for quiet, excluding the coordinator pane.
  coord quiet --help             Show backoff, reset and session options.

Put a table starting with Label | Session under ## Workers in the project's
main note (index.md, otherwise project-overview.md).
Without --project, use the local roster or the only roster in the vault.
Set OPENCODE_BIN for another launcher. Check receipts on the sending machine.
Exit 0: delivered or nothing pending. Exit 2: queued or steering. Exit 1: error.

In session-coordinator/scripts:
  status.sh --backend opencode --cwd DIR
  watch.sh --backend opencode --session ID --once
  send.sh --backend opencode ID --check RECEIPT"""


def workers_heading(match: re.Match[str]) -> bool:
    return match[1] == "##" and match[2].casefold() == "workers"


def roster(text: str) -> dict[str, str]:
    from vault import HEADING, visible_lines

    workers: dict[str, str] = {}
    seen = inside = header = False
    for _, line in visible_lines(text):
        match = HEADING.match(line)
        if match and len(match[1]) <= 2:
            inside = workers_heading(match)
            if inside and seen:
                raise ValueError("duplicate Workers heading")
            seen = seen or inside
            continue
        if not inside or not line.strip().startswith("|"):
            continue
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if not header:
            if [s.casefold() for s in cells[:2]] != ["label", "session"]:
                raise ValueError("Workers table must start with Label and Session")
            header = True
            continue
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        if len(cells) < 2 or not cells[0] or not re.fullmatch(r"ses_[\w-]+", cells[1]):
            raise ValueError("invalid worker label or session in Workers table")
        label, session = cells[:2]
        if label.casefold() in map(str.casefold, workers) or session in workers.values():
            raise ValueError(f"duplicate worker label or session: {label}")
        workers[label] = session
    if not workers:
        raise ValueError("expected a Label | Session table with active workers under ## Workers in the main note")
    return workers


def project_roster(root: Path, name: str | None) -> dict[str, str]:
    from project_cli import project_index
    from vault import HEADING, path_project, resolve_project, visible_lines

    projects, notes = project_index(root)
    current = (resolve_project(projects, name, exact_only=True) if name is not None
               else path_project(projects, os.getcwd()))
    candidates = {}
    for project in projects:
        if not project.main_note:
            continue
        text = notes.get(project.main_note, "")
        if any(workers_heading(match) for _, line in visible_lines(text) if (match := HEADING.match(line))):
            candidates[project.path] = text
    if current and current.path in candidates:
        target = candidates[current.path]
    elif name is None and len(candidates) == 1:
        target = next(iter(candidates.values()))
    else:
        location = f"for {current.name}" if current else "here"
        message = f"No worker roster {location}."
        if not candidates:
            raise ValueError(f"{message} Add a Label | Session table under ## Workers in the project's "
                             "main note (index.md, otherwise project-overview.md).")
        choices = [p for p in projects if p.path in candidates]
        if len(choices) == 1:
            choice = choices[0]
            example = min([choice.name, *choice.aliases], key=len)
            raise ValueError(f"{message} Run from the project folder or add --project {shlex.quote(example)}.")
        names = ", ".join(p.name for p in choices)
        raise ValueError(f"{message} Use coord --project NAME. Choose from: {names}.")
    return roster(target)


def select(workers: dict[str, str], names: list[str]) -> dict[str, str]:
    labels = {label.casefold(): label for label in workers}
    selected = {}
    for name in names:
        label = labels.get(name.casefold())
        if not label:
            raise ValueError(f"unknown worker {name!r}; choose from {', '.join(workers)}")
        selected[label] = workers[label]
    return selected or workers


def assistants(api: oc.API, session: str) -> Iterator[dict]:
    return oc.rows(api, "session.message.list", sessionID=session, type="assistant",
                   limit=20, order="desc")


def project_workers(project: str | None, names: list[str]) -> dict[str, str]:
    from project_cli import vault_root

    return select(project_roster(vault_root(), project), names)


def handback(messages: Iterator[dict]) -> str:
    for message in messages:
        if (message.get("type") == "assistant" and message.get("finish") == "stop"
                and message.get("time", {}).get("completed") is not None):
            text = oc.text_of(message)
            if text.strip():
                return text
    raise ValueError("no completed handback")


def recent(api: oc.API, session: str) -> None:
    rows = api.data("session.message.list", sessionID=session, order="desc", limit=12)
    for row in reversed(rows):
        kind = row["type"]
        if kind == "user":
            text = row.get("text")
        elif kind == "assistant":
            text = oc.text_of(row) or row.get("finish") or "in progress"
        elif kind == "idle":
            text = row.get("outcome")
        else:
            continue
        print(f"{kind}: {oc.compact(text)[:240]}")


def status_line(label: str, snap: dict) -> str:
    queued = sum(item["type"] == "user" for item in snap["inbox"])
    running = sum(job["status"] == "running" for job in snap["jobs"])
    parts = [label, oc.state_of(snap), f"queued: {queued}", f"jobs: {running}"]
    parts.extend(oc.compact(form["title"]) for form in snap["forms"])
    parts.extend(oc.compact(item["action"]) for item in snap["permissions"])
    return "  ".join(parts)


def watch_line(label: str, snap: dict, reasons: list[str]) -> str:
    line = f"{label}  {', '.join(reasons)}"
    if "stopped" in reasons:
        state = oc.state_of(snap)
        if state in ("failed", "interrupted"):
            return f"{line} ({state})"
        message = snap["assistant"] or {}
        if message.get("finish") == "stop":
            text = oc.text_of(message).strip()
            if text:
                line += ": " + oc.compact(text.splitlines()[0])[:120]
    return line


def state_dir() -> Path:
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    if not root.is_absolute():
        raise ValueError("XDG_STATE_HOME must be absolute")
    return root / "session-coordinator"


def receipt_dir(executable: str, session: str) -> Path:
    launcher = os.path.abspath(shutil.which(executable) or executable)
    key = hashlib.sha256(f"{launcher}\0{session}".encode()).hexdigest()
    return state_dir() / "receipts" / key


def launcher() -> str | None:
    return (os.environ.get("OPENCODE_BIN") or shutil.which("opencode")
            or shutil.which(str(Path.home() / ".opencode/bin/opencode")))


def check_receipts(api: oc.API, label: str, session: str, paths: list[Path]) -> int:
    status = 0
    for path in paths:
        item = json.loads(path.read_text())
        try:
            result = oc.delivery(api, session, item["id"], item["mode"])
        except oc.APIError as exc:
            print(f"{label}  delivery unconfirmed, do not resend: {exc}", file=sys.stderr)
            status = 1
            continue
        print(f"{label}  {result}")
        if result == "landed":
            path.unlink(missing_ok=True)
        elif not status:
            status = 2
    return status


def send(api: oc.API, label: str, session: str, message: str, mode: str) -> int:
    directory = receipt_dir(api.executable, session)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt = oc.submit(api, session, message, mode)
    path = directory / (hashlib.sha256(receipt.encode()).hexdigest() + ".json")
    try:
        oc.save_state(path, {"id": receipt, "mode": mode})
    except OSError as exc:
        raise oc.APIError(f"accepted receipt {receipt} but could not save it; do not resend: {exc}") from exc
    return check_receipts(api, label, session, [path])


def run(api: oc.API, workers: dict[str, str], command: str, message: str) -> int:
    if command == "status":
        active = api.data("session.active")
        for label, session in workers.items():
            print(status_line(label, oc.snapshot(api, session, active)))
    elif command == "watch":
        labels = {session: label for label, session in workers.items()}
        return oc.watch_sessions(api, sorted(labels),
                                 render=lambda sid, snap, reasons: watch_line(labels[sid], snap, reasons))
    elif command == "check":
        results = []
        for label, session in workers.items():
            paths = sorted(receipt_dir(api.executable, session).glob("*.json"))
            if paths:
                results.append(check_receipts(api, label, session, paths))
        if not results:
            print("No outstanding receipts.")
        return 1 if 1 in results else max(results, default=0)
    else:
        label, session = next(iter(workers.items()))
        if command == "read":
            text = handback(assistants(api, session))
            print(text, end="" if text.endswith("\n") else "\n")
        elif command == "recent":
            recent(api, session)
        else:
            return send(api, label, session, message, "steer" if command == "steer" else "queue")
    return 0


def main(args: list[str]) -> int:
    import quiet

    if not args or args[0] in ("help", "--help", "-h"):
        print(HELP)
        if "--all" in args:
            print(DETAILS)
        return 0
    parser = argparse.ArgumentParser(prog="coord")
    parser.add_argument("--project")
    commands = parser.add_subparsers(dest="command", required=True)
    quiet_parser = commands.add_parser("quiet")
    quiet_parser.add_argument("--wait", action="store_true", help="wait for one quiet interval")
    quiet.add_options(quiet_parser)
    for name in ("status", "watch", "check", "read", "recent", "send", "steer"):
        child = commands.add_parser(name)
        child.add_argument("workers", nargs="*" if name in ("status", "watch", "check") else 1)
        if name in ("send", "steer"):
            child.add_argument("message")
    options = parser.parse_args(args)
    try:
        if options.command == "quiet":
            return quiet.run(options)
        workers = project_workers(options.project, options.workers)
        executable = launcher() or "opencode"
        return run(oc.API(executable), workers, options.command, getattr(options, "message", ""))
    except (oc.APIError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"coord: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
