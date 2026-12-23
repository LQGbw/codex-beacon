"""Codex Beacon: local event journal, installer and desktop entry points."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing

HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
DATA = HOME / "beacon"
SCRIPT = Path(__file__).resolve()
MUTEX = "Local\\CodexBeacon.Python.Desktop"
EVENTS = {"SessionStart": "会话已开始", "UserPromptSubmit": "思考中",
          "PreToolUse": "使用工具", "PostToolUse": "处理结果",
          "PermissionRequest": "等待批准", "Stop": "已完成",
          "PreCompact": "整理上下文", "PostCompact": "处理结果",
          "SubagentStart": "执行子任务", "SubagentStop": "处理结果"}


def database():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / "sessions.db", timeout=3)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS sessions
        (id TEXT PRIMARY KEY, cwd TEXT, state TEXT, started REAL,
         updated REAL, reply TEXT, transcript TEXT)""")
    return db


def record(event):
    sid = str(uuid.UUID(event["session_id"]))
    name = event["hook_event_name"]
    if name not in EVENTS:
        return
    now = time.time()
    state = EVENTS[name]
    if name == "PreToolUse":
        state = {"bash": "运行命令", "apply_patch": "编辑文件"}.get(str(event.get("tool_name")).lower(), state)
    with closing(database()) as db, db:
        db.execute("""INSERT INTO sessions VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET cwd=coalesce(nullif(excluded.cwd,''),cwd),
            state=excluded.state, updated=excluded.updated,
            started=CASE WHEN ?='UserPromptSubmit' THEN excluded.started ELSE started END,
            reply=coalesce(nullif(excluded.reply,''),reply),
            transcript=coalesce(nullif(excluded.transcript,''),transcript)""",
            (sid, event.get("cwd") or "", state, now, now,
             str(event.get("last_assistant_message") or "")[:16000],
             event.get("transcript_path") or "", name))


def install():
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / "hooks.json"
    config = json.loads(path.read_text("utf-8-sig")) if path.exists() else {}
    hooks = config.setdefault("hooks", {})
    argv = [sys.executable] + ([] if getattr(sys, "frozen", False) else [str(SCRIPT)]) + ["hook"]
    command = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    for name in EVENTS:
        groups = hooks.setdefault(name, [])
        for group in groups:
            for handler in group.get("hooks", []):
                if handler.get("statusMessage") == "Codex Beacon · 本地事件":
                    handler["command"] = command
                    if os.name == "nt":
                        handler["commandWindows"] = command
                    break
            else:
                continue
            break
        else:
            groups.append({"hooks": [{"type": "command", "command": command,
                **({"commandWindows": command} if os.name == "nt" else {}), "timeout": 65 if name == "PermissionRequest" else 5,
                "statusMessage": "Codex Beacon · 本地事件"}]})
    output = json.dumps(config, ensure_ascii=False, indent=2)
    if path.exists():
        if json.loads(path.read_text("utf-8-sig")) == config:
            return
        shutil.copy2(path, path.with_name("hooks.json.backup-" + str(time.time_ns())))
    tmp = path.with_name("hooks-" + uuid.uuid4().hex + ".tmp")
    tmp.write_text(output, encoding="utf8")
    tmp.replace(path)


def unregister():
    """Remove only handlers that point to this executable."""
    path = HOME / "hooks.json"
    if not path.exists():
        return
    cfg = json.loads(path.read_text("utf-8-sig"))
    argv = [sys.executable, "hook"]
    command = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    before = json.dumps(cfg)
    for groups in cfg.get("hooks", {}).values():
        for group in list(groups):
            handlers = group.get("hooks", [])
            kept = [h for h in handlers if not (h.get("command") == command and
                    h.get("statusMessage") == "Codex Beacon · 本地事件")]
            if len(kept) != len(handlers):
                group["hooks"] = kept
                if not kept:
                    groups.remove(group)
    if before != json.dumps(cfg):
        shutil.copy2(path, path.with_name("hooks.json.backup-" + str(time.time_ns())))
        tmp = path.with_name("hooks-" + uuid.uuid4().hex + ".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf8")
        tmp.replace(path)


def claim_mac_instance():
    import fcntl
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (DATA / "desktop.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return None
    return lock


def desktop_running():
    if sys.platform == "darwin":
        lock = claim_mac_instance()
        if lock is None:
            return True
        lock.close()
        return False
    kernel = ctypes.windll.kernel32
    kernel.OpenMutexW.restype = ctypes.c_void_p
    handle = kernel.OpenMutexW(0x100000, False, MUTEX)
    if handle:
        kernel.CloseHandle(ctypes.c_void_p(handle))
    return bool(handle)


def hook():
    event = json.load(sys.stdin)
    record(event)
    if event.get("hook_event_name") != "PermissionRequest":
        return
    if desktop_running():
        from desktop import approve
        if approve(event):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                  "decision": {"behavior": "allow"}}}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "hook", "start", "smoke", "unregister", "install-antigravity", "antigravity-hook"], default="start", nargs="?")
    action = parser.parse_args().action
    if action == "antigravity-hook":
        try:
            import antigravity
            antigravity.record(json.load(sys.stdin), DATA)
        except Exception:
            pass  # Observation must never interfere with Antigravity's execution.
        finally:
            print("{}", flush=True)
    elif action == "install-antigravity":
        import antigravity
        antigravity.install_hook(SCRIPT)
    elif action == "install":
        install()
    elif action == "smoke":
        from desktop import Desktop
        app = Desktop()
        app.show_panel()
        app.hide()
        app.show()
        app.root.after(500, app.quit)
        app.root.mainloop()
    elif action == "unregister":
        unregister()
    elif action == "hook":
        try:
            hook()
        except (ValueError, KeyError, OSError, sqlite3.Error):
            pass
    else:
        if getattr(sys, "frozen", False):
            install()
        from desktop import start
        start()
