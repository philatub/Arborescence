import unittest
from pi_display import ScanPhase


class PhaseTest(unittest.TestCase):
    def pairs(self,phase,skews,first=1):
        for i,ms in enumerate(skews,first):
            due=i*10**9//30
            pair=[('a',due,due+ms*10**6),('b',due,due)]
            for sample in pair[::1 if i%2 else -1]:
                phase.observe(*sample)

    def test_correct_earlier_only(self):
        for skew,early,late in [(-15,'a','b'),(15,'b','a')]:
            s=ScanPhase()
            self.pairs(s,[skew]*12)
            self.assertEqual(s.offset,{early:5_000_000,late:0})
            self.pairs(s,[2]*11+[18],16)
            self.assertEqual(s.offset[early],5_000_000)
            s.forget(early)
            self.assertFalse(s.offset)

    def test_unmatched_and_bounded(self):
        s=ScanPhase()
        for i in range(60):
            s.observe('a',i*2,i)
            s.observe('b',i*2+1,i+15_000_000)
        self.assertLessEqual(len(s.pending),12)
        self.assertEqual(s.offset,{'a':0,'b':0})
        self.pairs(s,[-15]*120)
        self.assertEqual(s.offset['a'],12_000_000)
