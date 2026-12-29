#!/usr/bin/env python3
"""OpenCode adapter for the coordinator's status, watch and send commands."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Iterator


PREFIX = "Coordinator guidance (authorized by the user): "


class APIError(RuntimeError):
    pass


class API:
    def __init__(self, executable):
        self.executable = executable

    def call(self, operation, *, body=None, **params):
        argv = [self.executable, "api", operation]
        for key, value in params.items():
            argv += ["--param", f"{key}={value}"]
        if body is not None:
            argv += ["--data", json.dumps(body)]
        try:
            result = subprocess.run(
                argv, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise APIError(f"{operation}: {type(exc).__name__}") from exc
        # Don't echo command arguments or raw server errors: they can contain prompts.
        if result.returncode:
            raise APIError(f"{operation}: CLI exited {result.returncode}")
        try:
            response = json.loads(result.stdout)
        except ValueError as exc:
            raise APIError(f"{operation}: expected JSON") from exc
        if not isinstance(response, dict) or "data" not in response:
            raise APIError(f"{operation}: unexpected API response")
        return response

    def data(self, operation, **params):
        return self.call(operation, **params)["data"]


def within(directory, prefix):
    """Match a directory boundary, not sibling names with the same prefix."""
    directory = Path(directory).expanduser().absolute()
    prefix = Path(prefix).expanduser().absolute()
    return directory == prefix or prefix in directory.parents


def rows(api: API, operation: str, **params: str | int) -> Iterator[dict]:
    visited = set()
    while True:
        page = api.call(operation, **params)
        yield from page["data"]
        cursor = (page.get("cursor") or {}).get("next")
        if not cursor:
            return
        if cursor in visited:
            raise APIError(f"{operation}: repeated pagination cursor")
        visited.add(cursor)
        params.pop("order", None)
        params["cursor"] = cursor


def discover(api, cwd):
    for info in rows(api, "session.list", archived="false"):
        if within(info["location"]["directory"], cwd):
            yield info


def latest(api, session_id, kind):
    rows = api.data(
        "session.message.list", sessionID=session_id,
        type=kind, order="desc", limit=1,
    )
    return rows[0] if rows else None


def text_of(message):
    if not message:
        return ""
    return "\n".join(
        part["text"] for part in message.get("content", [])
        if part.get("type") == "text"
    )


def snapshot(api, session_id, active):
    info = api.data("session.get", sessionID=session_id)
    return {
        "info": info,
        "active": session_id in active,
        "inbox": api.data("session.inbox.list", sessionID=session_id),
        "permissions": api.data("session.permission.list", sessionID=session_id),
        "forms": api.data("session.form.list", sessionID=session_id),
        "jobs": api.data("experimental.job.list", sessionID=session_id, descendants="true"),
        "assistant": latest(api, session_id, "assistant"),
        "idle": latest(api, session_id, "idle"),
    }


def state_of(snap):
    if snap["info"]["time"].get("archived"):
        return "archived"
    if snap["permissions"]:
        return "approval-needed"
    if snap["forms"]:
        return "question"
    if snap["active"]:
        return "running"
    outcome = (snap["idle"] or {}).get("outcome", snap["info"].get("outcome"))
    if outcome in ("failed", "interrupted"):
        return outcome
    if any(job["status"] == "running" for job in snap["jobs"]):
        return "background-wait"
    return "inactive"


def compact(value):
    return " ".join(str(value).split())


def describe(snap):
    info = snap["info"]
    print(f'{info["id"]}  {state_of(snap)}  queued: {len(snap["inbox"])}  '
          f'{compact(info.get("title", "(untitled)"))}')
    print(f'    {info["location"]["directory"]}')
    print(f'    last execution: {info.get("outcome", "unknown")}; '
          f'background jobs: {len(snap["jobs"])}')
    assistant = snap["assistant"]
    if assistant:
        print(f'    message {assistant["id"]}: {compact(text_of(assistant))[:240]}')
    for form in snap["forms"]:
        print(f'    question {form["id"]}: {compact(form["title"])}')
    for permission in snap["permissions"]:
        print(f'    approval {permission["id"]}: {compact(permission["action"])}')


def status(api, args):
    active = api.data("session.active")
    if args.session:
        for session_id in dict.fromkeys(args.session):
            describe(snapshot(api, session_id, active))
        return 0
    print("Discovery only; use --session <id> for inbox, questions and background work.")
    found = False
    for info in discover(api, args.cwd):
        found = True
        state = "running" if info["id"] in active else "inactive"
        print(f'{info["id"]}  {state}  {compact(info.get("title", "(untitled)"))}')
        print(f'    {info["location"]["directory"]}  '
              f'parent: {info.get("parentID", "-")}  '
              f'last execution: {info.get("outcome", "unknown")}')
    if not found:
        print("No unarchived sessions found in this directory tree.")
    return 0


def event_marks(snap):
    """Comparable signals, never task-success verdicts or active command output."""
    info = snap["info"]
    if info["time"].get("archived"):
        return {"archived": info["time"]["archived"]}
    marks = {}
    for name in ("permissions", "forms"):
        if snap[name]:
            marks[name] = sorted(item["id"] for item in snap[name])
    inbox = sorted(item["id"] for item in snap["inbox"] if item["type"] == "user")
    if inbox:
        marks["inbox"] = inbox
    if snap["active"]:
        return marks
    idle = snap["idle"] or {}
    outcome = idle.get("outcome", info.get("outcome"))
    if outcome in ("failed", "interrupted"):
        marks["stopped"] = [idle.get("id"), outcome, info["time"].get("idle")]
    else:
        assistant = snap["assistant"] or {}
        running = any(job["status"] == "running" for job in snap["jobs"])
        # A final question can require attention even with another job running.
        question = (
            assistant.get("finish") == "stop" and "?" in text_of(assistant)
        )
        if question or not running:
            marks["stopped"] = [
                idle.get("id"), outcome, info["time"].get("idle"),
                assistant.get("id") if assistant.get("finish") == "stop" else None,
                "possible question" if question else "inactive; inspect handback",
            ]
    failed_jobs = sorted(
        [job["id"], job["status"]] for job in snap["jobs"]
        if job["status"] in ("error", "cancelled")
    )
    if failed_jobs:
        marks["jobs"] = failed_jobs
    return marks


def changes(previous, current):
    # Clearing a queue or starting a run needs no coordinator wakeup.
    return [
        key for key, value in current.items()
        if not key.startswith("_") and previous.get(key) != value
    ]


def settle_inbox(previous, marks):
    pending = marks.pop("inbox", None)
    if not pending:
        return marks
    marks["_inbox"] = pending
    waiting = [item for item in pending if item in previous.get("_inbox", [])]
    if waiting:
        marks["inbox"] = waiting
    return marks


def save_state(path, seen):
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(seen, stream)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def watch(api, args):
    return watch_sessions(api, sorted(set(args.session) - set(args.skip)), state=args.state,
                          check=args.check, once=args.once, interval=args.interval)


@contextmanager
def watch_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("a watcher already owns this state file") from exc
        yield


def watch_sessions(api, sessions, *, state=None, check=False, once=True, interval=10, render=None):
    if not sessions:
        raise ValueError("watch needs at least one selected --session after --skip")
    executable = shutil.which(api.executable) or api.executable
    identity = [os.path.abspath(executable), sessions]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20]
    root = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
    path = Path(state).expanduser() if state else (
        root / "session-coordinator" / f"opencode-{key}.json"
    )
    with watch_lock(path):
        saved = json.loads(path.read_text()) if path.exists() else {}
        if saved and saved.get("identity") != identity:
            raise ValueError("state file belongs to another launcher or worker set")
        seen = saved.get("seen", {})
        while True:
            active = api.data("session.active")
            observations = {}
            events = []
            for session_id in sessions:
                snap = snapshot(api, session_id, active)
                marks = settle_inbox(seen.get(session_id, {}), event_marks(snap))
                observations[session_id] = marks
                reasons = changes(seen.get(session_id, {}), marks)
                if reasons and render:
                    events.append(render(session_id, snap, reasons))
                    continue
                for reason in reasons:
                    info = snap["info"]
                    events.append(
                        f'{session_id}  {compact(info.get("title", "(untitled)"))}: '
                        f'{reason} changed ({state_of(snap)}); inspect completed evidence'
                    )
            # A failed survey does not consume any cursor.
            save_state(path, {"identity": identity, "seen": observations})
            for event in events:
                print(event, flush=True)
            seen = observations
            if check or (once and events):
                return 0
            time.sleep(interval)


def delivery(api, session_id, message_id, mode=None):
    inbox = api.data("session.inbox.list", sessionID=session_id)
    for item in inbox:
        if item["id"] == message_id:
            return "steering" if (mode or item.get("delivery")) == "steer" else "queued"
    message = api.data(
        "session.message.get", sessionID=session_id, messageID=message_id,
    )
    if message.get("id") == message_id and message.get("type") == "user":
        return "landed"
    raise APIError("delivery unconfirmed: no matching user message")


def submit(api, target: str, message: str, mode: str) -> str:
    if not message or not message.strip():
        raise ValueError("send needs a nonempty message")
    info = api.data("session.get", sessionID=target)
    if info["time"].get("archived"):
        raise ValueError("target is archived; select the current owner")
    try:
        item = api.data("session.prompt", sessionID=target,
                        body={"text": PREFIX + message, "delivery": mode})
    except APIError as exc:
        raise APIError(
            f"{exc}; admission unknown, inspect the inbox before resending"
        ) from exc
    return item["id"]


def send(api, args):
    if args.check:
        if args.message is not None or args.delivery:
            raise ValueError("--check takes a receipt ID, not a new message or --steer/--queue")
        receipt = args.check
    else:
        receipt = submit(api, args.target, args.message, args.delivery or "queue")
        print(f"accepted  {args.target}  receipt {receipt}", flush=True)
    # An accepted API request is not proof the worker has received it.
    try:
        result = delivery(api, args.target, receipt, None if args.check else args.delivery or "queue")
    except APIError as exc:
        raise APIError(
            f"delivery unconfirmed for {receipt}; check this receipt, do not resend: {exc}"
        ) from exc
    print(f"{result}  {args.target}  receipt {receipt}{WAITING.get(result, '')}")
    return 0 if result == "landed" else 2


WAITING = {
    "steering": "  (joins the current run at the worker's next step)",
    "queued": "  (starts after the worker finishes its current turn)",
}


def positive(value):
    result = float(value)
    if not 0 < result < float("inf"):
        raise argparse.ArgumentTypeError("must be a positive finite number")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "watch", "send"):
        child = commands.add_parser(command)
        child.add_argument(
            "--opencode", default=os.environ.get("OPENCODE_BIN", "opencode"),
            help="executable or profile launcher (one path, not a shell command)",
        )
        if command == "send":
            child.add_argument("target", help="exact OpenCode session ID")
            child.add_argument("message", nargs="?")
            mode = child.add_mutually_exclusive_group()
            mode.add_argument(
                "--steer", dest="delivery", action="store_const", const="steer",
                help="add to the work the worker is doing now, at its next step",
            )
            mode.add_argument(
                "--queue", dest="delivery", action="store_const", const="queue",
                help="separate task to start after the current turn (default)",
            )
            child.add_argument("--check", metavar="MESSAGE_ID", help="check an existing receipt only")
        else:
            child.add_argument("--session", action="append", required=command == "watch")
            if command == "status":
                child.add_argument("--cwd", default=os.getcwd(), help="discovery directory tree")
            else:
                child.add_argument("--skip", action="append", default=[])
                child.add_argument("--once", action="store_true", help="exit on first changed survey")
                child.add_argument("--check", action="store_true", help="one survey, then exit")
                child.add_argument("--interval", type=positive, default=10)
                child.add_argument("--state", help="persistent cursor file; one watcher per file")
    args = parser.parse_args(argv)
    try:
        return {"status": status, "watch": watch, "send": send}[args.command](
            API(args.opencode), args,
        )
    except (APIError, ValueError, OSError) as exc:
        print(f"opencode coordinator: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
