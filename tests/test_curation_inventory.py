import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import Mock
import unittest
from beatbridge.curation_inventory import open_db, put_members, store_metadata, profile_summary, listed_page, save_state

class InventoryTests(unittest.TestCase):
    def test_private_catalog_keeps_sources_and_profiles_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=open_db(Path(tmp)/"catalog.sqlite3")
            put_members(db,"ksajid505",["one","two"],"like","liked_playlist","now")
            put_members(db,"nastygamer",["one"],"none","historical_rating_recheck","now")
            store_metadata(db,"ksajid505",[{"id":"one","classification":"music_category","observed_at":"now","metadata":None}])
            save_state(db,{"attempts":1})
            self.assertEqual(profile_summary(db,"ksajid505")["ratings"],{"like":2})
            self.assertEqual(profile_summary(db,"nastygamer")["ratings"],{"none":1})
            self.assertEqual(profile_summary(db,"ksajid505")["classification"],{"music_category":1})
            self.assertEqual(profile_summary(db,"nastygamer")["classification"],{})
            db.close()
            db=open_db(Path(tmp)/"catalog.sqlite3")
            self.assertEqual(profile_summary(db,"ksajid505")["ratings"],{"like":2})
            db.close()

    def test_pagination_reads_only_and_retains_page_token(self):
        client=Mock()
        def request(factory):
            factory()
            return {"items":[{"contentDetails":{"videoId":"one"}},{"contentDetails":{}}],"nextPageToken":"next","pageInfo":{"totalResults":5}}
        self.assertEqual(listed_page(client,"prev",request),(["one"],"next",5))
        self.assertEqual(client.playlistItems.return_value.list.call_args.kwargs["pageToken"],"prev")
        client.playlistItems.return_value.insert.assert_not_called()
