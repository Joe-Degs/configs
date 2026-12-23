"""Watcher regressions using a trimmed, anonymized session.inbox.list recording."""

import unittest

from opencode import changes, event_marks, settle_inbox


NOTICE = {
    "id": "msg_result", "type": "synthetic", "delivery": "steer",
    "payload": {
        "text": '<background-result kind="shell" state="completed"></background-result>',
        "metadata": {"source": "shell", "state": "completed", "exit": 0},
    },
}


class WatchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.snap = {
            "info": {"time": {}}, "active": True, "inbox": [NOTICE],
            "forms": [], "permissions": [], "jobs": [], "idle": None, "assistant": None,
        }

    def test_only_user_messages_settle(self) -> None:
        for delivery in ("queue", "steer"):
            with self.subTest(delivery=delivery):
                user = {"type": "user", "id": "msg_user", "delivery": delivery,
                        "payload": {"text": NOTICE["payload"]["text"]}}
                self.snap["inbox"] = [NOTICE, user]
                first = settle_inbox({}, event_marks(self.snap))
                self.assertEqual(changes({}, first), [])
                second = settle_inbox(first, event_marks(self.snap))
                self.assertEqual(changes(first, second), ["inbox"])
                self.assertEqual(second["inbox"], ["msg_user"])
                self.snap["inbox"] = [NOTICE]
                self.assertEqual(settle_inbox(second, event_marks(self.snap)), {})

    def test_decisions_and_stops_do_not_wait(self) -> None:
        self.snap.update(forms=[{"id": "q"}], permissions=[{"id": "p"}])
        self.assertEqual(event_marks(self.snap), {"forms": ["q"], "permissions": ["p"]})
        self.snap.update(active=False, forms=[], permissions=[])
        for outcome in ("succeeded", "failed", "interrupted"):
            with self.subTest(outcome=outcome):
                self.snap["idle"] = {"id": "idle", "outcome": outcome}
                self.assertEqual(changes({}, event_marks(self.snap)), ["stopped"])

    def test_success_is_quiet_while_other_work_runs(self) -> None:
        self.snap.update(active=False, jobs=[
            {"id": "a", "status": "running"}, {"id": "b", "status": "completed"},
        ])
        self.assertEqual(event_marks(self.snap), {})
        self.snap["jobs"][1]["status"] = "error"
        self.assertEqual(event_marks(self.snap), {"jobs": [["b", "error"]]})
