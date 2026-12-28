import ctypes as C
import unittest
from unittest.mock import patch, Mock

from experimental.vulkan.analyze_pair import analyze
from mac.dual_playout import Queue, replay, tick_time
from mac.dual_receive import Lane, run, stats
import ndi_media as ndi


class Receiver(unittest.TestCase):
    def test_strict_window_and_rates(self):
        rows = [(i/15, 1 + i*666667, None, None) for i in range(-1, 901)]
        frames = stats(rows, 0, 60)
        self.assertEqual(frames['frames'], 900)
        self.assertEqual(frames['fps'], 15)
        self.assertEqual(frames['over100'], 0)
        self.assertEqual(frames['p95Ms'], 66.67)
        self.assertEqual(frames['edgesMs'], [0, 66.67])
        with self.assertRaises(ValueError):
            stats(rows[:1], 0, 60)

    def test_intervals_and_overlap(self):
        first = [(0, 1, .01, .01), (.3, 666668, .23, .008), (.4, 1333334, .005, .006)]
        second = [(.05, 0, None, None), (.4, 3000000, None, None)]
        result = analyze(dict(duration=1, lanes=[first, second]))
        a, b = result['lanes']
        self.assertEqual(result['overlappingStalls'], 1)
        self.assertEqual(a['over200WithReadOver100'], 1)
        self.assertEqual(a['over200WithPtsOver100'], 0)
        self.assertIsNone(b['over200WithPtsOver100'])
        with self.assertRaises(ValueError):
            analyze(dict(duration=1, lanes=[first[::-1], second]))

    def test_invalid_configuration_before_opening_streams(self):
        for args in [('NDI', ['a','a'], 10), ('OMT',['a','b'],601), ('bad',['a','b'],10)]:
            with self.assertRaises(ValueError):
                run(*args)
        with self.assertRaises(ValueError):
            run('NDI', ['a','b'], 5, rgb=True, reserve=1)

    def test_wrong_profiles(self):
        lane = Lane('NDI', 'camera', None)
        self.assertFalse(lane.accept_size(1920,1080))
        with self.assertRaises(ValueError):
            lane.write(0, 7680, 1, 30, 1)
        self.assertFalse(lane.samples)

    def test_independent_discovery(self):
        lib = Mock()
        def find(_, count):
            count._obj.value = len(entries)
            return entries
        lib.find_get_current_sources.side_effect = find
        a = ndi.Source(b'A', b'192.168.10.2:5961')
        b = ndi.Source(b'B', b'192.168.10.3:5961')
        with patch.object(ndi, '_hints', {}), patch.object(ndi, 'runtime', return_value=lib):
            entries = [a]
            self.assertEqual(ndi.discover(0,'192.168.10.2',peer_only=True), ['A'])
            entries = [a,b]
            self.assertEqual(ndi.discover(0,'192.168.10.3',peer_only=True), ['B'])
            self.assertEqual({k:v[1] for k,v in ndi._hints.items()}, {b'A':a.url, b'B':b.url})
            entries.append(ndi.Source(b'A', b'192.168.10.4:5961'))
            ndi.discover(0,'192.168.10.3')
            self.assertNotIn(b'A', ndi._hints)
            entries = []
            ndi.discover(0,'192.168.10.3')
            self.assertFalse(ndi._hints)
        self.assertEqual(lib.find_destroy.call_count, 4)

    def test_both_receivers_stop_on_start_failure(self):
        def fail(self):
            raise OSError('capture')
        with patch.object(ndi, 'runtime'), patch.object(ndi.Stream, 'run', fail), \
                patch.object(ndi.Stream, 'stop') as stop:
            with self.assertRaises(RuntimeError):
                run('NDI', ['a', 'b'], 1)
            self.assertEqual(stop.call_count, 2)


class Buffered(unittest.TestCase):
    def test_omt_decodes_into_pool_without_intermediate_copy(self):
        q = Queue(2, 2, 2)
        def decode(ctx, packet, length, pixels, stride):
            self.assertEqual((length, stride), (4, 4))
            C.memmove(pixels, b'01234567', 8)
            return True
        with patch('mac.dual_receive.W', 2), patch('mac.dual_receive.H', 2), \
                patch('mac.dual_receive.native', return_value=decode), \
                patch('mac.dual_receive.C.CDLL'), patch('mac.dual_receive.Queue', return_value=q):
            lane = Lane('OMT','127.0.0.1:6510',None,reserve=2)
            lane.stream.last_timing = (.004,0)
            with patch.object(q, 'copy', side_effect=AssertionError):
                lane.write(0,0,9,15,1,Mock(),4)
            self.assertEqual(len(q.pending),1)
            self.assertEqual(lane.samples[0][2],.004)
            self.assertEqual(q.pending[0][2].raw,b'01234567')

    def test_callback_never_receives_an_unready_frame(self):
        q=Queue(2,1,1)
        q.submit(q.acquire(0),11,0)
        cb=Mock()
        q.present(133333332,cb)
        cb.assert_not_called()
        q.present(133333333,cb)
        cb.assert_called_once()
        self.assertEqual(cb.call_args.args[2],11)

    def test_padded_ndi_frame_copied_before_sdk_release(self):
        q = Queue(0,2,2)
        src = C.create_string_buffer(b'1234xx5678xx')
        slot = q.copy(C.addressof(src),6)
        src.value = b'............'
        q.submit(slot,10,20)
        received = []
        q.present(21,lambda p,s,t: received.append((C.string_at(p,8),s,t)))
        self.assertEqual(received,[(b'12345678',4,10)])
        self.assertEqual(len(q.free),3)
        with self.assertRaises(ValueError):
            q.copy(C.addressof(src),3)

    def test_bounded_overload_and_reuse(self):
        q = Queue(0,1,1)
        for t in range(10):
            q.submit(q.acquire(t),t,t)
        self.assertEqual(len(q.pending),3)
        got = []
        q.present(10,lambda p,s,t: got.append(t))
        self.assertEqual(got,[9])
        self.assertEqual(len(q.free),3)
        report = q.report(0,11)
        self.assertEqual(report['overflow'],7)
        self.assertEqual(report['superseded'],2)

    def test_frame_released_on_callback_error(self):
        q = Queue(1,1,1)
        q.submit(q.acquire(0),0,0)
        with self.assertRaises(RuntimeError):
            q.present(100_000_000,Mock(side_effect=RuntimeError))
        self.assertEqual(len(q.free),4)

    def test_replay_preserves_second_feed_and_absorbs_a_burst(self):
        self.assertEqual(tick_time(88, 600),10_000_000_088)
        normal = [(i/15,i) for i in range(-15,45)]
        late = normal.copy()
        late[30] = (1.055, 15)
        direct = replay([late, normal], 3, 0)
        buffered = replay([late, normal], 3, 2)
        self.assertGreater(direct[0]['over100'], 0)
        self.assertEqual(direct[1]['over100'], 0)
        for lane in buffered:
            self.assertEqual(lane['frames'],45)
            self.assertEqual(lane['over100'],0)
            self.assertEqual(lane['overflow'],0)


if __name__ == '__main__':
    unittest.main()
