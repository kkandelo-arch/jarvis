import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import send_push


class SendPushTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sub_file = os.path.join(self._tmp.name, "push_subscription.json")
        self.sample_sub = {
            "endpoint": "https://push.example.test/sub/1",
            "keys": {"p256dh": "k1", "auth": "k2"},
        }
        with open(self.sub_file, "w", encoding="utf-8") as f:
            json.dump(self.sample_sub, f)

    def tearDown(self):
        self._tmp.cleanup()

    def test_default_ttl_and_timeout_applied(self):
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:test@example.com"}),              mock.patch.object(send_push, "webpush", return_value=None) as mock_wp:
            ok = send_push.send_notification("제목", "본문")
        self.assertTrue(ok)
        mock_wp.assert_called_once()
        kwargs = mock_wp.call_args.kwargs
        self.assertEqual(kwargs["ttl"], 86400)
        self.assertEqual(kwargs["timeout"], 15)
        self.assertEqual(kwargs["subscription_info"], self.sample_sub)
        payload = json.loads(kwargs["data"])
        self.assertEqual(payload["title"], "제목")
        self.assertEqual(payload["body"], "본문")

    def test_custom_ttl_and_timeout_passed(self):
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:test@example.com"}),              mock.patch.object(send_push, "webpush", return_value=None) as mock_wp:
            ok = send_push.send_notification("T", "B", url="https://example.test", icon="icon.png", ttl=3600, timeout=7)
        self.assertTrue(ok)
        kwargs = mock_wp.call_args.kwargs
        self.assertEqual(kwargs["ttl"], 3600)
        self.assertEqual(kwargs["timeout"], 7)
        payload = json.loads(kwargs["data"])
        self.assertEqual(payload["url"], "https://example.test")
        self.assertEqual(payload["icon"], "icon.png")

    def test_negative_ttl_clamped_to_zero_and_invalid_timeout_clamped(self):
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:test@example.com"}),              mock.patch.object(send_push, "webpush", return_value=None) as mock_wp:
            ok = send_push.send_notification("T", "B", ttl=-120, timeout=0)
        self.assertTrue(ok)
        self.assertEqual(mock_wp.call_args.kwargs["ttl"], 0)
        self.assertEqual(mock_wp.call_args.kwargs["timeout"], 1)

    def test_missing_subscription_returns_false_without_calling_webpush(self):
        missing = os.path.join(self._tmp.name, "missing.json")
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", missing),              mock.patch.object(send_push, "webpush") as mock_wp:
            ok = send_push.send_notification("T", "B")
        self.assertFalse(ok)
        mock_wp.assert_not_called()

    def test_missing_vapid_env_returns_false(self):
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "", "VAPID_SUBJECT": ""}),              mock.patch.object(send_push, "webpush") as mock_wp:
            ok = send_push.send_notification("T", "B")
        self.assertFalse(ok)
        mock_wp.assert_not_called()

    def test_expired_subscription_410_returns_false(self):
        err = send_push.WebPushException("expired", response=SimpleNamespace(status_code=410))
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:test@example.com"}),              mock.patch.object(send_push, "webpush", side_effect=err):
            ok = send_push.send_notification("T", "B")
        self.assertFalse(ok)

    def test_unexpected_exception_does_not_propagate(self):
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:test@example.com"}),              mock.patch.object(send_push, "webpush", side_effect=RuntimeError("network down")):
            ok = send_push.send_notification("T", "B")
        self.assertFalse(ok)

    def test_missing_pywebpush_returns_false(self):
        with mock.patch.object(send_push, "SUBSCRIPTION_FILE", self.sub_file),              mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "priv", "VAPID_SUBJECT": "mailto:test@example.com"}),              mock.patch.object(send_push, "webpush", None):
            ok = send_push.send_notification("T", "B")
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
