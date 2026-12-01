"""Saves running-config backups to timestamped XML files."""

import os
import re

from lxml import etree

from .xml_utils import parse, to_pretty_string


class BackupStore:
    def __init__(self, directory: str = "backups"):
        self.directory = directory

    def save(self, data: etree._Element, host: str, run_id: str) -> str:
        """Write the backup and return the file path."""
        os.makedirs(self.directory, exist_ok=True)
        safe_host = re.sub(r"[^A-Za-z0-9_.-]", "_", host)
        path = os.path.join(self.directory, f"{safe_host}_{run_id}.xml")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(to_pretty_string(data))
        return path

    @staticmethod
    def load(path: str) -> etree._Element:
        with open(path, encoding="utf-8") as handle:
            return parse(handle.read())
