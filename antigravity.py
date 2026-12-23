"""Local Antigravity desktop status and non-intervening lifecycle hooks."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

HOOK_NAME = "codex-beacon-antigravity"
EVENTS = {"SessionStart", "PreInvocation", "PostInvocation", "PreToolUse", "PostToolUse", "Stop"}


def gemini_home():
    return Path(os.environ.get("BEACON_ANTIGRAVITY_HOME") or Path.home() / ".gemini")


def clean(value, limit=300):
    if not isinstance(value, str) or not value.strip():
        return ""
    value = " ".join(value.split())
    value = re.sub(r"(?i)(bearer\s+|(?:token|api[_-]?key|password)\s*[:=]\s*)\S+", r"\1[redacted]", value)
    return value[:limit] + ("…" if len(value) > limit else "")


def base_row(sid, now):
    return dict(id=sid, provider="antigravity", state="空闲", updated=now, started=0,
                title="", project="Antigravity", cwd="", reply="", transcript="", questions=[], question_call=None)


def parse_live(item):
    try:
        sid = str(uuid.UUID(item["id"]))
        if (item.get("metadata") or {}).get("parentConversationId"):
            return None
        annotations = item.get("annotations") or {}
        if annotations.get("archived"):
            return None
        state = item["state"]
        run = state["runState"]
        if run not in ("RUN_STATE_IDLE", "RUN_STATE_RUNNING", "RUN_STATE_CANCELLING"):
            return None
        updated = datetime.fromisoformat(state["updateTime"].replace("Z", "+00:00")).timestamp()
        row = base_row(sid, updated)
        row.update(backend="live-api", title=clean(annotations.get("title") or state.get("summary"), 300),
                   state="空闲" if run == "RUN_STATE_IDLE" else "运行中")
        return row
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None


def process_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.OpenProcess.restype = ctypes.c_void_p
        handle = api.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(api.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))) and code.value == 259
        finally:
            api.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except ProcessLookupError:
        return False


def read_live(home=None, stop=None):
    rows = {}
    directory = (home or gemini_home()) / "antigravity/daemon"
    for file in directory.glob("hub_*.json"):
        connection = None
        try:
            hub = json.loads(file.read_text(encoding="utf-8-sig"))
            if not process_alive(hub["pid"]):
                continue
            port = hub["httpPort"]
            if type(port) is not int or not 1 <= port <= 65535:
                continue
            # Always loopback; no proxies, redirects or remote addresses from the file.
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            cursor = None
            seen = set()
            for _ in range(20):
                if stop and stop.is_set():
                    return list(rows.values())
                body = {"pageSize":100, "includeArchived":False}
                if cursor: body["pageToken"] = cursor
                connection.request("POST", "/product.v1.ConversationService/ListConversations",
                    json.dumps(body).encode("utf-8"), {"Content-Type":"application/json",
                    "Connect-Protocol-Version":"1", "x-antigravity-csrf-token":hub["csrfToken"]})
                response = connection.getresponse()
                if response.status != 200:
                    break
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    break
                data = json.loads(raw)
                for item in data.get("conversations", []):
                    row = parse_live(item)
                    if row and (row["id"] not in rows or row["updated"] > rows[row["id"]]["updated"]):
                        rows[row["id"]] = row
                cursor = data.get("nextPageToken")
                if not cursor or cursor in seen:
                    break
                seen.add(cursor)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, http.client.HTTPException):
            continue
        finally:
            if connection:
                connection.close()
    return list(rows.values())


def reduce_hook(event, prior=None, now=None):
    try:
        sid = str(uuid.UUID(event["conversationId"]))
        root = event.get("rootConversationId")
        if root and str(uuid.UUID(root)) != sid:
            return None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    kind = event.get("hookEventName")
    if kind not in EVENTS:
        return None
    now = time.time() if now is None else now
    row = deepcopy(prior) if prior and prior.get("id") == sid else base_row(sid, now)
    row.update(backend="hooks", updated=now, hook_event=kind)
    row["title"] = row.get("title") or clean(event.get("lastUserInput"), 80)
    row["cwd"] = event.get("cwd") or row["cwd"]
    row["project"] = Path(row["cwd"]).name or "Antigravity"
    tool = event.get("toolCall") or {}
    call_id, name = tool.get("id"), tool.get("name")
    if kind == "SessionStart":
        row.update(state="会话已开始", started=now, questions=[], question_call=None)
    elif kind == "PreInvocation":
        if not row["started"] or row["state"] in ("已完成", "失败", "空闲"):
            row["started"] = now
        row["state"] = "思考中"
    elif kind == "PostInvocation":
        row["state"] = "处理结果"
    elif kind == "PreToolUse":
        row["state"] = {"run_command":"运行命令", "write_file":"编辑文件", "edit_file":"编辑文件",
                        "search_web":"搜索网页", "invoke_subagent":"执行子任务"}.get(name, "使用工具")
        if name == "ask_question" and call_id:
            prompts = (tool.get("args") or {}).get("questions", [])
            row["questions"] = [text for q in prompts if isinstance(q, dict) and (text := clean(q.get("question")))][:20]
            row["question_call"] = call_id
    elif kind == "PostToolUse":
        if (call_id or event.get("id")) and (call_id or event.get("id")) == row.get("question_call"):
            row.update(questions=[], question_call=None)
        row["state"] = "处理结果"
    elif kind == "Stop":
        if event.get("error") or event.get("fullyIdle") is True:
            row.update(state="失败" if event.get("error") else "已完成", questions=[], question_call=None)
        else:
            row["state"] = "执行子任务"
    if row["questions"]:
        row["state"] = "等待你回答"
    return row


def database(data):
    data.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(data / "antigravity.db", timeout=2)
    db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    return db


def record(event, data):
    initial = reduce_hook(event)
    if initial is None:
        return
    with closing(database(data)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        saved = db.execute("SELECT payload FROM sessions WHERE id=?", (initial["id"],)).fetchone()
        row = reduce_hook(event, json.loads(saved[0]) if saved else None)
        db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?)", (row["id"], json.dumps(row, ensure_ascii=False)))


def stored(data):
    if not (data / "antigravity.db").exists():
        return []
    with closing(database(data)) as db:
        return [json.loads(r[0]) for r in db.execute("SELECT payload FROM sessions")]


def merge_rows(hooks, live):
    rows = {r["id"]:deepcopy(r) for r in hooks}
    for current in live:
        old = rows.get(current["id"])
        use_hook = old and (old["updated"] >= current["updated"] or
                           (current["state"] == "运行中" and old.get("questions")))
        result = deepcopy(old if use_hook else current)
        if old:
            result.update(title=current["title"] or old["title"], cwd=old["cwd"], project=old["project"])
        rows[current["id"]] = result
    return list(rows.values())


def install_hook(script, config=None):
    config = config or gemini_home() / "config/hooks.json"
    argv = [sys.executable] + ([] if getattr(sys, "frozen", False) else [str(script)]) + ["antigravity-hook"]
    if sys.platform == "win32":
        if any(any(c in arg for c in '"%!\r\n') for arg in argv):
            raise ValueError("钩子安装路径含不支持的字符")
        command = " ".join('"' + arg + '"' for arg in argv)
    else:
        command = shlex.join(argv)
    handler = {"type":"command", "command":command, "timeout":5}
    hook = {"enabled":True}
    for event in EVENTS:
        hook[event] = [{"matcher":"*", "hooks":[deepcopy(handler)]}] if event in ("PreToolUse", "PostToolUse") else [deepcopy(handler)]
    exists = config.exists()
    root = json.loads(config.read_text(encoding="utf-8-sig")) if exists else {}
    if not isinstance(root, dict):
        raise ValueError("Antigravity hooks.json 格式不正确，未做修改")
    if root.get(HOOK_NAME) == hook:
        return False
    if exists:
        shutil.copy2(config, config.with_name(config.name + ".beacon-backup-" + uuid.uuid4().hex))
    root[HOOK_NAME] = hook
    config.parent.mkdir(parents=True, exist_ok=True)
    temp = config.with_name(".beacon-" + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(json.dumps(root, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(config)
    finally:
        temp.unlink(missing_ok=True)
    return True


class Monitor:
    def __init__(self, data):
        self.data = data
        self.rows = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                self.rows = merge_rows(stored(self.data), read_live(stop=self.stop))
            except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
                self.rows = []
            self.stop.wait(3)

    def close(self):
        self.stop.set()
