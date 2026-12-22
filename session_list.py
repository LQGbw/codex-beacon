"""Select user-facing conversations without changing their identities."""
import json
import time
from pathlib import Path

DAY = 24 * 60 * 60
FINISHED = {"已完成", "已中断", "失败"}


class SessionList:
    def __init__(self, home):
        self.root = (home / "sessions").resolve()
        self.sources = {}

    def is_main(self, row):
        filename = row.get("transcript")
        if not filename:
            return True
        try:
            path = Path(filename).resolve()
            if not path.is_relative_to(self.root):
                return True
            key = (path, row["id"])
            if key not in self.sources:
                with path.open(encoding="utf-8-sig") as stream:
                    header = json.loads(stream.readline())
                meta = header.get("payload", {})
                if header.get("type") != "session_meta" or meta.get("id") != row["id"]:
                    return True
                source = meta.get("source")
                self.sources[key] = not (source == "exec" or isinstance(source, dict))
            return self.sources[key]
        except (OSError, ValueError, TypeError):
            return True

    def select(self, rows, now=None, receipts=None):
        now = time.time() if now is None else now
        unique = {}
        for original in rows:
            if not self.is_main(original):
                continue
            row = original.copy()
            expired = now - row["updated"] > DAY
            if expired and row["state"] not in FINISHED:
                row.update(state="长时间未更新", questions=[])
            if expired:
                continue
            previous = unique.get(row["id"])
            if previous is None or row["updated"] > previous["updated"]:
                unique[row["id"]] = row
        ordered = sorted(unique.values(), key=lambda r: r["updated"], reverse=True)
        completed = 0
        selected = []
        for row in ordered:
            value = (receipts or {}).get(row["id"])
            row["unread"] = value.get("unread") if value else None
            finished = row["state"] in FINISHED and not row.get("questions")
            if finished and row["unread"] is False:
                continue
            if finished:
                completed += 1
            if not finished or completed <= 5:
                selected.append(row)
        ordered = selected
        return sorted(ordered, key=lambda r: (r["state"] == "等待批准", bool(r.get("questions")),
                      r["state"] not in FINISHED | {"长时间未更新"}, r["updated"]), reverse=True)
