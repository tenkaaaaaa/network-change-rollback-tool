import unittest
from unittest import mock

from rollback_tool.netconf_client import DeviceConnectionError, NetconfDevice
from rollback_tool.xml_utils import IOS_NS, NC_NS

REPLY = f"""<rpc-reply xmlns="{NC_NS}" message-id="1">
  <data><native xmlns="{IOS_NS}"><hostname>R1</hostname></native></data>
</rpc-reply>"""


class NetconfDeviceTests(unittest.TestCase):
    def make_device(self, mgr=None):
        connect = mock.Mock(return_value=mgr or mock.Mock())
        return NetconfDevice("10.0.0.1", 830, "admin", "pw", connect=connect), connect

    def test_connects_with_iosxe_params(self):
        device, connect = self.make_device()
        with device:
            pass
        kwargs = connect.call_args[1]
        self.assertEqual(kwargs["host"], "10.0.0.1")
        self.assertEqual(kwargs["port"], 830)
        self.assertEqual(kwargs["device_params"], {"name": "iosxe"})

    def test_get_running_returns_data_element(self):
        mgr = mock.Mock()
        mgr.get_config.return_value.xml = REPLY
        device, _ = self.make_device(mgr)
        with device:
            data = device.get_running("<native/>")
        self.assertEqual(data.findtext(f".//{{{IOS_NS}}}hostname"), "R1")
        mgr.get_config.assert_called_once_with(source="running", filter=("subtree", "<native/>"))

    def test_edit_running_targets_running_datastore(self):
        mgr = mock.Mock()
        device, _ = self.make_device(mgr)
        with device:
            device.edit_running("<config/>")
        mgr.edit_config.assert_called_once_with(target="running", config="<config/>")

    def test_edit_retries_while_device_holds_lock(self):
        # Real IOS XE behaviour: after a rejected change the datastore is
        # locked by session 0 for a few seconds.
        locked = Exception("locked")
        locked.tag = "in-use"
        mgr = mock.Mock()
        mgr.edit_config.side_effect = [locked, locked, None]
        sleep = mock.Mock()
        device = NetconfDevice("h", 830, "u", "p", connect=mock.Mock(return_value=mgr), sleep=sleep)
        with device:
            device.edit_running("<config/>")
        self.assertEqual(mgr.edit_config.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_edit_gives_up_after_retry_window(self):
        locked = Exception("locked")
        locked.tag = "in-use"
        mgr = mock.Mock()
        mgr.edit_config.side_effect = locked
        device = NetconfDevice("h", 830, "u", "p", connect=mock.Mock(return_value=mgr),
                               lock_retry_seconds=9, lock_retry_interval=3, sleep=mock.Mock())
        with device:
            with self.assertRaises(Exception):
                device.edit_running("<config/>")
        self.assertEqual(mgr.edit_config.call_count, 4)  # first try + 3 retries

    def test_other_errors_are_not_retried(self):
        bad = Exception("bad value")
        bad.tag = "invalid-value"
        mgr = mock.Mock()
        mgr.edit_config.side_effect = bad
        sleep = mock.Mock()
        device = NetconfDevice("h", 830, "u", "p", connect=mock.Mock(return_value=mgr), sleep=sleep)
        with device:
            with self.assertRaises(Exception):
                device.edit_running("<config/>")
        sleep.assert_not_called()

    def test_session_closed_on_exit(self):
        mgr = mock.Mock()
        device, _ = self.make_device(mgr)
        with device:
            pass
        mgr.close_session.assert_called_once()

    def test_connection_failure_is_wrapped(self):
        connect = mock.Mock(side_effect=OSError("refused"))
        device = NetconfDevice("10.0.0.1", 830, "a", "b", connect=connect)
        with self.assertRaises(DeviceConnectionError):
            with device:
                pass


if __name__ == "__main__":
    unittest.main()
