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
            history = sessions.select([main,*hidden,*finished,expired],history=True,now=100000)
            self.assertEqual(len(history),10)
            self.assertEqual(history[-1]["state"],"长时间未更新")
            self.assertEqual(expired["state"],"等待批准")
