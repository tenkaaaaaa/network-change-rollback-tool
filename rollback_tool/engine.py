"""The core workflow: backup -> apply 3 changes -> verify -> rollback on failure.

Rollback strategy
-----------------
Before each change, the engine takes a *snapshot* of the exact part of the
config that the change touches. If anything fails, changes are undone in
reverse order:

  * if the element existed before   -> push the snapshot back with
                                        nc:operation="replace"
  * if the element did not exist    -> remove it (nc:operation="remove")

After rolling back, each touched section is fetched again and compared
with its snapshot. Only when every section matches is the rollback
reported as verified.

Mode "full" instead pushes the whole saved backup with
<native nc:operation="replace">, which restores everything at once.
"""

import copy
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from lxml import etree

from .changes import ConfigChange
from .xml_utils import NC_NS, NC_OPERATION, NSMAP, normalize

log = logging.getLogger(__name__)

SUCCESS = "SUCCESS"
ROLLED_BACK = "ROLLED_BACK"
ROLLBACK_FAILED = "ROLLBACK_FAILED"
BACKUP_FAILED = "BACKUP_FAILED"
RESTORED = "RESTORED"
RESTORE_FAILED = "RESTORE_FAILED"


@dataclass
class RunReport:
    run_id: str
    device: str
    scenario: str
    started: str
    finished: str = ""
    status: str = ""
    backup_file: str = ""
    applied: List[str] = field(default_factory=list)
    failed_change: Optional[str] = None
    error: Optional[str] = None
    rollback_details: List[str] = field(default_factory=list)
    rollback_verified: Optional[bool] = None


@dataclass
class _Touched:
    change: ConfigChange
    snapshot: etree._Element  # <data> returned by the snapshot filter


class ChangeVerificationError(Exception):
    """A change was accepted by the device but is not in the running-config."""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _find(data: etree._Element, xpath: str):
    found = data.xpath(xpath, namespaces=NSMAP)
    return found[0] if found else None


def build_restore_xml(snapshot: etree._Element, target_xpath: str) -> Optional[str]:
    """Turn a snapshot <data> into a <config> that replaces the target element.

    Returns None if the target did not exist when the snapshot was taken.
    """
    config = copy.deepcopy(snapshot)
    target = _find(config, target_xpath)
    if target is None:
        return None
    target.set(NC_OPERATION, "replace")
    config.tag = f"{{{NC_NS}}}config"
    return etree.tostring(config, encoding="unicode")


def build_full_restore_xml(backup: etree._Element) -> str:
    """Wrap a full backup so the whole native config is replaced."""
    config = etree.Element(f"{{{NC_NS}}}config", nsmap={"nc": NC_NS})
    for child in backup:
        clone = copy.deepcopy(child)
        clone.set(NC_OPERATION, "replace")
        config.append(clone)
    return etree.tostring(config, encoding="unicode")


def extract_subtree(data: etree._Element, xpath: str) -> Optional[etree._Element]:
    """Copy just one element (plus its parent containers) out of a full config.

    Returns a <data> tree shaped like a subtree-filter reply, or None if
    the element is not in the config.
    """
    target = _find(data, xpath)
    if target is None:
        return None
    node = copy.deepcopy(target)
    parent = target.getparent()
    while parent is not None:
        shell = etree.Element(parent.tag, nsmap=parent.nsmap)
        shell.append(node)
        node = shell
        parent = parent.getparent()
    return node


