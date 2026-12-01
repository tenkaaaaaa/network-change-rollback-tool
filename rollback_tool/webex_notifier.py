"""Posts run results and incidents to a Webex Teams room over HTTPS."""

import logging
from typing import Optional

import requests

log = logging.getLogger(__name__)

WEBEX_MESSAGES_URL = "https://webexapis.com/v1/messages"
WEBEX_ROOMS_URL = "https://webexapis.com/v1/rooms"


class WebexNotifier:
    def __init__(
        self,
        token: Optional[str],
        room_id: Optional[str],
        session: Optional[requests.Session] = None,
        timeout: int = 10,
    ):
        self.token = token
        self.room_id = room_id
        self.session = session or requests.Session()
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.token and self.room_id)

    def send_markdown(self, markdown: str) -> bool:
        """Send a message. Returns True on success, False otherwise.

        A Webex outage must never stop a rollback, so errors are logged
        instead of raised.
        """
        if not self.enabled:
            log.warning("Webex is not configured (WEBEX_TOKEN / WEBEX_ROOM_ID); skipping message")
            return False
        try:
            response = self.session.post(
                WEBEX_MESSAGES_URL,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                },
                json={"roomId": self.room_id, "markdown": markdown},
                timeout=self.timeout,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            log.error("Failed to send Webex message: %s", exc)
            return False
        log.info("Webex message sent")
        return True

    def list_rooms(self):
        """Return [(title, room_id), ...] for rooms the token can see."""
        if not self.token:
            raise ValueError("WEBEX_TOKEN is not set")
        response = self.session.get(
            WEBEX_ROOMS_URL,
            headers={"Authorization": f"Bearer {self.token}"},
            params={"max": 100, "sortBy": "lastactivity"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return [(room.get("title", "?"), room["id"]) for room in response.json().get("items", [])]


_STATUS_HEADLINE = {
    "SUCCESS": "✅ **Change applied successfully**",
    "ROLLED_BACK": "⚠️ **INCIDENT: change failed - device rolled back**",
    "ROLLBACK_FAILED": "🚨 **CRITICAL: change failed AND rollback failed - manual action required**",
    "BACKUP_FAILED": "🚨 **INCIDENT: could not back up device - no changes were made**",
    "RESTORED": "♻️ **Manual restore completed - managed sections match the backup**",
    "RESTORE_FAILED": "🚨 **Manual restore FAILED - check the device**",
}


def format_report(report) -> str:
    """Build the Webex markdown message for a RunReport."""
    lines = [
        _STATUS_HEADLINE.get(report.status, f"**{report.status}**"),
        "",
        f"- **Device:** {report.device}",
        f"- **Run ID:** {report.run_id}",
        f"- **Scenario:** {report.scenario}",
        f"- **Started:** {report.started}",
        f"- **Finished:** {report.finished}",
        f"- **Backup file:** {report.backup_file or 'n/a'}",
    ]
    if report.applied:
        lines.append(f"- **Changes applied:** {', '.join(report.applied)}")
    if report.failed_change:
        lines.append(f"- **Failed change:** {report.failed_change}")
    if report.error:
        lines.append(f"- **Error:** `{report.error}`")
    if report.rollback_details:
        lines.append("- **Rollback steps:**")
        lines.extend(f"    - {step}" for step in report.rollback_details)
    if report.rollback_verified is not None:
        verdict = "running-config matches the backup" if report.rollback_verified else "running-config does NOT match the backup"
        lines.append(f"- **Rollback verification:** {verdict}")
    return "\n".join(lines)
