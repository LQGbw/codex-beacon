import json
from pathlib import Path


class Inbox:
    """Follow complete records only; retain question titles and byte offsets."""
    def __init__(self, home):
        self.root = (home / "sessions").resolve()
        self.cache = {}

    def pending(self, sid, filename):
        if not filename:
            return []
        try:
            file = Path(filename).resolve()
            if not file.is_relative_to(self.root) or not file.name.endswith(sid + ".jsonl"):
                return []
            pos, items = self.cache.get(file, (0, {}))
            size = file.stat().st_size
            if size < pos:
                pos, items = 0, {}
            if size != pos:
                with file.open("rb") as stream:
                    stream.seek(pos)
                    for line in stream:
                        if not line.endswith(b"\n"):
                            break
                        pos += len(line)
                        if b"request_user_input_async" not in line and not (items and b'"user"' in line):
                            continue
                        try:
                            self.apply(json.loads(line), items)
                        except (ValueError, TypeError, AttributeError, KeyError):
                            continue
            self.cache[file] = pos, items
            return list(items.values())
        except (OSError, ValueError):
            return []

    @staticmethod
    def apply(record, items):
        if record.get("type") != "response_item":
            return
        p = record.get("payload", {})
        if p.get("type") == "function_call" and p.get("name") == "request_user_input_async":
            for index, question in enumerate(json.loads(p["arguments"])["questions"]):
                items[(p["call_id"], index)] = question["title"]
        elif p.get("type") == "message" and p.get("role") == "user":
            ordinary = structured = False
            for part in p.get("content", []):
                body = part.get("text", "").strip()
                tag = "send_user_message_question_reply"
                if body.startswith(f"<{tag}>") and body.endswith(f"</{tag}>"):
                    structured = True
                    for reply in json.loads(body[len(tag)+2:-len(tag)-3]):
                        name, call, index = json.loads(reply["questionItemId"])
                        if name == "request_user_input_async":
                            items.pop((call, index), None)
                elif body and not body.startswith("<"):
                    ordinary = True
            if ordinary and not structured:
                items.clear()
