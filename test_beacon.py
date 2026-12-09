import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import uuid

import beacon
from questions import Inbox


class BeaconTests(unittest.TestCase):
    def test_merge_install(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(beacon, "HOME", Path(temp)):
            path = Path(temp) / "hooks.json"
            original = {"hooks": {"Stop": [{"hooks": [{"command": "existing"}]}]}}
            path.write_text(json.dumps(original))
            beacon.install()
            first = path.read_bytes()
            beacon.install()
            self.assertEqual(first, path.read_bytes())
            self.assertEqual(json.loads(first)["hooks"]["Stop"][0], original["hooks"]["Stop"][0])
            self.assertEqual(len(list(path.parent.glob("*.backup-*"))), 1)

    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(beacon, "DATA", Path(temp)):
            sid = str(uuid.uuid4())
            for name in ("UserPromptSubmit", "PermissionRequest", "PostToolUse", "Stop"):
                beacon.record(dict(session_id=sid, hook_event_name=name, cwd="demo"))
                with closing(beacon.database()) as db:
                    rows = db.execute("SELECT * FROM sessions").fetchall()
                    self.assertEqual([r["state"] for r in rows], [beacon.EVENTS[name]])

    def test_questions(self):
        items = {}
        def apply(p):
            Inbox.apply({"type": "response_item", "payload": p}, items)
        apply(dict(type="function_call",name="request_user_input_async",call_id="a",
                   arguments=json.dumps({"questions":[{"title":"A"},{"title":"B"}]})))
        reply=json.dumps([{"questionItemId":json.dumps(["request_user_input_async","a",1])}])
        apply(dict(type="message",role="user",content=[{"text":"<send_user_message_question_reply>"+reply+"</send_user_message_question_reply>"}]))
        self.assertEqual(list(items.values()), ["A"])
        apply(dict(type="message",role="user",content=[{"text":"next task"}]))
        self.assertFalse(items)


if __name__ == "__main__":
    unittest.main()