class ChangeManager:
    def __init__(self, device, backup_store, notifier=None, incident_log=None,
                 rollback_mode: str = "undo"):
        if rollback_mode not in ("undo", "full"):
            raise ValueError("rollback_mode must be 'undo' or 'full'")
        self.device = device
        self.backup_store = backup_store
        self.notifier = notifier
        self.incident_log = incident_log
        self.rollback_mode = rollback_mode

    # ------------------------------------------------------------------ run
    def run(self, changes: List[ConfigChange], scenario: str = "custom") -> RunReport:
        report = RunReport(
            run_id=datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6],
            device=getattr(self.device, "host", "device"),
            scenario=scenario,
            started=_now(),
        )

        # Step 1: full backup. If this fails we must not touch the device.
        try:
            backup = self.device.get_running()
            report.backup_file = self.backup_store.save(backup, report.device, report.run_id)
            log.info("Backup saved to %s", report.backup_file)
        except Exception as exc:
            report.status = BACKUP_FAILED
            report.error = str(exc)
            return self._finish(report)

        # Step 2: apply each change, snapshotting first and verifying after.
        touched: List[_Touched] = []
        for number, change in enumerate(changes, start=1):
            log.info("Change %d/%d: %s", number, len(changes), change.description)
            try:
                snapshot = self.device.get_running(change.snapshot_filter)
                touched.append(_Touched(change, snapshot))
                self.device.edit_running(change.apply_xml)
                self._verify_change(change)
                report.applied.append(change.name)
            except Exception as exc:
                log.error("Change '%s' failed: %s", change.name, exc)
                report.failed_change = change.name
                report.error = _short_error(exc)
                verified = self._rollback(touched, backup, report)
                report.status = ROLLED_BACK if verified else ROLLBACK_FAILED
                return self._finish(report)

        report.status = SUCCESS
        return self._finish(report)

    # ------------------------------------------------------------ restore
    def restore_from_backup(self, backup: etree._Element, changes: List[ConfigChange],
                            backup_file: str = "") -> RunReport:
        """Put the sections these changes touch back to how they are in a backup.

        Only those sections are touched (never a full-config replace), so
        other people's work on a shared sandbox is left alone.
        """
        report = RunReport(
            run_id=datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6],
            device=getattr(self.device, "host", "device"),
            scenario="restore",
            started=_now(),
            backup_file=backup_file,
        )
        touched = []
        for change in changes:
            snapshot = extract_subtree(backup, change.target_xpath)
            if snapshot is None:  # section was absent in the backup -> remove it
                snapshot = etree.Element(f"{{{NC_NS}}}data")
            touched.append(_Touched(change, snapshot))
        verified = self._rollback(touched, backup, report, mode="undo")
        report.status = RESTORED if verified else RESTORE_FAILED
        return self._finish(report)

    # ------------------------------------------------------------- verify
    def _verify_change(self, change: ConfigChange) -> None:
        data = self.device.get_running(change.snapshot_filter)
        for xpath, expected in change.expected.items():
            values = [el.text for el in data.xpath(xpath, namespaces=NSMAP)]
            if expected not in values:
                raise ChangeVerificationError(
                    f"{change.name}: expected '{expected}' at {xpath}, found {values or 'nothing'}"
                )

    # ----------------------------------------------------------- rollback
    def _rollback(self, touched: List[_Touched], backup, report: RunReport,
                  mode: Optional[str] = None) -> bool:
        mode = mode or self.rollback_mode
        log.warning("Starting rollback (%s mode) of %d change(s)", mode, len(touched))
        all_steps_ok = True

        if mode == "full":
            try:
                self.device.edit_running(build_full_restore_xml(backup))
                report.rollback_details.append("Restored full running-config from backup")
            except Exception as exc:
                all_steps_ok = False
                report.rollback_details.append(f"Full restore FAILED: {_short_error(exc)}")
        else:
            for item in reversed(touched):
                restore = build_restore_xml(item.snapshot, item.change.target_xpath)
                payload, action = (
                    (restore, "restored original") if restore
                    else (item.change.remove_xml, "removed")
                )
                try:
                    self.device.edit_running(payload)
                    report.rollback_details.append(f"{item.change.name}: {action}")
                except Exception as exc:
                    all_steps_ok = False
                    report.rollback_details.append(
                        f"{item.change.name}: rollback FAILED - {_short_error(exc)}"
                    )

        report.rollback_verified = all_steps_ok and self._verify_rollback(touched, report)
        return report.rollback_verified

    def _verify_rollback(self, touched: List[_Touched], report: RunReport) -> bool:
        ok = True
        for item in touched:
            try:
                current = self.device.get_running(item.change.snapshot_filter)
            except Exception as exc:
                report.rollback_details.append(f"{item.change.name}: could not verify - {exc}")
                ok = False
                continue
            before = _find(item.snapshot, item.change.target_xpath)
            after = _find(current, item.change.target_xpath)
            if normalize(before) != normalize(after):
                report.rollback_details.append(f"{item.change.name}: does NOT match backup")
                ok = False
        return ok

    # ------------------------------------------------------------- finish
    def _finish(self, report: RunReport) -> RunReport:
        report.finished = _now()
        log.info("Run %s finished with status %s", report.run_id, report.status)
        if self.incident_log is not None:
            self.incident_log.record(report)
        if self.notifier is not None:
            from .webex_notifier import format_report
            self.notifier.send_markdown(format_report(report))
        return report


def _short_error(exc: Exception) -> str:
    """Device errors can be long; keep the first meaningful line.

    ncclient's RPCError prints as a dict, so use its tag/message instead.
    """
    tag, message = getattr(exc, "tag", None), getattr(exc, "message", None)
    if message and message.strip():
        text = message.strip()
    elif tag:
        text = f"NETCONF error: {tag}"
    else:
        text = str(exc).strip() or exc.__class__.__name__
    first_line = text.splitlines()[0]
    return first_line[:300]
