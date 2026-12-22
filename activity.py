"""Read recent local Codex rollout events when no hook has delivered them."""
import json
import time
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID


class Activity:
    def __init__(self, home):
        self.root = home / "sessions"
        self.cache = {}
        self.paths = []
        self.scan_after = 0

    def recent(self):
        now = time.time()
        if now >= self.scan_after:
            candidates = []
            for path in self.root.glob("*/*/*/rollout-*.jsonl"):
                try:
                    stamp = path.stat().st_mtime
                    if now - stamp < 86400:
                        candidates.append((stamp, path))
                except OSError:
                    continue
            # Open rollout files can keep their old mtime on Windows.
            index = self.root.parent / "state_5.sqlite"
            if index.exists():
                try:
                    with closing(sqlite3.connect(index.as_uri()+"?mode=ro", uri=True, timeout=0.1)) as db:
                        recent = db.execute("SELECT updated_at, rollout_path FROM threads "
                                            "WHERE archived=0 AND updated_at>=? "
                                            "ORDER BY updated_at DESC LIMIT 256", (now-86400,))
                        for stamp, filename in recent:
                            path = Path(filename).resolve()
                            if path.is_relative_to(self.root.resolve()) and path.match("rollout-*.jsonl"):
                                candidates.append((stamp, path))
                except (sqlite3.Error, ValueError, OSError, TypeError):
                    pass
            self.paths = list(dict.fromkeys(p.resolve() for _, p in sorted(candidates, reverse=True)))
            self.cache = {p: v for p, v in self.cache.items() if p in self.paths}
            self.scan_after = now + 5
        rows = []
        for path in self.paths:
            try:
                row = self.read(path)
                if row and row.get("updated", 0) >= now-86400:
                    rows.append(row.copy())
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return rows

    def read(self, path):
        size = path.stat().st_size
        offset, row = self.cache.get(path, (0, None))
        if size == offset:
            return row
        with path.open("rb") as stream:
            if not offset or size < offset:
                meta = json.loads(stream.readline())["payload"]
                sid = str(UUID(meta["id"]))
                if isinstance(meta.get("source"), dict) or meta.get("source") == "exec" or not path.name.endswith(sid + ".jsonl"):
                    self.cache[path] = (size, None)
                    return
                row = dict(id=sid, cwd=meta.get("cwd") or "", started=0, updated=0,
                           state="", reply="", transcript=str(path), boundary=0)
                offset = stream.tell()
                if size - offset > 2_000_000:
                    stream.seek(size - 2_000_000)
                    stream.readline()
                    offset = stream.tell()
            if row is None:
                self.cache[path] = (size, None)
                return
            stream.seek(offset)
            for raw in stream:
                if not raw.endswith(b"\n"):
                    break
                offset += len(raw)
                try:
                    self.apply(json.loads(raw), row)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
            self.cache[path] = (offset, row)
        return row

    @staticmethod
    def apply(record, row):
        payload = record.get("payload", {})
        kind = payload.get("type")
        family = record.get("type")
        if family == "event_msg":
            state = {"task_started":"思考中", "user_message":"思考中",
                     "task_complete":"已完成", "turn_aborted":"已中断"}.get(kind)
        elif family == "response_item" and row["state"] not in ("已完成", "已中断"):
            state = {"reasoning":"思考中", "function_call":"使用工具", "custom_tool_call":"使用工具",
                     "function_call_output":"处理结果", "custom_tool_call_output":"处理结果"}.get(kind)
        else:
            return
        if not state:
            return
        stamp = datetime.fromisoformat(record["timestamp"].replace("Z","+00:00")).timestamp()
        if stamp < row["updated"]:
            return
        if kind in ("task_started","user_message","task_complete","turn_aborted"):
            row["boundary"] = stamp
        if kind == "task_started" or (kind == "user_message" and row["state"] != "思考中"):
            row["started"] = stamp
        if kind == "task_complete":
            row["reply"] = str(payload.get("last_agent_message") or "")[:16000]
        row.update(state=state, updated=stamp)


def merge(hooks, activity):
    sessions = {r["id"]: r for r in hooks}
    for row in activity:
        old = sessions.get(row["id"])
        if old and (old["updated"] >= row["updated"] or
                    (old["state"] == "等待批准" and old["updated"] >= row["boundary"])):
            continue
        sessions[row["id"]] = {**row, "started":row["started"] or (old or {}).get("started",0),
                               "reply":row["reply"] or (old or {}).get("reply","")}
    return list(sessions.values())
