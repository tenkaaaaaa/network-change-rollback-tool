import unittest

from rollback_tool.changes import SCENARIOS, build_scenario, loopback_change
from rollback_tool.xml_utils import IOS_NS, NC_NS, NC_OPERATION, parse


class ChangePayloadTests(unittest.TestCase):
    def test_every_scenario_has_exactly_three_changes(self):
        for name in SCENARIOS:
            self.assertEqual(len(build_scenario(name)), 3, name)

    def test_payloads_are_well_formed_config_elements(self):
        for change in build_scenario("success"):
            root = parse(change.apply_xml)
            self.assertEqual(root.tag, f"{{{NC_NS}}}config")
            self.assertEqual(root[0].tag, f"{{{IOS_NS}}}native")
            parse(change.snapshot_filter)  # must not raise

    def test_remove_payload_uses_remove_operation(self):
        change = loopback_change(9, "10.9.9.9", "255.255.255.255", "t")
        ops = [el.get(NC_OPERATION) for el in parse(change.remove_xml).iter()]
        self.assertIn("remove", ops)

    def test_unknown_scenario_raises(self):
        with self.assertRaises(ValueError):
            build_scenario("does-not-exist")


if __name__ == "__main__":
    unittest.main()
