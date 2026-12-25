import unittest
from beatbridge.curation_mixes import shared_pool, pick, generate

def row(i,eligible=True,topic="Rock music",channel=None):
    return {"id":str(i),"explicit_video_label_candidate":eligible,"channel_title":channel or str(i),
            "provider_topics":[topic]}

class MixTests(unittest.TestCase):
    def test_shared_pool_requires_both_profiles_and_video_labels(self):
        first={str(i):row(i) for i in range(4)}
        second={"1":row(1),"2":row(2,False),"4":row(4)}
        self.assertEqual([r["id"] for r in shared_pool(first,second)],["1"])

    def test_pick_does_not_repeat_or_fall_back(self):
        records=[row(i,channel="A") for i in range(8)]+[row(9,False)]
        selected=pick(records,{"Rock music"},{"1"},size=20)
        self.assertEqual(len(selected),2)
        self.assertNotIn("1",[r["id"] for r in selected])
        self.assertEqual(pick(records,{"Music of Asia"},set()),[])

    def test_different_mixes_do_not_overlap(self):
        records=[row(i) for i in range(50)]
        mixes=generate(records,previous={"0"})
        ids=[r["id"] for group in mixes.values() for r in group]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertNotIn("0",ids)
