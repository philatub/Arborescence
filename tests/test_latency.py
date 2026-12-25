import unittest
from unittest.mock import patch
from common import Playout,latency_frames,stamp,deadline
from pi_display import ScanPhase

class Latency(unittest.TestCase):
    def test_legacy_and_validation(self):
        self.assertEqual(latency_frames({}),0)
        self.assertEqual(latency_frames(dict(sync=True)),4)
        self.assertEqual(latency_frames(dict(sync=True,protocol='NDI')),0)
        for v in (True,False,None,'1',1.0,-1,3,5):
            with self.assertRaises(ValueError):
                latency_frames(dict(latency=v))

    def test_rational_and_jitter(self):
        for count in (0,1,2,4):
            for num,den in [(30,1),(60,1),(30000,1001),(60000,1001)]:
                q=Playout(count)
                for i in range(50):
                    when=i*10**9*den//num+(i%3==1)*2_000_000
                    with patch.object(q,'now',return_value=when):
                        self.assertEqual(q.due(0,num,den),(i+count)*10**9*den//num if count else 0)
                with patch.object(q,'now',return_value=10**11):
                    self.assertEqual(q.due(0,num,den),10**11+count*10**9*den//num if count else 0)

    def test_startup_bias_and_rate_change(self):
        for count in (1,2,4):
            q=Playout(count)
            for i in range(120):
                t=deadline(i,30)+(12_000_000 if not i else 0)
                with patch.object(q,'now',return_value=t):
                    due=q.due(0,30,1)
                if i: self.assertLessEqual(abs(due-last-33_333_333),250_001)
                last=due
            self.assertEqual(last,deadline(119+count,30))
            with patch.object(q,'now',return_value=4*10**9):
                self.assertEqual(q.due(0,60,1),4*10**9+deadline(count,60))

    def test_shared_time(self):
        for count in (1,2,4):
            q=Playout(count,True)
            with patch.object(q,'now',return_value=10**9):
                self.assertEqual(q.due(stamp(32,30),30,1),deadline(32+count,30))
                for args in [(0,0,1),(0,30,0),(0,30000,1001),(stamp(32,30)+1,30,1),(10**10,30,1)]:
                    with self.assertRaises(ValueError):q.due(*args)
        self.assertEqual(Playout(0,True).due(0,30,1),0)

    def test_different_buffers_do_not_align(self):
        p=ScanPhase()
        for i in range(24):
            p.observe('a',i,0,1)
            p.observe('b',i,15_000_000,2)
        self.assertFalse(any(p.offset.values()))
