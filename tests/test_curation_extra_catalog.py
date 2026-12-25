import unittest
import sqlite3,tempfile
from pathlib import Path
from beatbridge.curation_extra_catalog import open_extra,store,pending

class ExtraCatalogTests(unittest.TestCase):
    def test_resume_skips_completed_per_account_and_excludes_non_music(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=open_extra(Path(tmp)/"extra.sqlite3")
            src=sqlite3.connect(":memory:")
            src.execute("CREATE TABLE metadata(profile TEXT,video_id TEXT,classification TEXT)")
            src.executemany("INSERT INTO metadata VALUES(?,?,?)",[("a","x","music_category"),("a","y","uncertain"),("a","z","other_category"),("b","x","music_category")])
            store(d,"a",[{"id":"x","observed_at":"now","metadata":{"snippet":{}}}])
            self.assertEqual(pending(src,d,"a"),["y"])
            self.assertEqual(pending(src,d,"b"),["x"])
            d.close();src.close()
