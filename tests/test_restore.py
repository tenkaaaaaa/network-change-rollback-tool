import tempfile
import unittest
from unittest import mock

from rollback_tool.backup import BackupStore
from rollback_tool.changes import LabParams, all_managed_changes, build_scenario
from rollback_tool.engine import RESTORED, SUCCESS, ChangeManager, extract_subtree
from rollback_tool.xml_utils import IOS_NS, normalize

from tests.fake_device import FakeDevice
from tests.test_engine import CONFIG_WITH_BANNER


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def make_manager(self, device):
        return ChangeManager(device, BackupStore(self.tmp.name), notifier=mock.Mock())

    def test_restore_undoes_a_successful_run(self):
        device = FakeDevice(CONFIG_WITH_BANNER)
        original = device.get_running()
        manager = self.make_manager(device)
        run = manager.run(build_scenario("success"))
        self.assertEqual(run.status, SUCCESS)

        backup = BackupStore.load(run.backup_file)
        report = manager.restore_from_backup(backup, all_managed_changes(), run.backup_file)

        self.assertEqual(report.status, RESTORED)
        self.assertEqual(normalize(device.get_running()), normalize(original))

    def test_restore_leaves_other_peoples_config_alone(self):
        device = FakeDevice()
        manager = self.make_manager(device)
        run = manager.run(build_scenario("success"))
        # someone else changes the hostname on the shared sandbox afterwards
        device.edit_running(
            f'<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">'
            f'<native xmlns="{IOS_NS}"><hostname>SomeoneElse</hostname></native></config>'
        )
        manager.restore_from_backup(BackupStore.load(run.backup_file), all_managed_changes())
        self.assertEqual(device.get_running().findtext(f".//{{{IOS_NS}}}hostname"), "SomeoneElse")

    def test_extract_subtree_keeps_only_target_and_parents(self):
        device = FakeDevice(CONFIG_WITH_BANNER)
        data = device.get_running()
        sub = extract_subtree(data, ".//ios:banner/ios:motd")
        self.assertIsNone(sub.find(f".//{{{IOS_NS}}}hostname"))
        self.assertEqual(sub.findtext(f".//{{{IOS_NS}}}motd/{{{IOS_NS}}}banner"), "Original banner")
        self.assertIsNone(extract_subtree(data, ".//ios:Loopback"))


class LabParamsTests(unittest.TestCase):
    def test_changes_use_team_specific_numbers(self):
        changes = build_scenario("success", LabParams(loopback_base=500, net_id=55, tag="T"))
        self.assertEqual(changes[0].name, "Loopback500")
        self.assertIn("10.55.0.1", changes[0].apply_xml)
        self.assertIn("192.168.55.0", changes[2].apply_xml)

    def test_invalid_net_id_rejected(self):
        with self.assertRaises(ValueError):
            LabParams(net_id=300)

    def test_special_characters_are_escaped(self):
        change = build_scenario("success", LabParams(tag="R&D <team>"))[1]
        self.assertIn("R&amp;D &lt;team&gt;", change.apply_xml)

    def test_all_managed_changes_has_no_duplicates(self):
        names = [c.name for c in all_managed_changes()]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), 5)


if __name__ == "__main__":
    unittest.main()
