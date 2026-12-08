import json
from datetime import datetime
from pathlib import Path

MAX_LOGGED_CHARS = 800


def shorten(value):
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= MAX_LOGGED_CHARS:
        return value
    return text[:MAX_LOGGED_CHARS] + "…"


def readable_arguments(raw_arguments):
    try:
        return json.loads(raw_arguments)
    except (TypeError, ValueError):
        return raw_arguments


class Journal:
    def __init__(self, path, session_id):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.session_id = session_id

    def write(self, event, **fields):
        record = {
            "horodatage": datetime.now().isoformat(timespec="milliseconds"),
            "session": self.session_id,
            "evenement": event,
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def read(self):
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        records = [json.loads(line) for line in lines if line.strip()]
        return [record for record in records if record["session"] == self.session_id]
