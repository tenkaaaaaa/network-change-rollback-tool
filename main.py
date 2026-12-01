"""Command-line entry point for the Automated Network Change Rollback Tool.

Examples
--------
    python main.py --list-scenarios
    python main.py --check               # test NETCONF + show current state
    python main.py --scenario success
    python main.py --scenario invalid-mask
    python main.py --scenario overlap --rollback-mode full
    python main.py --restore latest      # undo our sections from the newest backup
    python main.py --list-rooms          # find your Webex room ID
    python main.py --test-webex
"""

import argparse
import glob
import logging
import os
import sys

from rollback_tool.backup import BackupStore
from rollback_tool.changes import SCENARIOS, all_managed_changes, build_scenario
from rollback_tool.config import load_settings, load_webex_settings
from rollback_tool.engine import RESTORED, ROLLED_BACK, SUCCESS, ChangeManager
from rollback_tool.incident_log import IncidentLog
from rollback_tool.netconf_client import DeviceConnectionError, NetconfDevice
from rollback_tool.webex_notifier import WebexNotifier
from rollback_tool.xml_utils import to_pretty_string

if os.name == "nt":
    os.system("")  # turns on ANSI colours in the Windows console

GREEN, YELLOW, RED, BOLD, RESET = "\033[92m", "\033[93m", "\033[91m", "\033[1m", "\033[0m"


def setup_logging(log_dir: str) -> None:
    os.makedirs(log_dir, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(os.path.join(log_dir, "rollback_tool.log"), encoding="utf-8"),
        ],
    )
    logging.getLogger("ncclient").setLevel(logging.WARNING)
    logging.getLogger("paramiko").setLevel(logging.WARNING)


def show_state(device, lab) -> None:
    """Print the parts of the running-config this tool manages."""
    for change in all_managed_changes(lab):
        print(f"{BOLD}--- {change.name} ---{RESET}")
        data = device.get_running(change.snapshot_filter)
        print(to_pretty_string(data) if len(data) else "(not configured)\n")


def latest_backup(backup_dir: str) -> str:
    files = sorted(glob.glob(os.path.join(backup_dir, "*.xml")), key=os.path.getmtime)
    if not files:
        raise FileNotFoundError(f"No backups found in {backup_dir}/")
    return files[-1]


def print_summary(report) -> None:
    good = (SUCCESS, RESTORED)
    color = GREEN if report.status in good else YELLOW if report.status == ROLLED_BACK else RED
    print()
    print(f"{BOLD}{'=' * 60}{RESET}")
    print(f"{BOLD}Run {report.run_id}  ->  {color}{report.status}{RESET}")
    print(f"{'=' * 60}")
    print(f"Backup file      : {report.backup_file or 'n/a'}")
    if report.scenario != "restore":
        print(f"Changes applied  : {', '.join(report.applied) or 'none'}")
    if report.failed_change:
        print(f"Failed change    : {RED}{report.failed_change}{RESET}")
    if report.error:
        print(f"Error            : {report.error}")
    for step in report.rollback_details:
        print(f"Rollback         : {step}")
    if report.rollback_verified is not None:
        verdict = f"{GREEN}matches backup{RESET}" if report.rollback_verified else f"{RED}DOES NOT match backup{RESET}"
        print(f"Verification     : {verdict}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Automated Network Change Rollback Tool")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--scenario", choices=sorted(SCENARIOS), help="which 3 changes to apply")
    action.add_argument("--check", action="store_true", help="test the NETCONF connection and show current state")
    action.add_argument("--restore", metavar="BACKUP", help="restore our managed sections from a backup file (or 'latest')")
    action.add_argument("--list-scenarios", action="store_true", help="list available scenarios")
    action.add_argument("--test-webex", action="store_true", help="send a test message to the Webex room")
    action.add_argument("--list-rooms", action="store_true", help="list Webex rooms and their IDs")
    parser.add_argument("--rollback-mode", choices=["undo", "full"], default="undo",
                        help="undo = restore only touched sections (default); "
                             "full = replace whole config from backup (NOT for shared sandboxes)")
    parser.add_argument("--env-file", default=".env", help="path to the settings file (default .env)")
    return parser.parse_args(argv)


def run_webex_command(args) -> int:
    token, room_id = load_webex_settings(args.env_file)
    notifier = WebexNotifier(token, room_id)
    if args.list_rooms:
        try:
            rooms = notifier.list_rooms()
        except Exception as exc:
            print(f"{RED}Could not list rooms: {exc}{RESET}")
            return 1
        for title, rid in rooms:
            print(f"{BOLD}{title}{RESET}\n    {rid}")
        print(f"\nCopy the ID of your team room into WEBEX_ROOM_ID in {args.env_file}")
        return 0
    ok = notifier.send_markdown("👋 Test message from the **Network Change Rollback Tool**")
    print(f"{GREEN}Webex message sent{RESET}" if ok else f"{RED}Webex message failed - check token/room ID{RESET}")
    return 0 if ok else 1


def main(argv=None) -> int:
    args = parse_args(argv)

    if args.list_scenarios:
        for name, text in SCENARIOS.items():
            print(f"  {BOLD}{name:<14}{RESET} {text}")
        return 0

    if args.list_rooms or args.test_webex:
        return run_webex_command(args)

    if not (args.check or args.scenario or args.restore):
        print("Nothing to do. Use --scenario, --check, --restore, --test-webex or --list-scenarios (see --help).")
        return 2

    try:
        settings = load_settings(args.env_file)
    except ValueError as exc:
        print(f"{RED}{exc}{RESET}")
        return 2
    setup_logging(settings.log_dir)
    notifier = WebexNotifier(settings.webex_token, settings.webex_room_id)

    backup_path = None
    if args.restore:
        try:
            backup_path = latest_backup(settings.backup_dir) if args.restore == "latest" else args.restore
            backup = BackupStore.load(backup_path)
        except Exception as exc:  # missing file or invalid XML
            print(f"{RED}Cannot read backup: {exc}{RESET}")
            return 2

    device = NetconfDevice(settings.host, settings.port, settings.username, settings.password)
    try:
        with device:
            if args.check:
                print(f"{GREEN}Connected to {settings.host}:{settings.port} over NETCONF{RESET}")
                print(f"Lab settings: Loopback{settings.lab.loopback_base}-{settings.lab.loopback_base + 2}, "
                      f"net ID {settings.lab.net_id}, tag '{settings.lab.tag}'\n")
                show_state(device, settings.lab)
                return 0

            manager = ChangeManager(
                device,
                BackupStore(settings.backup_dir),
                notifier=notifier,
                incident_log=IncidentLog(settings.log_dir),
                rollback_mode=args.rollback_mode,
            )
            if args.restore:
                report = manager.restore_from_backup(backup, all_managed_changes(settings.lab), backup_path)
            else:
                report = manager.run(build_scenario(args.scenario, settings.lab), scenario=args.scenario)
    except DeviceConnectionError as exc:
        print(f"{RED}{exc}{RESET}")
        notifier.send_markdown(f"🚨 **Rollback Tool could not reach {settings.host}**\n\n`{exc}`")
        return 1

    print_summary(report)
    return 0 if report.status in (SUCCESS, RESTORED) else 1


if __name__ == "__main__":
    sys.exit(main())
