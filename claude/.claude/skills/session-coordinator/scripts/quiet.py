#!/usr/bin/env python3
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import opencode as oc
from coord import launcher, project_workers, receipt_dir, state_dir


WRAPPERS = ("<command-", "<local-command-", "<task-notification", "<background-result",
            "<system-reminder", "<bash-input", "<bash-stdout", "<bash-stderr")


@dataclass(frozen=True, order=True)
class Activity:
    timestamp: float = 0
    source: str = ""

    def describe(self) -> str:
        if not self.timestamp:
            return "no recent message"
        stamp = datetime.fromtimestamp(self.timestamp, timezone.utc)
        return f"{stamp.isoformat(timespec='milliseconds')} {self.source}"


def real_user(row: dict) -> bool:
    if (row.get("type") != "user" or row.get("isMeta") or row.get("isCompactSummary")
            or row.get("isVisibleInTranscriptOnly")):
        return False
    content = row.get("message", {}).get("content", row.get("text", ""))
    if isinstance(content, list):
        if any(part["type"] == "tool_result" for part in content):
            return False
        text = " ".join(part["text"] for part in content if part["type"] == "text")
        if not text.strip():
            return any(part["type"] in ("image", "document") for part in content)
    else:
        text = content or ""
    text = text.strip()
    return bool(text) and not text.startswith((oc.PREFIX.rstrip(), *WRAPPERS))


def claude_activity(projects: Path, since: float) -> Activity:
    latest = Activity()
    for path in projects.glob("*/*.jsonl"):
        stat = path.stat()
        if stat.st_mtime < since or path.is_symlink():
            continue
        with path.open("rb") as stream:
            stream.seek(max(0, stat.st_size - 4 * 1024 * 1024))
            lines = stream.read().splitlines()
        for line in reversed(lines):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and real_user(row):
                stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if stamp.timestamp() >= since:
                    latest = max(latest, Activity(stamp.timestamp(), path.name))
    return latest


def opencode_activity(api: oc.API, since: float) -> Activity:
    latest = Activity()
    for info in oc.rows(api, "session.list"):
        if info["time"]["updated"] / 1000 < max(since, latest.timestamp):
            continue
        messages = oc.rows(api, "session.message.list", sessionID=info["id"],
                           type="user", order="desc", limit=20)
        for row in messages:
            stamp = row["time"]["created"] / 1000
            if stamp < max(since, latest.timestamp):
                break
            if real_user(row):
                latest = Activity(stamp, info["id"])
                break
    return latest


def working_panes(skip: list[str]) -> list[str]:
    executable = os.environ.get("HERDR") or shutil.which("herdr")
    if not executable:
        executable = shutil.which(str(Path.home() / ".local/bin/herdr"))
    if not executable:
        return []
    result = subprocess.run([executable, "agent", "list"], stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=30, check=True)
    return [agent["pane_id"] for agent in json.loads(result.stdout)["result"]["agents"]
            if agent["agent_status"] == "working" and agent["pane_id"] not in skip]


def worker_reason(snap: dict, receipts: Path, reviewed: float) -> tuple[str, float]:
    times = snap["info"]["time"]
    completed = (snap["assistant"] or {}).get("time", {}).get("completed")
    handback = max(completed or 0, times.get("idle") or 0) / 1000
    activity = max(handback, (times.get("busy") or 0) / 1000)
    state = oc.state_of(snap)
    if state != "inactive":
        return state, activity
    if any(item["type"] == "user" for item in snap["inbox"]):
        return "queued", activity
    if any(job["status"] in ("pending", "queued") for job in snap["jobs"]):
        return "pending job", activity
    if any(receipts.glob("*.json")):
        return "unchecked receipt", activity
    if handback > reviewed:
        return "review handback", activity
    return "", activity


def worker_signals(api: oc.API, workers: dict[str, str], reviewed: float) -> tuple[list[str], float]:
    active = api.data("session.active")
    if not workers:
        blocked = [f"{len(active)} active"] if active else []
        if any((state_dir() / "receipts").glob("*/*.json")):
            blocked.append("unchecked receipts")
        return blocked, 0
    blocked = []
    latest = 0.0
    for label, session in workers.items():
        snap = oc.snapshot(api, session, active)
        reason, activity = worker_reason(snap, receipt_dir(api.executable, session), reviewed)
        latest = max(latest, activity)
        if reason:
            blocked.append(f"{label} ({reason})")
    return blocked, latest


@dataclass
class Signals:
    user: Activity
    blocked: list[str]
    worker_activity: float
    load: float
    threshold: float
    panes: list[str]

    def idle(self) -> bool:
        return not self.blocked and self.load < self.threshold and not self.panes

    def show(self, now: float, interval: int) -> None:
        recent = self.user.timestamp > now - interval
        print(f"user: {'active' if recent else 'quiet'}; {self.user.describe()}")
        print("workers: " + (", ".join(self.blocked) or "idle"))
        panes = ", ".join(self.panes) or "none"
        print(f"load: {self.load:.2f} (5 min, need < {self.threshold:g}); working panes: {panes}")
        print(f"interval: {duration_text(interval)}")


