import unittest
from datetime import datetime, timezone

from beatbridge.notifier import format_sync_summary, local_timestamp
from beatbridge.scheduled import (
    QUOTA_REASON,
    mirror_failure_summary,
    quota_cooldown_until,
    quota_reset_after,
)


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


class ScheduledNotificationTests(unittest.TestCase):
    def plan(self):
        return {
            "entries": [
                {"status": "liked", "liked_at": "2026-11-24T12:25:00+00:00"},
                {"status": "liked", "liked_at": "2026-11-25T12:25:10+00:00"},
                {"status": "pending"},
                {"status": "pending"},
            ],
            "summary": {"stopped_reason": QUOTA_REASON, "stopped_at": "2026-11-25T12:26:27+00:00"},
        }

    def test_quota_alert_shows_run_progress_and_resumable_queue(self):
        summary = mirror_failure_summary(self.plan(), utc("2026-11-25T12:25:01"),
            utc("2026-11-25T12:26:28"), "source", "target")
        self.assertTrue(summary["paused"])
        self.assertFalse(summary["failed"])
        self.assertEqual(summary["workflows"][0]["processed"], 1)
        self.assertEqual(summary["workflows"][0]["pending"], 2)
        text = format_sync_summary(summary)
        self.assertIn("sync paused", text)
        self.assertIn("synced 1 item(s); 2 queued", text)
        self.assertIn("2026-11-26 13:00:00 UTC+05:00", text)
        self.assertNotIn("failed before completing", text)

    def test_stale_quota_marker_does_not_hide_new_auth_failure(self):
        summary = mirror_failure_summary(self.plan(), utc("2026-11-26T12:25:01"),
            utc("2026-11-26T12:25:04"), "source", "target")
        self.assertFalse(summary["paused"])
        self.assertTrue(summary["failed"])
        self.assertNotIn("retry_after", summary)
        self.assertIn("scheduled.log", summary["reason"])

    def test_cooldown_expires_at_pacific_midnight(self):
        self.assertEqual(quota_cooldown_until(self.plan(), utc("2026-11-26T00:25:00")), utc("2026-11-26T08:00:00"))
        self.assertIsNone(quota_cooldown_until(self.plan(), utc("2026-11-26T08:00:00")))
        plan = self.plan()
        plan["entries"] = [{"status": "liked"}]
        self.assertIsNone(quota_cooldown_until(plan, utc("2026-11-25T13:00:00")))

    def test_reset_handles_daylight_saving_and_notifications_use_tashkent(self):
        self.assertEqual(quota_reset_after(utc("2026-07-01T12:00:00")), utc("2026-07-02T07:00:00"))
        self.assertEqual(local_timestamp(utc("2026-11-25T12:26:28")), "2026-11-25 17:26:28 UTC+05:00")


if __name__ == "__main__":
    unittest.main()
