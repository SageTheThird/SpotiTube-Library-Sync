import unittest
from datetime import datetime, timezone, timedelta
from beatbridge.curation_facets import facets, preview, duration_seconds

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)

def row(title, category="music_category", channel="Fixture", duration="PT3M5S", age=1, i="x"):
    return {"id": i, "classification": category, "observed_at": (NOW - timedelta(days=age)).isoformat(),
            "metadata": {"snippet": {"title": title, "channelTitle": channel, "categoryId": "10"},
            "contentDetails": {"duration": duration},
            "topicDetails": {"topicCategories": ["https://en.wikipedia.org/wiki/Music", "https://en.wikipedia.org/wiki/Pop_music"]}}}

class FacetTests(unittest.TestCase):
    def test_explicit_labels_and_multi_topic_not_inferred_genre(self):
        r = facets(row("Fixture (Official Music Video)"), NOW)
        self.assertTrue(r["explicit_video_label_candidate"])
        self.assertEqual(r["provider_topics"], ["Music", "Pop music"])
        self.assertEqual(r["duration_seconds"], 185)

    def test_topic_suffix_and_uncertain_title_do_not_become_verified_video(self):
        self.assertFalse(facets(row("Fixture", channel="Artist - Topic"), NOW)["explicit_video_label_candidate"])
        self.assertEqual(facets(row("Fixture reaction"), NOW)["pool"], "review")
        self.assertEqual(facets(row("Fixture official video", category="uncertain"), NOW)["pool"], "review")
        self.assertEqual(facets(row("Fixture official video", channel="Artist - Topic"), NOW)["pool"], "review")

    def test_stale_and_long_excluded_from_regular_preview(self):
        data = [facets(row("Fixture official video", i="1"), NOW),
                facets(row("Fixture official video", age=30, i="2"), NOW),
                facets(row("Fixture official video", duration="PT1H", i="3"), NOW),
                facets(row("Fixture audio", i="4"), NOW)]
        self.assertEqual([r["id"] for r in preview(data, videos_only=True)], ["1"])
        self.assertEqual(data[2]["duration_band"], "over_30m")
        self.assertEqual(duration_seconds("PT0S"), 0)
        self.assertIsNone(duration_seconds("n/a"))

    def test_topic_filter_exclusion_and_channel_cap(self):
        data = [facets(row("Fixture official video", i=str(i)), NOW) for i in range(5)]
        self.assertEqual(len(preview(data, topic="pop music")), 2)
        self.assertEqual(preview(data, topic="rock music"), [])
        self.assertNotIn("1", [r["id"] for r in preview(data, excluded={"1"})])
