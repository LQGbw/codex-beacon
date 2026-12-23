from contextlib import contextmanager
from copy import deepcopy
import http.server
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid

import antigravity as ag
from session_list import SessionList, available_actions

SID = "11111111-1111-4111-8111-111111111111"


def conversation(run="RUN_STATE_RUNNING", **annotations):
    return {"id":SID, "metadata":{}, "annotations":{"title":"中文真实标题", **annotations},
            "state":{"updateTime":"2026-12-22T11:42:45.520712300Z", "runState":run}}


def event(kind, **fields):
    return {"conversationId":SID, "rootConversationId":SID, "hookEventName":kind,
            "cwd":"/Users/test/示例项目", **fields}


ASK = {"id":"question-1", "name":"ask_question", "args":{"questions":[{"question":"选择哪个方案？"}]}}


@contextmanager
def server(callback):
    calls = []
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, dict(self.headers), request))
            status, response = callback(request)
            body = json.dumps(response, ensure_ascii=False).encode("utf8")
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd.server_port, calls
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(2)


class AntigravityTest(unittest.TestCase):
    def test_live_titles_states_and_exclusions(self):
        row = ag.parse_live(conversation())
        self.assertEqual(row["title"], "中文真实标题")
        self.assertEqual(row["state"], "运行中")
        self.assertEqual(row["started"], 0)
        self.assertEqual(ag.parse_live(conversation("RUN_STATE_IDLE"))["state"], "空闲")
        self.assertEqual(ag.parse_live(conversation("RUN_STATE_CANCELLING"))["state"], "运行中")
        self.assertIsNone(ag.parse_live(conversation("UNKNOWN")))
        self.assertIsNone(ag.parse_live(conversation(archived=True)))
        child = conversation()
        child["metadata"]["parentConversationId"] = "parent"
        self.assertIsNone(ag.parse_live(child))
        self.assertIsNone(ag.parse_live({"id":"../../bad"}))

    def test_paginated_loopback_requests_without_proxy_or_persisted_token(self):
        second = conversation("RUN_STATE_IDLE")
        second["id"] = str(uuid.uuid4())
        def pages(request):
            return (200, {"conversations":[second]}) if request.get("pageToken") else (
                200, {"conversations":[conversation()], "nextPageToken":"page2"})
        with tempfile.TemporaryDirectory() as temp, server(pages) as (port, calls):
            home = Path(temp)
            folder = home/"antigravity/daemon"
            folder.mkdir(parents=True)
            (folder/"hub_test.json").write_text(json.dumps({"pid":os.getpid(), "httpPort":port,
                "csrfToken":"fixture-token", "address":"example.com"}), encoding="utf8")
            with patch.dict(os.environ, {"HTTP_PROXY":"http://127.0.0.1:1"}):
                rows = ag.read_live(home)
            self.assertEqual(len(rows), 2)
            self.assertEqual(calls[0][0], "/product.v1.ConversationService/ListConversations")
            self.assertEqual(calls[0][1]["x-antigravity-csrf-token"], "fixture-token")
            self.assertFalse(calls[0][2]["includeArchived"])
            self.assertEqual(calls[1][2]["pageToken"], "page2")
            self.assertNotIn("fixture-token", json.dumps(rows))

    def test_failed_http_does_not_create_idle_or_follow_redirect(self):
        with tempfile.TemporaryDirectory() as temp, server(lambda _: (302, {})) as (port, calls):
            folder = Path(temp)/"antigravity/daemon"
            folder.mkdir(parents=True)
            (folder/"hub_test.json").write_text(json.dumps({"pid":os.getpid(), "httpPort":port,
                "csrfToken":"fixture"}), encoding="utf8")
            self.assertEqual(ag.read_live(Path(temp)), [])
            self.assertEqual(len(calls), 1)

    def test_question_only_its_completion_clears_and_background_stop_is_active(self):
        row = ag.reduce_hook(event("PreToolUse", toolCall=ASK), now=10)
        self.assertEqual(row["state"], "等待你回答")
        row = ag.reduce_hook(event("PostToolUse", toolCall={"id":"other"}), row, now=11)
        self.assertEqual(row["questions"], ["选择哪个方案？"])
        row = ag.reduce_hook(event("Stop", fullyIdle=False), row, now=12)
        self.assertEqual(row["state"], "等待你回答")
        row = ag.reduce_hook(event("PostToolUse", toolCall=ASK), row, now=13)
        self.assertEqual(row["questions"], [])
        row = ag.reduce_hook(event("Stop", fullyIdle=False), row, now=14)
        self.assertEqual(row["state"], "执行子任务")
        row = ag.reduce_hook(event("Stop", fullyIdle=True), row, now=15)
        self.assertEqual(row["state"], "已完成")
        self.assertEqual(ag.reduce_hook(event("PreInvocation"), row, now=16)["started"], 16)

    def test_unknown_child_events_and_error(self):
        self.assertIsNone(ag.reduce_hook(event("PermissionRequest")))
        self.assertIsNone(ag.reduce_hook(event("SessionStart", rootConversationId=str(uuid.uuid4()))))
        row = ag.reduce_hook(event("PreToolUse", toolCall=ASK))
        failed = ag.reduce_hook(event("Stop", error="failed"), row)
        self.assertEqual(failed["state"], "失败")
        self.assertEqual(failed["questions"], [])

    def test_merge_older_idle_and_newer_completion(self):
        live = ag.parse_live(conversation("RUN_STATE_IDLE"))
        hook = ag.reduce_hook(event("PreToolUse", toolCall=ASK), now=live["updated"]+1)
        merged = ag.merge_rows([hook], [live])[0]
        self.assertEqual(merged["questions"], ["选择哪个方案？"])
        self.assertEqual(merged["title"], "中文真实标题")
        live["updated"] += 2
        live["state"] = "运行中"
        self.assertTrue(ag.merge_rows([hook], [live])[0]["questions"])
        live["state"] = "空闲"
        self.assertFalse(ag.merge_rows([hook], [live])[0]["questions"])
        self.assertTrue(hook["questions"])

    def test_source_collision_receipts_and_action_isolation(self):
        now = time.time()
        codex = dict(id=SID, state="已完成", updated=now, questions=[])
        other = ag.parse_live(conversation("RUN_STATE_IDLE"))
        other["updated"] = now
        selection = SessionList(Path("unused"))
        self.assertEqual(len(selection.select([codex,other])), 2)
        result = selection.select([codex,other], receipts={SID:{"unread":False,"revision":"r"}})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["provider"], "antigravity")
        self.assertEqual(available_actions({**other,"unread":True,"state":"等待批准"}), ())
        self.assertEqual(available_actions({**codex,"unread":True}), ("↗", "✉"))

    def test_idle_limit_and_expiry(self):
        now = time.time()
        rows = []
        for i in range(9):
            row = ag.parse_live(conversation("RUN_STATE_IDLE"))
            row.update(id=str(uuid.uuid4()), updated=now-i)
            rows.append(row)
        old = ag.reduce_hook(event("PreToolUse", toolCall=ASK), now=now-90000)
        result = SessionList(Path("unused")).select([*rows,old], now=now)
        self.assertEqual(len(result), 5)
        self.assertNotIn(SID, [r["id"] for r in result])

    def test_installer_preserves_configuration_quotes_and_invalid_json(self):
        with tempfile.TemporaryDirectory(prefix="Beacon 安装 ") as temp:
            config = Path(temp)/"hooks.json"
            config.write_text('{"other":{"enabled":false}}',encoding="utf8")
            script = Path(temp)/"a 'quoted' folder/beacon.py"
            with patch("antigravity.sys.platform", "darwin"):
                self.assertTrue(ag.install_hook(script, config))
                self.assertFalse(ag.install_hook(script, config))
            saved = json.loads(config.read_text(encoding="utf8"))
            self.assertFalse(saved["other"]["enabled"])
            command = saved[ag.HOOK_NAME]["PreToolUse"][0]["hooks"][0]["command"]
            self.assertEqual(shlex.split(command), [sys.executable,str(script),"antigravity-hook"])
            self.assertEqual(len(list(Path(temp).glob("*.beacon-backup-*"))),1)
            config.write_text("invalid",encoding="utf8")
            with self.assertRaises(ValueError): ag.install_hook(script,config)
            self.assertEqual(config.read_text(),"invalid")

    def test_actual_hook_process_and_persisted_question(self):
        with tempfile.TemporaryDirectory() as temp:
            env = {**os.environ,"CODEX_HOME":temp, "PYTHONIOENCODING":"utf-8"}
            for payload in (event("PreToolUse", toolCall=ASK), event("PostToolUse", toolCall=ASK), {"bad":True}):
                result = subprocess.run([sys.executable,"beacon.py","antigravity-hook"], input=json.dumps(payload),
                    encoding="utf-8", capture_output=True, env=env, timeout=10)
                self.assertEqual(result.returncode,0)
                self.assertEqual(result.stdout.strip(),"{}")
                rows = ag.stored(Path(temp)/"beacon")
                self.assertEqual(len(rows),1)
                self.assertEqual(bool(rows[0]["questions"]), payload.get("hookEventName")=="PreToolUse")


if __name__ == "__main__": unittest.main()
