import tempfile
import unittest
from unittest import mock

from rollback_tool.backup import BackupStore
from rollback_tool.changes import banner_change, build_scenario, loopback_change
from rollback_tool.engine import (
    BACKUP_FAILED, ROLLBACK_FAILED, ROLLED_BACK, SUCCESS, ChangeManager,
)
from rollback_tool.incident_log import IncidentLog
from rollback_tool.xml_utils import IOS_NS, NC_NS, normalize

from tests.fake_device import FakeDevice

CONFIG_WITH_BANNER = f"""
<data xmlns="{NC_NS}">
  <native xmlns="{IOS_NS}">
    <hostname>CSR1kv</hostname>
    <banner><motd><banner>Original banner</banner></motd></banner>
  </native>
</data>
"""


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.notifier = mock.Mock()

    def make_manager(self, device, mode="undo"):
        return ChangeManager(
            device,
            BackupStore(self.tmp.name),
            notifier=self.notifier,
            incident_log=IncidentLog(self.tmp.name),
            rollback_mode=mode,
        )

    def assertConfigEqual(self, a, b):
        self.assertEqual(normalize(a), normalize(b))


class SuccessfulRunTests(EngineTestCase):
    def test_all_three_changes_are_applied(self):
        device = FakeDevice()
        report = self.make_manager(device).run(build_scenario("success"), "success")

        self.assertEqual(report.status, SUCCESS)
        self.assertEqual(len(report.applied), 3)
        self.assertIsNone(report.rollback_verified)
        running = device.get_running()
        self.assertIsNotNone(running.find(f".//{{{IOS_NS}}}Loopback"))
        self.assertIsNotNone(running.find(f".//{{{IOS_NS}}}motd"))
        self.assertIsNotNone(running.find(f".//{{{IOS_NS}}}ip-route-interface-forwarding-list"))

    def test_backup_file_is_written_before_changes(self):
        device = FakeDevice()
        original = device.get_running()
        report = self.make_manager(device).run(build_scenario("success"))
        self.assertConfigEqual(BackupStore.load(report.backup_file), original)

    def test_webex_notified_once_per_run(self):
        self.make_manager(FakeDevice()).run(build_scenario("success"))
        self.notifier.send_markdown.assert_called_once()
        self.assertIn("successfully", self.notifier.send_markdown.call_args[0][0])


class RollbackTests(EngineTestCase):
    def test_invalid_mask_triggers_rollback_to_original(self):
        device = FakeDevice()
        original = device.get_running()
        report = self.make_manager(device).run(build_scenario("invalid-mask"), "invalid-mask")

        self.assertEqual(report.status, ROLLED_BACK)
        self.assertTrue(report.rollback_verified)
        self.assertEqual(report.failed_change, "Loopback811")
        self.assertIn("Bad mask", report.error)
        self.assertConfigEqual(device.get_running(), original)

    def test_overlapping_ip_triggers_rollback(self):
        device = FakeDevice()
        original = device.get_running()
        report = self.make_manager(device).run(build_scenario("overlap"))
        self.assertEqual(report.status, ROLLED_BACK)
        self.assertConfigEqual(device.get_running(), original)

    def test_rollback_restores_pre_existing_value(self):
        device = FakeDevice(CONFIG_WITH_BANNER)
        original = device.get_running()
        changes = [
            banner_change("New banner"),
            loopback_change(5, "10.5.5.5", "255.255.255.255", "ok"),
            loopback_change(6, "10.6.6.6", "255.0.255.0", "bad"),
        ]
        report = self.make_manager(device).run(changes)

        self.assertEqual(report.status, ROLLED_BACK)
        self.assertIn("MOTD banner: restored original", report.rollback_details)
        self.assertIn("Loopback5: removed", report.rollback_details)
        self.assertConfigEqual(device.get_running(), original)

    def test_rollback_runs_in_reverse_order(self):
        device = FakeDevice()
        report = self.make_manager(device).run(build_scenario("invalid-mask"))
        names = [step.split(":")[0] for step in report.rollback_details]
        self.assertEqual(names, ["Loopback811", "MOTD banner", "Loopback810"])

    def test_verification_failure_triggers_rollback(self):
        device = FakeDevice()
        original = device.get_running()
        bad = loopback_change(7, "10.7.7.7", "255.255.255.255", "x")
        bad.expected = {".//ios:Loopback[ios:name='7']/ios:description": "something else"}
        report = self.make_manager(device).run([build_scenario("success")[0], bad])

        self.assertEqual(report.status, ROLLED_BACK)
        self.assertIn("expected 'something else'", report.error)
        self.assertConfigEqual(device.get_running(), original)

    def test_full_mode_restores_entire_backup(self):
        device = FakeDevice(CONFIG_WITH_BANNER)
        original = device.get_running()
        report = self.make_manager(device, mode="full").run(build_scenario("invalid-mask"))

        self.assertEqual(report.status, ROLLED_BACK)
        self.assertEqual(report.rollback_details, ["Restored full running-config from backup"])
        self.assertConfigEqual(device.get_running(), original)

    def test_failed_rollback_is_reported_as_critical(self):
        # Edits: 1-2 succeed, 3 is the bad change, 4 is the first rollback step -> fail it
        device = FakeDevice(fail_on_edit=4)
        report = self.make_manager(device).run(build_scenario("invalid-mask"))

        self.assertEqual(report.status, ROLLBACK_FAILED)
        self.assertFalse(report.rollback_verified)
        self.assertIn("CRITICAL", self.notifier.send_markdown.call_args[0][0])

    def test_incident_is_logged_locally(self):
        manager = self.make_manager(FakeDevice())
        manager.run(build_scenario("overlap"))
        with open(manager.incident_log.path, encoding="utf-8") as handle:
            self.assertIn('"status": "ROLLED_BACK"', handle.read())


class BackupFailureTests(EngineTestCase):
    def test_no_changes_made_if_backup_fails(self):
        device = mock.Mock(host="r1")
        device.get_running.side_effect = ConnectionError("timed out")
        report = self.make_manager(device).run(build_scenario("success"))

        self.assertEqual(report.status, BACKUP_FAILED)
        device.edit_running.assert_not_called()


if __name__ == "__main__":
    unittest.main()
