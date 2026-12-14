import unittest
from fusion_probe import fuse
def hit(label,box,kind='explicit',conf=90,source='ocr'):
    return dict(label=label,bbox_jpeg=box,kind=kind,confidence=conf,source=source)
class TestFusion(unittest.TestCase):
    def test_bare_not_promoted(self):
        r=fuse({'a'},[hit('a',[0,0,10,10],'bare',99)])
        self.assertIsNone(r['labels']['a']['priority'])
        self.assertFalse(r['downstream_eligible'])
    def test_duplicate_explicit_abstains(self):
        r=fuse({'a'},[hit('a',[0,0,10,10]),hit('a',[20,0,30,10])])
        self.assertIsNone(r['labels']['a']['priority'])
    def test_cross_identity_conflict(self):
        r=fuse({'a','b'},[hit('a',[0,0,10,10]),hit('b',[0,0,10,10])])
        self.assertEqual(r['cross_identity_conflicts'],[['a','b']])
        self.assertTrue(all(v['priority'] is None for v in r['labels'].values()))
    def test_bare_distractor_preserved(self):
        r=fuse({'a'},[hit('a',[0,0,10,10]),hit('a',[20,0,30,10],'bare',99)])
        self.assertEqual(len(r['labels']['a']['groups']),2)
        self.assertEqual(r['labels']['a']['priority'],0)
        self.assertEqual(r['status'],'review_required')
    def test_same_location_medoid_observed(self):
        xs=[hit('a',[0,0,10,10]),hit('a',[1,0,11,10]),hit('a',[0,1,10,11])]
        r=fuse({'a'},xs);p=r['labels']['a']['priority']
        self.assertEqual(len(r['labels']['a']['groups']),1)
        self.assertIn(r['labels']['a']['groups'][p]['representative'],xs)
    def test_template_competing_explicit(self):
        r=fuse({'a'},[hit('a',[0,0,10,10],'bare',None,'coherent_local_glyph_templates'),hit('a',[20,0,30,10])])
        self.assertIsNone(r['labels']['a']['priority'])
    def test_missing_not_invented(self):
        r=fuse({'a','b'},[hit('a',[0,0,10,10])])
        self.assertIsNone(r['labels']['b']['priority'])
        self.assertEqual(r['labels']['b']['groups'],[])
if __name__=='__main__':unittest.main()
