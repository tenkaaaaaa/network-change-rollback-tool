import os
import unittest
from unittest import mock

from rollback_tool.config import load_settings

BASE_ENV = {
    "DEVICE_HOST": "devnetsandboxiosxec8k.cisco.com",
    "DEVICE_USERNAME": "user",
    "DEVICE_PASSWORD": "pw",
}


class LoadSettingsTests(unittest.TestCase):
    def load(self, env):
        with mock.patch.dict(os.environ, env, clear=True):
            return load_settings(env_file="does-not-exist.env")

    def test_defaults(self):
        s = self.load(BASE_ENV)
        self.assertEqual(s.port, 830)
        self.assertEqual(s.lab.loopback_base, 810)
        self.assertIsNone(s.webex_token)

    def test_lab_values_from_env(self):
        s = self.load({**BASE_ENV, "LAB_LOOPBACK_BASE": "1234", "LAB_NET_ID": "42", "LAB_TAG": "G5"})
        self.assertEqual((s.lab.loopback_base, s.lab.net_id, s.lab.tag), (1234, 42, "G5"))

    def test_missing_required_values(self):
        with self.assertRaises(ValueError) as ctx:
            self.load({"DEVICE_HOST": "x"})
        self.assertIn("DEVICE_USERNAME", str(ctx.exception))

    def test_bad_number(self):
        with self.assertRaises(ValueError):
            self.load({**BASE_ENV, "LAB_NET_ID": "abc"})


if __name__ == "__main__":
    unittest.main()
