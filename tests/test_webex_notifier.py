import unittest
from unittest import mock

import requests

from rollback_tool.engine import RunReport
from rollback_tool.webex_notifier import WEBEX_MESSAGES_URL, WebexNotifier, format_report


class WebexNotifierTests(unittest.TestCase):
    def test_posts_markdown_with_bearer_token_over_https(self):
        session = mock.Mock()
        notifier = WebexNotifier("TOKEN123", "ROOM456", session=session)

        self.assertTrue(notifier.send_markdown("hello"))
        url = session.post.call_args[0][0]
        kwargs = session.post.call_args[1]
        self.assertEqual(url, WEBEX_MESSAGES_URL)
        self.assertTrue(url.startswith("https://"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer TOKEN123")
        self.assertEqual(kwargs["json"], {"roomId": "ROOM456", "markdown": "hello"})

    def test_disabled_without_token(self):
        session = mock.Mock()
        notifier = WebexNotifier(None, "ROOM", session=session)
        self.assertFalse(notifier.send_markdown("hello"))
        session.post.assert_not_called()

    def test_http_error_returns_false_instead_of_raising(self):
        session = mock.Mock()
        session.post.return_value.raise_for_status.side_effect = requests.HTTPError("401")
        notifier = WebexNotifier("bad", "ROOM", session=session)
        self.assertFalse(notifier.send_markdown("hello"))


class ListRoomsTests(unittest.TestCase):
    def test_returns_titles_and_ids(self):
        session = mock.Mock()
        session.get.return_value.json.return_value = {
            "items": [{"title": "Team Room", "id": "abc"}, {"title": "Other", "id": "def"}]
        }
        rooms = WebexNotifier("TOKEN", None, session=session).list_rooms()
        self.assertEqual(rooms, [("Team Room", "abc"), ("Other", "def")])

    def test_requires_token(self):
        with self.assertRaises(ValueError):
            WebexNotifier(None, None).list_rooms()


class FormatReportTests(unittest.TestCase):
    def test_incident_message_contains_key_details(self):
        report = RunReport(
            run_id="r1", device="10.0.0.1", scenario="invalid-mask", started="t0",
            finished="t1", status="ROLLED_BACK", backup_file="backups/x.xml",
            applied=["Loopback100"], failed_change="Loopback101", error="Bad mask",
            rollback_details=["Loopback100: removed"], rollback_verified=True,
        )
        text = format_report(report)
        for expected in ("INCIDENT", "10.0.0.1", "Loopback101", "Bad mask",
                         "Loopback100: removed", "matches the backup"):
            self.assertIn(expected, text)


if __name__ == "__main__":
    unittest.main()
