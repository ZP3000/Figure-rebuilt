import sys,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_appearance_labels import hue_masks,patch_ink,review_appearance_aware

class AppearanceTest(unittest.TestCase):
    def test_hue_mask_excludes_gray(self):
        a=np.full((30,40,3),120,np.uint8)
        a[5:20,7:14]=[245,240,0]
        r=hue_masks(a)
        self.assertTrue(any(m[5:20,7:14].all() and not m[:4].any() for _,m in r))
        self.assertEqual(hue_masks(np.full((20,20,3),120,np.uint8)),[])
    def test_patch_ink_excludes_edge_and_preserves_marker(self):
        a=np.full((30,40),255,np.uint8)
        a[:,0]=0
        a[8:20,10:17]=0
        a[8:20,22:25]=0
        b,m=patch_ink(a)
        self.assertEqual(b,[10,8,25,20])
        self.assertEqual(m.shape,(12,15))
        self.assertTrue(np.all(m[:,7:12]==255))
    def test_complete_native_not_expanded(self):
        b=[dict(label='a',bbox_px=[1,2,9,10]),dict(label='b',bbox_px=[20,2,28,10])]
        with patch('panel_appearance_labels.appearance_candidates') as f:
            r=review_appearance_aware(Image.new('RGB',(100,100)),{'a','b'},{},baseline={'candidates':b})
        f.assert_not_called()
        self.assertEqual(r['priorities'],b)
        self.assertFalse(r['downstream_eligible'])
    def test_overlapping_native_not_preserved(self):
        b=[dict(label='a',bbox_px=[1,2,9,10]),dict(label='b',bbox_px=[1,2,9,10])]
        with patch('panel_appearance_labels.appearance_candidates',return_value={'candidates':[]}) as f:
            r=review_appearance_aware(Image.new('RGB',(100,100)),{'a','b'},{},baseline={'candidates':b},scale_result={'candidate_pool':[]})
        f.assert_called_once()
        self.assertEqual(r['priorities'],[])
        self.assertFalse(r['downstream_eligible'])
