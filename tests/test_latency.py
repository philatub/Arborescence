import unittest
from unittest.mock import patch
from common import Playout,latency_frames,stamp,deadline
from pi_display import ScanPhase

class Latency(unittest.TestCase):
    def test_auto_reserve_releases_after_quiet_and_resets(self):
        from common import AUTO_CAP
        with self.assertRaises(ValueError):
            Playout(AUTO_CAP,True)
        q=Playout(AUTO_CAP)
        targets=[]
        last=-1
        for i in range(500):
            now=deadline(i,15)+(340_000_000 if i>=32 else 0)
            q.now=lambda:now
            due=q.due(0,15,1)
            self.assertGreater(due,last)
            self.assertGreaterEqual(due,now)
            self.assertLessEqual(due-now,433_333_333)
            last=due
            targets.append(q.target_frames)
        self.assertEqual(targets[31],1)
        self.assertEqual(targets[32],6)
        self.assertEqual(targets[70],6)
        self.assertEqual(targets[-1],1)
        q.now=lambda:now+400_000_000
        q.due(0,15,1)
        self.assertEqual(q.target_frames,6)
        q.now=lambda:now+600_000_000
        self.assertEqual(q.due(0,30,1),now+600_000_000+deadline(1,30))
        self.assertEqual(q.target_frames,1)

    def test_uhd_burst_spends_the_selected_reserve(self):
        # A frame 80 ms late can still be presented on time with two frames
        # of reserve. The following frame arrives 5 ms after it.
        for depth in (1, 2, 4):
            q=Playout(depth)
            due=[]
            for now in (0,146_666_666,151_666_666,200_000_000):
                q.now=lambda:now
                due.append(q.due(0,15,1))
                self.assertGreaterEqual(due[-1],now)
                self.assertLessEqual(due[-1]-now,(2*depth+1)*10**9//30)
            if depth>=2:
                self.assertEqual(due,[deadline(i+depth,15) for i in range(4)])
            else:
                self.assertEqual(due[1],146_666_666)
            self.assertEqual(sorted(due),due)

    def test_early_burst_and_restart(self):
        for depth in (1,2,4):
            q=Playout(depth)
            previous=0
            for now in (0,120_000_000,121_000_000,122_000_000,123_000_000,124_000_000):
                q.now=lambda:now
                target=q.due(0,15,1)
                self.assertGreater(target,previous)
                self.assertLessEqual(target-now,(2*depth+1)*10**9//30)
                previous=target
            q.now=lambda:2_000_000_000
            self.assertEqual(q.due(0,15,1),2_000_000_000+deadline(depth,15))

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