def survey(args: argparse.Namespace, api: oc.API | None, workers: dict[str, str],
           reviewed: float) -> Signals:
    since = time.time() - max(86400, args.cap)
    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    user = claude_activity(projects, since)
    blocked, activity = [], 0.0
    if api:
        user = max(user, opencode_activity(api, max(since, user.timestamp)))
        blocked, activity = worker_signals(api, workers, reviewed)
    threshold = args.load_ratio * (os.cpu_count() or 1)
    return Signals(user, blocked, activity, os.getloadavg()[1], threshold, working_panes(args.skip))


@dataclass
class State:
    interval: int = 0
    passes: int = 0
    last_pass: float = 0
    last_activity: float = 0

    def update(self, activity: float, start: int, after: int, cap: int) -> None:
        if activity > self.last_pass:
            self.passes = 0
        self.last_activity = max(activity, self.last_activity)
        doubles = min(max(0, self.passes - after + 1), cap.bit_length())
        self.interval = min(start << doubles, cap)

    def complete(self, now: float) -> None:
        self.passes += 1
        self.last_pass = now


def monitor(args: argparse.Namespace, api: oc.API | None, workers: dict[str, str],
            path: Path) -> int:
    state = State(**json.loads(path.read_text())) if path.exists() and not args.reset else State()
    reviewed = state.last_pass or time.time()
    idle_since = None
    while True:
        signals = survey(args, api, workers, reviewed)
        now = time.time()
        activity = max(signals.user.timestamp, signals.worker_activity)
        previous = asdict(state)
        state.update(activity, args.start, args.after, args.cap)
        if not args.wait:
            signals.show(now, state.interval)
            return 0
        if not signals.idle():
            idle_since = None
        elif idle_since is None or activity > previous["last_activity"]:
            idle_since = time.monotonic()
        if (idle_since is not None and time.monotonic() - idle_since >= state.interval
                and now - state.last_activity >= state.interval):
            state.complete(now)
            oc.save_state(path, asdict(state))
            print(f"quiet for {duration_text(state.interval)}; review idle work")
            return 0
        if previous != asdict(state):
            oc.save_state(path, asdict(state))
        time.sleep(min(180, state.interval))


def duration(value: str) -> int:
    match = re.fullmatch(r"([1-9]\d*)([smh])", value)
    if not match:
        raise argparse.ArgumentTypeError("expected a positive duration such as 30m or 1h")
    return int(match[1]) * {"s": 1, "m": 60, "h": 3600}[match[2]]


def duration_text(seconds: int) -> str:
    for unit, scale in (("h", 3600), ("m", 60)):
        if seconds % scale == 0:
            return f"{seconds // scale}{unit}"
    return f"{seconds}s"


def add_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("workers", nargs="*", help="worker labels from the project roster")
    parser.add_argument("--project", default=argparse.SUPPRESS, help="select a project roster")
    parser.add_argument("--session", action="append", help="exact OpenCode ID instead of a roster")
    parser.add_argument("--skip", default=[], action="append", metavar="PANE")
    parser.add_argument("--start", type=duration, default="1h")
    parser.add_argument("--after", type=int, default=6, help="quiet passes before doubling")
    parser.add_argument("--cap", type=duration, default="24h")
    parser.add_argument("--load-ratio", type=oc.positive, default=0.5)
    parser.add_argument("--reset", action="store_true", help="restart backoff after review or new work")


def run(args: argparse.Namespace) -> int:
    if args.after < 1 or args.cap < args.start:
        raise ValueError("need --after >= 1 and --cap >= --start")
    if args.reset and not args.wait:
        raise ValueError("--reset requires a wait")
    if args.session and (args.project or args.workers):
        raise ValueError("choose either --session or a project roster")
    workers = {sid: sid for sid in args.session or []}
    if not workers and (args.project or args.workers or args.command == "quiet"):
        workers = project_workers(args.project, args.workers)
    executable = launcher()
    if workers and not executable:
        raise ValueError("selected workers require OpenCode")
    api = oc.API(executable) if executable else None
    path = state_dir() / "quiet.json"
    if not args.wait:
        return monitor(args, api, workers, path)
    with oc.watch_lock(path):
        return monitor(args, api, workers, path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Show quiet signals or wait for one quiet interval.")
    parser.add_argument("--project", help="select a project roster instead of all active sessions")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "wait"):
        child = commands.add_parser(name)
        if name == "wait":
            child.add_argument("--once", required=True, action="store_true")
        child.set_defaults(wait=name == "wait")
        add_options(child)
    try:
        return run(parser.parse_args())
    except (oc.APIError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"quiet: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
