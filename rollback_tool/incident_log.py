"""Local audit trail: one JSON line per run in logs/incidents.jsonl."""

import json
import os
from dataclasses import asdict


class IncidentLog:
    def __init__(self, directory: str = "logs", filename: str = "incidents.jsonl"):
        self.path = os.path.join(directory, filename)
        self.directory = directory

    def record(self, report) -> str:
        os.makedirs(self.directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(report)) + "\n")
        return self.path
