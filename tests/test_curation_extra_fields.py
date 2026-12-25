import unittest,json
from beatbridge.curation_extra_fields import choose,field_coverage

class ExtraFieldsTests(unittest.TestCase):
    def test_balanced_bounded_selection(self):
        raw=json.dumps({"topicDetails":{"topicCategories":["https://en.wikipedia.org/wiki/Music"]}})
        rows=[(str(i),"uncertain",raw) for i in range(100)]
        rows += [(str(i),"music_category",raw) for i in range(100,200)]
        rows += [("tagged","music_category",json.dumps({"topicDetails":{"topicCategories":["https://en.wikipedia.org/wiki/Rock_music"]}}))]
        chosen=choose(rows)
        self.assertEqual({k:len(v) for k,v in chosen.items()},{"review":50,"sparse":50})
        self.assertNotIn("tagged",chosen["sparse"])
        self.assertEqual(chosen,choose(rows))
    def test_missing_fields_not_assumed(self):
        c=field_coverage([{"metadata":{"snippet":{"tags":["fixture"],"defaultAudioLanguage":"en"}}},{"metadata":None}])
        self.assertEqual(c["tags"],1)
        self.assertEqual(c["defaultLanguage"],0)
        self.assertEqual(c["returned"],1)
