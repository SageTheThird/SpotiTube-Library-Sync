import unittest
from unittest.mock import Mock
from beatbridge.curation_pilot import sample, classify, run_batch

class PilotTests(unittest.TestCase):
    def test_profile_selection_is_bounded_deterministic_and_unique(self):
        ids = [str(i) for i in range(500)] * 2
        picked = sample(ids)
        self.assertEqual(len(set(picked)), 200)
        self.assertEqual(picked, sample(ids))
        with self.assertRaises(ValueError):
            sample(["x"])

    def test_category_is_source_evidence_not_song_claim(self):
        self.assertEqual(classify({"snippet": {"categoryId": "10"}}), "music_category")
        self.assertEqual(classify({"snippet": {"categoryId": "20"}}), "other_category")
        self.assertEqual(classify({"snippet": {"categoryId": "20"}, "topicDetails": {"topicCategories": ["https://en.wikipedia.org/wiki/Music"]}}), "uncertain")
        self.assertEqual(classify({"snippet": {}}), "uncertain")
        self.assertEqual(classify(None), "unavailable")
        self.assertEqual(classify({"snippet": {"categoryId": "10"}, "status": {"privacyStatus": "private"}}), "unavailable")

    def test_read_batch_preserves_missing_ids_and_counts_attempts(self):
        client = Mock()
        client.videos.return_value.list.return_value.execute.return_value = {"items": [{"id": "one", "snippet": {"categoryId": "10"}}]}
        state = {"attempts": 0}
        checkpoint = Mock()
        results = run_batch(client, ["one", "two"], state, checkpoint)
        self.assertEqual([x["classification"] for x in results], ["music_category", "unavailable"])
        self.assertEqual(state["attempts"], 1)
        checkpoint.assert_called_once()
        client.videos.return_value.list.assert_called_once()
        client.videos.return_value.rate.assert_not_called()

    def test_quota_error_stops_and_saves_reset(self):
        from unittest.mock import patch
        from googleapiclient.errors import HttpError
        from beatbridge.curation_pilot import request_with_budget
        response = Mock(status=403, reason="Forbidden")
        exc = HttpError(response, b'{"error":{"message":"quota","errors":[{"reason":"quotaExceeded"}]}}')
        factory = Mock()
        factory.return_value.execute.side_effect = exc
        state = {"attempts": 0}
        checkpoint = Mock()
        with patch("beatbridge.curation_pilot.extract_youtube_error_reason", return_value="quotaExceeded"):
            with self.assertRaisesRegex(RuntimeError, "quota reached"):
                request_with_budget(factory, state, checkpoint)
        self.assertEqual(state["attempts"], 1)
        self.assertIn("retry_after", state)
        self.assertEqual(factory.call_count, 1)

    def test_transient_errors_retried_only_within_bound(self):
        from unittest.mock import patch
        from googleapiclient.errors import HttpError
        from beatbridge.curation_pilot import request_with_budget
        response = Mock(status=503, reason="Unavailable")
        exc = HttpError(response, b'{"error":{"message":"temporarily unavailable"}}')
        factory = Mock()
        factory.return_value.execute.side_effect = [exc, exc, {"items": []}]
        state = {"attempts": 0}
        with patch("beatbridge.curation_pilot.time.sleep"):
            self.assertEqual(request_with_budget(factory, state, Mock()), {"items": []})
        self.assertEqual(state["attempts"], 3)
