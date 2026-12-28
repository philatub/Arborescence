"""No hardware required. mac/paired_metal.py separately checks real GPU pixels."""
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock, patch

from mac.paired_clock import PairClock, Timeline, STEP
from mac.dual_playout import NS, tick_time
from pi_media import AdaptiveTCP, Camera, tcp_policy


class FakeMetal:
    def __init__(self):
        self.jobs = []

    def inputs(self, lane):
        return [(lane,i) for i in range(9)]

    def render(self, a, b):
        self.jobs.append((a,b))
        return 2.0


def put(q, t, offset=0, jitter=0):
    ready = t+jitter
    q.submit(q.acquire(ready), (t+offset)//100, ready)


class Sync(unittest.TestCase):
    def test_constant_clock_skew_and_steady_pairing(self):
        renderer = FakeMetal()
        player = PairClock(renderer, NS)
        for i in range(360):
            t = tick_time(NS,i)
            if i%4 == 0:
                put(player.lanes[0],t,5*NS)
                put(player.lanes[1],t,23*NS)
            with patch('mac.paired_clock.time.monotonic_ns',return_value=t+2_000_000):
                player.step(t)
        stats = player.report(NS,7*NS)
        self.assertGreater(stats['both'],85)
        self.assertEqual(stats['onlyFirst']+stats['onlySecond']+stats['neither'],0)
        self.assertLess(stats['correctedSkewP95Ms'],.001)
        self.assertEqual(stats['rawPtsSkewP95Ms'],18000)
        self.assertEqual(stats['gpuMeanMs'],2)
        for lane in player.lanes:
            self.assertEqual(len(lane.free)+len(lane.pending),9)

    def test_late_feed_raises_reserve_for_both_and_recovers(self):
        renderer = FakeMetal()
        player = PairClock(renderer, NS)
        for lane in player.lanes:
            put(lane,NS)
        put(player.lanes[1],NS+STEP,jitter=4*STEP)
        put(player.lanes[0],NS+4*STEP)
        player.step(tick_time(NS,24))
        self.assertEqual(player.target,5)
        self.assertLessEqual(player.delay,2*STEP+NS//60)
        self.assertTrue(player.skips)
        self.assertIsNotNone(renderer.jobs[-1][1])
        self.assertEqual(len(player.lanes[1].late),1)
        self.assertIsNotNone(renderer.jobs[-1][0])
        for i in range(7,100):
            for lane in player.lanes:
                put(lane,NS+i*STEP)
            player.step(NS+i*STEP)
        self.assertLess(player.target,5)

    def test_late_burst_refreshes_once_instead_of_freezing(self):
        q = Timeline(list(range(9)))
        for i in range(5):
            put(q,NS+i*STEP)
        newest = q.pending[-1][2]
        chosen = q.select(NS*3,NS*3+STEP)
        self.assertEqual(chosen[2],newest)
        self.assertEqual(len(q.late),1)
        self.assertEqual(len(q.superseded),4)
        self.assertFalse(q.pending)
        self.assertEqual(len(q.free),8)
        self.assertIsNone(q.select(NS*4,NS*4+STEP))

    def test_clock_restart_discards_other_epoch(self):
        q = Timeline(list(range(9)))
        put(q,NS,50*NS)
        put(q,NS+STEP)
        self.assertEqual(q.resets,1)
        self.assertEqual(len(q.pending),1)
        self.assertEqual(len(q.free),8)
        self.assertEqual(len(q.superseded),1)

    def test_gpu_error_releases_both_slots(self):
        renderer = FakeMetal()
        renderer.render = Mock(side_effect=RuntimeError)
        player = PairClock(renderer,NS)
        for lane in player.lanes:
            put(lane,NS)
        with self.assertRaises(RuntimeError):
            player.step(NS+2*STEP)
        self.assertEqual([len(l.free) for l in player.lanes],[9,9])

    def test_missing_lane_keeps_last_texture_and_one_cursor(self):
        renderer = FakeMetal()
        player = PairClock(renderer,NS)
        put(player.lanes[0],NS)
        player.step(NS+2*STEP)
        player.step(NS+2*STEP)
        self.assertEqual(len(renderer.jobs),1)
        self.assertIsNone(renderer.jobs[0][1])
        self.assertEqual(player.frames[0][1],1)


class Summary(unittest.TestCase):
    def test_paired_masks_count_only_fresh_layers(self):
        from experimental.vulkan.analyze_metal import minute_rows
        lane=[(i/15,i+1,None,None) for i in range(900)]
        timeline=[(i/15,3,200.,10.,20.,2.,3.) for i in range(900)]
        timeline[1]=(1/15,1,200.,None,None,1.,2.)
        timeline[2]=(2/15,0,200.,None,None,None,0.)
        timeline.append((60.,3,200.,10.,20.,2.,3.))
        trace=dict(lanes=[lane,lane],duration=60,paired=timeline)
        a,b=list(minute_rows(trace,'NDI'))
        self.assertEqual((a['decoded'],a['updated'],b['updated']),(900,899,898))
        self.assertEqual((a['both'],a['neither'],a['ticks']),(898,1,900))
        trace['paired'].reverse()
        with self.assertRaises(ValueError):
            list(minute_rows(trace,'NDI'))


class Pacing(unittest.TestCase):
    def test_policy_is_scoped(self):
        with patch('sys.platform','win32'):
            self.assertEqual(tcp_policy(3840,2160,15,'SQ','adaptive'),'adaptive')
            with self.assertRaises(ValueError):
                tcp_policy(1920,1080,30,'SQ','adaptive')
        with patch('sys.platform','linux'),self.assertRaises(ValueError):
            tcp_policy(3840,2160,15,'SQ','adaptive')

    def test_probe_hysteresis_and_bounds(self):
        a,b = AdaptiveTCP(),AdaptiveTCP()
        def sample(n,timeouts=0,rt=0):
            return dict(bytesOut=n*1000000,bytesRetrans=rt,timeoutEpisodes=timeouts,rttUs=500)
        a.observe(sample(1))
        a.observe(sample(2,1))
        self.assertEqual((a.target_ms,b.target_ms),(30,24))
        a.observe(sample(3,1))
        a.observe(sample(4,1))
        self.assertEqual(a.target_ms,30)
        a.observe(sample(5,1))
        self.assertEqual(a.target_ms,28)
        a.observe(sample(6,1,4000))
        self.assertEqual(a.target_ms,30)
        for i in range(7,20):
            a.observe(sample(i,i,4000))
        self.assertEqual(a.target_ms,42)
        for i in range(20,80):
            a.observe(sample(i,19,4000))
        self.assertEqual(a.target_ms,16)
        a.observe(None)
        a.observe(sample(1))
        self.assertEqual(a.target_ms,16)

    def test_adaptive_segments_and_partial_tail(self):
        pacing=AdaptiveTCP()
        pacing.block=8192  # fine mode before a reported TCP timeout
        sample=dict(mss=1460,bytesOut=500000,bytesRetrans=0,timeoutEpisodes=0,rttUs=300)
        pacing.observe(sample)
        sock=Mock()
        payload=bytes(range(256))*200
        with patch('pi_media.time.sleep'),patch('pi_media.time.monotonic',return_value=1):
            pacing.send(sock,payload,lambda _:dict(sample,bytesOut=1000000,timeoutEpisodes=1))
        blocks=[bytes(c.args[0]) for c in sock.sendall.call_args_list]
        self.assertEqual(pacing.stats()['pacingBlock'],5840)
        self.assertTrue(all(len(b)==5840 for b in blocks[:-1]))
        self.assertEqual(b''.join(blocks),payload)

    def test_timer_oversleep_and_blocked_write(self):
        pacing=AdaptiveTCP()
        clock=[1.]
        sent=[]
        class Sink:
            def sendall(self,data):
                sent.append(clock[0])
                if len(sent)==3:
                    clock[0]+=.025
        def oversleep(seconds):
            clock[0]+=seconds+.0004
        with patch('pi_media.time.monotonic',side_effect=lambda:clock[0]), \
                patch('pi_media.time.sleep',side_effect=oversleep):
            pacing.send(Sink(),bytes(25*16384),lambda _:None)
        self.assertAlmostEqual(sent[2]-sent[0],.0024)
        self.assertAlmostEqual(sent[3]-sent[2],.025)
        self.assertAlmostEqual(sent[4]-sent[3],.0014)
        self.assertAlmostEqual(sent[-1]-sent[3],.0214)

    def test_slow_timer_stays_on_medium_blocks(self):
        pacing=AdaptiveTCP()
        pacing.target_ms=42
        pacing.mss=1460
        pacing.block=8192
        sock=Mock()
        with patch('pi_media.time.monotonic',side_effect=[1,1,1.060]):
            pacing.send(sock,b'x',lambda _:None)
        self.assertEqual(pacing.block,32768)
        with patch('pi_media.time.monotonic',return_value=2):
            for _ in range(30):
                pacing.send(sock,b'x',lambda _:None)
                self.assertEqual(pacing.block,16384)
            pacing.send(sock,b'x',lambda _:None)
            self.assertEqual(pacing.block,8192)

    def test_per_viewer_lossless_packet_and_slow_writer(self):
        sock = Mock()
        peer = SimpleNamespace(sock=sock)
        cam = SimpleNamespace(peers={sock:peer},condition=threading.Condition(),tcp_mode='adaptive')
        probe = Mock(return_value=None)
        packet = bytes(range(256))*2400+b'non-aligned'
        with patch.dict('sys.modules',win_media=SimpleNamespace(tcp_snapshot=probe)), \
                patch('pi_media.remote_peer',return_value=True),patch('pi_media.time.sleep'), \
                patch('pi_media.time.monotonic',side_effect=[1]+[1.1]*100):
            Camera.write_packet(cam,sock,packet)
        self.assertEqual(peer.pacer.block,32768)
        self.assertEqual(peer.pacer.slow_writes,1)
        self.assertEqual(b''.join(call.args[0] for call in sock.sendall.call_args_list),packet)
        probe.assert_called_once_with(sock)


if __name__ == '__main__':
    unittest.main()
