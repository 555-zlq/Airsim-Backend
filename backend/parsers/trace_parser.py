import json
from pathlib import Path

class TraceParser:
    def __init__(self, path):
        self.path = Path(path)
        self.frames = []
        self._load()

    def _load(self):
        if not self.path.exists():
            self.frames = []
            return
        with self.path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("generated"), dict):
            from backend.defense_replay_oop.trace import _generate_trace_dicts
            self.frames = _generate_trace_dicts(data["generated"])
        else:
            self.frames = data if isinstance(data, list) else []

    def get_by_step(self, step):
        for f in self.frames:
            if f.get("step") == step:
                return f
        return None
