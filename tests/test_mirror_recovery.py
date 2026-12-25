import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from beatbridge.storage import save_json_atomic
from beatbridge.youtube_to_youtube import apply_youtube_to_youtube_plan
from beatbridge.ytmusic_to_ytmusic import apply_ytmusic_to_ytmusic_plan
from scripts import reconcile_youtube_likes as reconcile


class Request:
    def __init__(self, response):
        self.response = response

    def execute(self, **kwargs):
        return self.response


class YouTube:
    def __init__(self, playlist, ratings, available):
        self.playlist = playlist
        self.ratings = ratings
        self.available = available

    def videos(self):
        return self

    def getRating(self, id):
        return Request({"items": [{"videoId": i, "rating": self.ratings.get(i, "none")} for i in id.split(",")]})

    def list(self, **kwargs):
        if "myRating" in kwargs:
            return Request({"pageInfo": {"totalResults": len(self.playlist)}})
        return Request({"items": [{"id": i, "status": {"privacyStatus": "public"}} for i in kwargs["id"].split(",") if i in self.available]})

    def channels(self):
        endpoint = Mock()
        endpoint.list.return_value = Request({"items": [{"id": "channel", "snippet": {"title": "test"}}]})
        return endpoint

    def playlistItems(self):
        endpoint = Mock()
        endpoint.list.return_value = Request({"items": [{"contentDetails": {"videoId": i}, "snippet": {"title": i}} for i in self.playlist]})
        endpoint.list_next.return_value = None
        return endpoint


class MirrorRecoveryTests(unittest.TestCase):
    def test_queue_rechecks_history_preserves_dislikes_and_backs_up_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan_path = root / "plans" / "youtube_source_to_youtube_target_plan.json"
            original = {"source_profile": "source", "entries": [
                {"youtube_video": {"id": "old", "title": "old"}, "status": "skipped"}
            ]}
            save_json_atomic(original, plan_path)
            save_json_atomic({"synced_items": [{"youtube_id": "old"}]}, root / "sync" / "youtube_source_to_youtube_target_sync.json")
            source = YouTube(["new", "already", "disliked", "gone"],
                {i: "like" for i in ("new", "already", "disliked", "gone", "old")}, set())
            target = YouTube(["already", "extra"], {"already": "like", "extra": "like", "disliked": "dislike"},
                {"new", "old", "already", "disliked", "extra"})
            with patch.object(reconcile, "DATA_DIR", root), \
                 patch.object(reconcile, "authenticate_youtube", side_effect=lambda **kw: {"source": source, "target": target}[kw["profile"]]), \
                 patch.object(reconcile, "youtube_to_youtube_plan_file", return_value=plan_path), \
                 patch("sys.argv", ["audit", "--source", "source", "--target", "target", "--queue"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                reconcile.main()
            queued = json.loads(plan_path.read_text())
            self.assertEqual({e["youtube_video"]["id"] for e in queued["entries"]}, {"old", "new"})
            output = next((root / "exports").iterdir())
            self.assertEqual(json.loads((output / "previous-active-plan.json").read_text()), original)
            report = json.loads((output / "report.json").read_text())
            self.assertEqual(report["summary"]["excluded"], {"target_disliked": 1, "unavailable_to_target": 1})
            self.assertEqual(report["summary"]["missing_history"]["previously_recorded_synced"], 1)

    def test_youtube_quota_failure_is_failure_and_preserves_remaining_queue(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan_path = root / "plan.json"
            save_json_atomic({"entries": [{"id": str(i), "youtube_video": {"id": str(i)}, "status": "pending"} for i in range(3)],
                "apply_queue": ["0", "1", "2"], "summary": {}}, plan_path)
            cache = {"cache_file": str(root / "sync.json"), "synced_items": []}
            with patch("beatbridge.youtube_to_youtube.like_youtube_video_result", side_effect=[
                {"ok": True}, {"ok": False, "retryable": True, "reason": "quotaExceeded"}
            ]):
                with self.assertRaisesRegex(RuntimeError, "2 item"):
                    apply_youtube_to_youtube_plan(None, "source", "target", cache, plan_file=plan_path)
            saved = json.loads(plan_path.read_text())
            self.assertEqual(saved["apply_queue"], ["1", "2"])
            self.assertEqual(saved["entries"][0]["status"], "liked")
            self.assertEqual(len(json.loads((root / "sync.json").read_text())["synced_items"]), 1)

    def test_music_signin_failure_does_not_report_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan_path = root / "plan.json"
            save_json_atomic({"entries": [{"id": str(i), "ytmusic_item": {"video_id": str(i)}, "status": "pending"} for i in range(2)],
                "apply_queue": ["0", "1"], "summary": {}}, plan_path)
            cache = {"cache_file": str(root / "sync.json"), "synced_items": []}
            client = Mock()
            client.rate_song.side_effect = [None, RuntimeError("Sign in required")]
            with self.assertRaisesRegex(RuntimeError, "1 item"):
                apply_ytmusic_to_ytmusic_plan(client, "source", "target", "liked", cache, plan_file=plan_path)
            saved = json.loads(plan_path.read_text())
            self.assertEqual(saved["apply_queue"], ["1"])
            self.assertEqual(saved["entries"][0]["status"], "liked")


if __name__ == "__main__":
    unittest.main()
