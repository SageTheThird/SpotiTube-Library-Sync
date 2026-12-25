import unittest
from datetime import datetime, timedelta, timezone
from beatbridge.curation_preview import inventory, select

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)


def source(profile, records, age=1, platform="youtube"):
    return {"name": "fixture", "kind": "test", "profile": profile,
            "platform": platform, "observed_at": (NOW - timedelta(days=age)).isoformat(),
            "records": records}


def track(i, channel="A"):
    return {"id": str(i), "title": f"Fixture {i}", "channel_title": channel}


class CurationPreviewTests(unittest.TestCase):
    def test_profiles_and_platforms_are_separate_and_old_sources_excluded(self):
        snapshot = {"schema_version": 1, "sources": [
            source("a", [track(1), track(1), track(2)]),
            source("a", [track(3)], age=30),
            source("b", [track(4)]),
            source("a", [track(5)], platform="spotify"),
            source("a", [{"id": "6", "title": "Private video"}]),
        ]}
        items, coverage = inventory(snapshot, "a", NOW)
        self.assertEqual(set(items), {"1", "2"})
        self.assertEqual(sum(x["eligible"] for x in coverage), 2)

    def test_selection_is_deterministic_and_caps_channel_and_exclusions(self):
        items, _ = inventory({"schema_version": 1, "sources": [
            source("a", [track(i, str(i // 4)) for i in range(24)])
        ]}, "a", NOW)
        result = select(items, 10, seed=7, excluded={"1", "2"})
        self.assertEqual(result, select(items, 10, seed=7, excluded={"1", "2"}))
        self.assertEqual(len(result), 10)
        self.assertFalse({"1", "2"} & {t["video_id"] for t in result})
        self.assertLessEqual(max(sum(t["channel_title"] == c for t in result)
                                 for c in {t["channel_title"] for t in result}), 2)

    def test_does_not_silently_relax_limits_on_sparse_pool(self):
        items, _ = inventory({"schema_version": 1, "sources": [
            source("a", [track(i) for i in range(10)])
        ]}, "a", NOW)
        self.assertEqual(len(select(items, 5)), 2)
        with self.assertRaises(ValueError):
            select(items, 21)

    def test_newer_metadata_wins_for_same_id(self):
        a = source("a", [track(1, "new")], age=1)
        b = source("a", [track(1, "old")], age=2)
        items, _ = inventory({"schema_version": 1, "sources": [a, b]}, "a", NOW)
        self.assertEqual(items["1"]["channel_title"], "new")
