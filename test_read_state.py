import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from read_state import ReadStateClient, ReadStateMonitor, RequestError, find_executable, receipt


SERVER = '''
import json, sys
sys.stdin.reconfigure(encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8')
for line in sys.stdin:
    req = json.loads(line)
    with open(sys.argv[1], 'a', encoding='utf8') as log:
        log.write(json.dumps(req, ensure_ascii=False)+'\\n')
    if 'id' not in req: continue
    method = req['method']
    if method == 'initialize':
        result = {}
    elif method == 'thread/read':
        result = {'readState': {'revision':'中文-r1', 'firstUnread':{'type':'threadStart'}}}
    elif req['params']['expectedRevision'] != '中文-r1':
        print(json.dumps({'id':req['id'], 'error':{'code':-32600,'message':'readStateConflict'}}),flush=True)
        continue
    else:
        result = {'readState': {'revision':'r2','firstUnread':None}}
    print(json.dumps({'method':'notification','params':{}}),flush=True)
    print(json.dumps({'id':req['id'],'result':result},ensure_ascii=False),flush=True)
'''


class ReadStateTest(unittest.TestCase):
    def test_real_stdio_utf8_reads_conflict_and_explicit_write(self):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp)/"requests.jsonl"
            client = ReadStateClient(temp, [sys.executable, "-u", "-c", SERVER, str(log)])
            try:
                value = client.read("会话")
                self.assertEqual(value, {"revision": "中文-r1", "unread": True})
                with self.assertRaises(RequestError):
                    client.mark_read("会话", "old")
                self.assertFalse(client.mark_read("会话", value["revision"])["unread"])
            finally:
                client.close()
            calls = [json.loads(line) for line in log.read_text(encoding="utf8").splitlines()]
            writes = [r for r in calls if r["method"] == "thread/readState/update"]
            self.assertEqual(len(writes), 2)
            self.assertEqual(writes[0]["params"]["expectedRevision"], "old")
            self.assertEqual(writes[1]["params"]["operation"], {"type":"read"})
            self.assertIsNotNone(client.process.poll())

    def test_missing_receipt_is_unknown(self):
        self.assertIsNone(receipt({}))
        self.assertIsNone(receipt({"readState": None}))
        self.assertIsNone(receipt({"readState": {"firstUnread": None}}))

    def test_timeout_stops_owned_process(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(OSError):
                ReadStateClient(temp, [sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.1)

    def test_macos_bundle_discovery_and_explicit_override(self):
        target = Path("/Applications/ChatGPT.app/Contents/Resources/codex")
        with patch("read_state.sys.platform", "darwin"), patch.dict(os.environ, {}, clear=True), \
                patch.object(Path, "home", return_value=Path("/Users/test")), \
                patch.object(Path, "is_dir", return_value=False), \
                patch.object(Path, "is_file", lambda p: p == target), patch("read_state.os.access", return_value=True):
            self.assertEqual(find_executable(), str(target))
        with patch.dict(os.environ, {"BEACON_CODEX_PATH":"missing"}), patch.object(Path,"is_file",return_value=False):
            with self.assertRaises(OSError): find_executable()

    def test_monitor_conflict_never_retries_write_and_refreshes(self):
        class Fake:
            def __init__(self, home):
                self.writes = []
                self.closed = threading.Event()
            def read(self, sid): return {"revision":"new", "unread":True}
            def mark_read(self, sid, revision):
                self.writes.append((sid, revision))
                raise RequestError("conflict")
            def close(self): self.closed.set()
        fake = Fake(None)
        monitor = ReadStateMonitor("unused", lambda _: fake)
        try:
            monitor.track(["hidden", "visible"])
            first = monitor.events.get(timeout=3)
            self.assertEqual(first[:2], ("receipt", "hidden"))
            monitor.mark_read("hidden", "old")
            found_error = False
            for _ in range(6):
                kind, sid, value = monitor.events.get(timeout=4)
                if kind == "error": found_error = True
                if found_error and kind == "receipt": break
            self.assertTrue(found_error)
            self.assertEqual(fake.writes, [("hidden", "old")])
        finally:
            monitor.close()
            monitor.thread.join(3)
        self.assertFalse(monitor.thread.is_alive())
        self.assertTrue(fake.closed.is_set())


if __name__ == "__main__":
    unittest.main()
