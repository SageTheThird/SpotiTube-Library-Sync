import unittest
from datetime import datetime,timezone
from beatbridge.curation_categories import group_records, duplicate_candidates, summarize, literal_terms

def item(i,profile="a",pool="music_category_candidate",title="Fixture Bollywood",topics=None):
    return {"id":i,"title":title,"channel_title":"Fixture","pool":pool,"profile":profile,
            "provider_topics":topics or ["Music","Music of Asia"],"observed_at":"2026-12-25T00:00:00+00:00",
            "duration_seconds":180,"duration_band":"2_to_10m","title_or_channel_markers":[],
            "upload_date":"2024-01-01"}

class CategoriesTests(unittest.TestCase):
    def test_groups_exact_ids_preserves_accounts_and_all_topic_evidence(self):
        r=group_records([item("x"),item("x","b",topics=["Pop music"])])
        self.assertEqual(r["profiles"],["a","b"])
        self.assertEqual(r["pool"],"music_candidate")
        self.assertIn(("provider_topic","Music of Asia","a"),r["assignments"])
        self.assertIn(("provider_topic","Pop music","b"),r["assignments"])
        self.assertIn(("literal_title_term","Bollywood","a"),r["assignments"])

    def test_conflicting_or_missing_evidence_stays_reviewable(self):
        self.assertEqual(group_records([item("x"),item("x","b","unavailable")])["pool"],"review")
        self.assertEqual(group_records([item("x",pool="unavailable")])["pool"],"unavailable")
        self.assertEqual(group_records([item("x",pool="outside_music_category")])["pool"],"non_music_category")

    def test_duplicate_candidates_do_not_delete_records_and_literal_terms(self):
        rows=[group_records([item("x")]),group_records([item("y")])]
        aliases=duplicate_candidates(rows)
        self.assertEqual(aliases,[["x","y"]])
        self.assertEqual(summarize(rows,aliases)["unique_video_ids"],2)
        self.assertEqual(literal_terms("Fixture Phonk Bollywood"),["Bollywood","Phonk"])

    def test_generic_music_has_missing_specific_topic_flag(self):
        r=group_records([item("x",topics=["Music"])])
        self.assertIn(("coverage","no_specific_music_topic","catalog"),r["assignments"])

    def test_uploader_tags_and_audio_language_preserve_provenance(self):
        r=item("x")
        r["extra_snippet"]={"tags":["Bollywood hits","Punjabi song","generic"],"defaultLanguage":"en","defaultAudioLanguage":"pa"}
        result=group_records([r])
        self.assertIn(("uploader_tag_term","Bollywood","a"),result["assignments"])
        self.assertIn(("uploader_audio_language","pa","a"),result["assignments"])
        self.assertIn(("uploader_title_language","en","a"),result["assignments"])
        self.assertEqual(result["pool"],"music_candidate")
