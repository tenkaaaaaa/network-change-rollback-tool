"""Loads settings from environment variables (or a local .env file).

Secrets such as the device password and Webex token are never hard-coded;
copy .env.example to .env and fill in your own values.
"""

import os
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv

from .changes import LabParams

REQUIRED_VARS = ("DEVICE_HOST", "DEVICE_USERNAME", "DEVICE_PASSWORD")


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    username: str
    password: str
    webex_token: Optional[str] = None
    webex_room_id: Optional[str] = None
    backup_dir: str = "backups"
    log_dir: str = "logs"
    lab: LabParams = field(default_factory=LabParams)


def load_webex_settings(env_file: str = ".env"):
    """Only the Webex values; lets Webex commands run without device settings."""
    load_dotenv(env_file)
    return os.getenv("WEBEX_TOKEN") or None, os.getenv("WEBEX_ROOM_ID") or None


def load_settings(env_file: str = ".env") -> Settings:
    """Read settings, raising ValueError if a required variable is missing."""
    load_dotenv(env_file)

    missing = [name for name in REQUIRED_VARS if not os.getenv(name)]
    if missing:
        raise ValueError(
            "Missing required settings: " + ", ".join(missing)
            + ". Copy .env.example to .env and fill them in."
        )

    try:
        lab = LabParams(
            loopback_base=int(os.getenv("LAB_LOOPBACK_BASE", "810")),
            net_id=int(os.getenv("LAB_NET_ID", "81")),
            tag=os.getenv("LAB_TAG", "Group-Topic8"),
        )
        port = int(os.getenv("DEVICE_NETCONF_PORT", "830"))
    except ValueError as exc:
        raise ValueError(f"Invalid number in .env: {exc}") from exc

    return Settings(
        host=os.environ["DEVICE_HOST"],
        port=port,
        username=os.environ["DEVICE_USERNAME"],
        password=os.environ["DEVICE_PASSWORD"],
        webex_token=os.getenv("WEBEX_TOKEN") or None,
        webex_room_id=os.getenv("WEBEX_ROOM_ID") or None,
        backup_dir=os.getenv("BACKUP_DIR", "backups"),
        log_dir=os.getenv("LOG_DIR", "logs"),
        lab=lab,
    )
