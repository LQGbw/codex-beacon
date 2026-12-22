import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from session_list import SessionList

class SessionListTest(unittest.TestCase):
    def test_sources_identity_and_recent_completed_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            folder = home / "sessions/2026/12/22"
            folder.mkdir(parents=True)
            def row(source, age=0, state="已完成"):
                sid = str(uuid4())
                path = folder / f"rollout-{sid}.jsonl"
                path.write_text(json.dumps(dict(type="session_meta",
                    payload=dict(id=sid, source=source)))+"\n",encoding="utf8")
                return dict(id=sid,transcript=str(path),updated=100000-age,
                            state=state,questions=[])
            main = row("vscode")
            hidden = [row("exec"),row(dict(subagent=dict(other="guardian")))]
            finished = [row("vscode",i+1) for i in range(8)]
            expired = row("vscode",90000,"等待批准")
            sessions = SessionList(home)
            selected = sessions.select([main,main.copy(),*hidden,*finished,expired],now=100000)
            self.assertEqual(len(selected),5)
            self.assertEqual(selected[0]["id"],main["id"])
            self.assertEqual(expired["state"],"等待批准")

    def test_read_finished_hidden_but_running_and_questions_remain(self):
        sessions = SessionList(Path("unused"))
        rows = [dict(id=str(i), updated=100000, state=state, questions=questions)
                for i, (state, questions) in enumerate([
                    ("已完成", []), ("思考中", []), ("已完成", ["请确认"]), ("等待批准", [])])]
        receipts = {r["id"]: {"revision": "r1", "unread": False} for r in rows}
        result = sessions.select(rows, now=100000, receipts=receipts)
        self.assertEqual({r["id"] for r in result}, {"1", "2", "3"})
        # New unread activity restores the previously hidden row.
        receipts["0"] = {"revision": "r2", "unread": True}
        self.assertEqual(len(sessions.select(rows, now=100000, receipts=receipts)), 4)

    def test_unknown_receipts_do_not_hide_and_unread_does_not_expand_limits(self):
        sessions = SessionList(Path("unused"))
        rows = [dict(id=str(i), updated=100000-i, state="已完成", questions=[]) for i in range(9)]
        rows.append(dict(id="old", updated=1, state="已完成", questions=[]))
        for receipts in ({}, {r["id"]: {"unread": True, "revision": "r"} for r in rows}):
            result = sessions.select(rows, now=100000, receipts=receipts)
            self.assertEqual(len(result), 5)
            self.assertNotIn("old", {r["id"] for r in result})
