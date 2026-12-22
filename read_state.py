"""Codex local read receipts. All RPC work runs off the UI thread."""
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import time


class RequestError(OSError):
    pass


def find_executable():
    override = os.environ.get("BEACON_CODEX_PATH")
    if override:
        path = Path(override).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
        raise OSError("BEACON_CODEX_PATH 未指向可执行的 Codex 程序")
    candidates = []
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for app in ("Codex.app", "ChatGPT.app"):
                candidates.append(root / app / "Contents/Resources/codex")
        folder = Path.home() / "Library/Application Support/OpenAI/Codex/bin"
    else:
        folder = Path(os.environ.get("LOCALAPPDATA", "")) / "OpenAI/Codex/bin"
    if folder.is_dir():
        name = "codex.exe" if sys.platform == "win32" else "codex"
        candidates.extend(sorted(folder.glob("**/" + name), key=lambda p: p.stat().st_mtime, reverse=True))
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    path = shutil.which("codex")
    if path and Path(path).suffix.lower() not in (".cmd", ".bat"):
        return path
    raise OSError("未找到支持已读接口的 Codex，请安装或更新 Codex 桌面端")


def receipt(result):
    state = result.get("readState")
    if not isinstance(state, dict) or not isinstance(state.get("revision"), str):
        return None
    return {"revision": state["revision"], "unread": state.get("firstUnread") is not None}


class ReadStateClient:
    def __init__(self, home, command=None, timeout=10):
        self.timeout = timeout
        self.messages = queue.Queue()
        self.serial = 0
        self.process = subprocess.Popen(command or [find_executable(), "app-server"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", errors="strict", bufsize=1,
            env={**os.environ, "CODEX_HOME": str(home)},
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        threading.Thread(target=self._receive, daemon=True).start()
        try:
            self.call("initialize", {"clientInfo": {"name": "codex_beacon", "version": "2.3.1"},
                                     "capabilities": {"experimentalApi": True}})
            self._send({"method": "initialized", "params": {}})
        except Exception:
            self.close()
            raise

    def _receive(self):
        try:
            for line in self.process.stdout:
                value = json.loads(line)
                if "id" in value:
                    self.messages.put(value)
        except (OSError, ValueError):
            pass
        finally:
            self.messages.put(None)
            self.process.stdout.close()

    def _send(self, value):
        self.process.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def call(self, method, params):
        self.serial += 1
        serial = self.serial
        self._send({"id": serial, "method": method, "params": params})
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                response = self.messages.get(timeout=max(0, deadline-time.monotonic()))
            except queue.Empty as exc:
                raise OSError("Codex 已读接口响应超时") from exc
            if response is None:
                raise OSError("Codex 已读接口已关闭")
            if response.get("id") != serial:
                continue
            if "error" in response:
                raise RequestError("Codex 拒绝已读请求，请刷新后重试或检查客户端版本")
            return response["result"]

    def read(self, sid):
        return receipt(self.call("thread/read", {"threadId": sid, "includeTurns": False}))

    def mark_read(self, sid, revision):
        result = receipt(self.call("thread/readState/update", {
            "threadId": sid, "expectedRevision": revision, "operation": {"type": "read"}}))
        if result is None:
            raise RequestError("此对话暂不支持持久化已读状态")
        return result

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=2)
        self.process.stdin.close()
        # The reader thread owns stdout until EOF.


class ReadStateMonitor:
    def __init__(self, home, factory=ReadStateClient):
        self.home, self.factory = home, factory
        self.events = queue.Queue()
        self.actions = queue.Queue()
        self.ids = ()
        self.stop = threading.Event()
        self.wake = threading.Event()
        # Keep the worker alive until its owned app-server has been shut down.
        self.thread = threading.Thread(target=self._run)
        self.thread.start()

    def track(self, ids):
        ids = tuple(dict.fromkeys(ids))
        if ids != self.ids:
            self.ids = ids
            self.wake.set()

    def mark_read(self, sid, revision):
        self.actions.put((sid, revision))
        self.wake.set()

    def close(self):
        self.stop.set()
        self.wake.set()

    def _run(self):
        client = None
        next_poll = 0
        try:
            while not self.stop.is_set():
                try:
                    if client is None and (self.ids or not self.actions.empty()):
                        client = self.factory(self.home)
                    while not self.actions.empty() and not self.stop.is_set():
                        sid, revision = self.actions.get_nowait()
                        try:
                            value = client.mark_read(sid, revision)
                            self.events.put(("marked", sid, value))
                        except RequestError:
                            self.events.put(("error", sid, "对话可能已更新，或接口暂不支持此操作。请等待刷新后重新点击。"))
                            next_poll = 0
                        except (OSError, ValueError, KeyError):
                            self.events.put(("error", sid, "已读操作结果未确认，请等待状态刷新后再操作。"))
                            raise
                    if client and time.monotonic() >= next_poll:
                        for sid in self.ids:
                            if self.stop.is_set():
                                break
                            try:
                                value = client.read(sid)
                            except RequestError:
                                value = None
                            self.events.put(("receipt", sid, value))
                            # A click should not wait for a long list to finish polling.
                            if not self.actions.empty():
                                break
                        next_poll = time.monotonic() + 3
                except (OSError, ValueError, KeyError):
                    self.events.put(("unavailable", None, None))
                    while not self.actions.empty():
                        sid, _ = self.actions.get_nowait()
                        self.events.put(("error", sid, "已读接口暂不可用，请稍后重试。"))
                    if client:
                        client.close()
                        client = None
                    next_poll = time.monotonic() + 3
                self.wake.wait(max(0.05, min(3, next_poll-time.monotonic())))
                self.wake.clear()
        finally:
            if client:
                client.close()
