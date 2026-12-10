import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from activity import Activity, merge


class ActivityTest(unittest.TestCase):
    def test_live_index_and_incremental_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            sid = str(uuid4())
            path = home / "sessions" / "2026/01/01" / f"rollout-test-{sid}.jsonl"
            path.parent.mkdir(parents=True)
            def event(kind):
                return json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(),
                                   "type":"event_msg", "payload":{"type":kind}}) + "\n"
            meta = {"type":"session_meta", "payload":{"id":sid, "cwd":temp}}
            path.write_text(json.dumps(meta)+"\n"+event("task_started"), encoding="utf8")
            os.utime(path, (1,1))
            db = sqlite3.connect(home / "state_5.sqlite")
            db.execute("CREATE TABLE threads(updated_at, rollout_path, archived)")
            db.execute("INSERT INTO threads VALUES(strftime('%s','now')+0,?,0)", (str(path),))
            db.commit()
            db.close()
            activity = Activity(home)
            row, = activity.recent()
            self.assertEqual(row["state"], "思考中")
            completion = event("task_complete")
            with path.open("a",encoding="utf8") as stream:
                stream.write(completion[:-1])
            self.assertEqual(activity.recent()[0]["state"], "思考中")
            with path.open("a",encoding="utf8") as stream:
                stream.write("\n")
            self.assertEqual(activity.recent()[0]["state"], "已完成")
            pending = {**row, "updated":row["updated"]+1, "state":"等待批准"}
            tool = {**row, "updated":row["updated"]+2, "state":"使用工具"}
            self.assertEqual(merge([pending],[tool])[0]["state"], "等待批准")
