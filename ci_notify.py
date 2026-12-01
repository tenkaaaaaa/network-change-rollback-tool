"""Called by Jenkins after a build to post the result to Webex.

Usage:  python ci_notify.py SUCCESS|FAILURE|UNSTABLE
Reads WEBEX_TOKEN / WEBEX_ROOM_ID plus Jenkins' own build variables.
"""

import os
import subprocess
import sys

from rollback_tool.webex_notifier import WebexNotifier


def last_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "log", "-1", "--pretty=format:%h %an: %s"], text=True
        ).strip()
    except Exception:
        return os.getenv("GIT_COMMIT", "unknown")[:7]


def build_message(status: str) -> str:
    icon = {"SUCCESS": "✅", "FAILURE": "❌", "UNSTABLE": "⚠️"}.get(status, "ℹ️")
    return "\n".join([
        f"{icon} **Jenkins build {status}** - {os.getenv('JOB_NAME', 'rollback-tool')} #{os.getenv('BUILD_NUMBER', '?')}",
        f"- **Branch:** {os.getenv('GIT_BRANCH', 'unknown')}",
        f"- **Commit:** {last_commit()}",
        f"- **Details:** {os.getenv('BUILD_URL', 'n/a')}",
    ])


if __name__ == "__main__":
    status = sys.argv[1].upper() if len(sys.argv) > 1 else "UNKNOWN"
    notifier = WebexNotifier(os.getenv("WEBEX_TOKEN"), os.getenv("WEBEX_ROOM_ID"))
    notifier.send_markdown(build_message(status))
