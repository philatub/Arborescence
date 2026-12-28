"""No hardware required. Verify frame ownership and isolation from capture settings."""
import ctypes as C
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import patch

import vulkan_camera as vk


class Capture(unittest.TestCase):
    def setUp(self):
        self.cam=SimpleNamespace(w=3840,h=2160,transform='hd',sampling='420',
                                 process=None,stopped=threading.Event(),sequence=None)

    @patch.object(vk,'supported',return_value=True)
    def test_sizes(self,supported):
        cam=self.cam
        vk.configure(cam)
        self.assertEqual(cam.tx_size,(1920,1080))
        self.assertEqual((cam.w,cam.h),(3840,2160))
        cam.transform='mirror'
        vk.configure(cam)
        self.assertEqual(cam.tx_size,(3840,2160))
        for kw in [dict(h=720),dict(w=2048),dict(transform='other'),dict(sampling='422'),
                   dict(transform='hd',w=1920,h=1080)]:
            with self.assertRaises(ValueError):
                vk.configure(SimpleNamespace(**{**vars(cam),**kw}))

    @patch.object(vk,'Processor')
    def test_sequence_and_shutdown(self,mock):
        cam=self.cam
        engine=mock.return_value
        engine.inputs=[C.create_string_buffer(1) for _ in range(2)]
        out=[C.create_string_buffer(1) for _ in range(2)]
        events=[]
        engine.close.side_effect=lambda:events.append('unmap')
        def convert(raw,slot):
            self.assertIs(raw,engine.inputs[slot])
            out[slot][0]=raw[0]
            return out[slot]
        engine.convert.side_effect=convert
        def frames():
            try:
                for i in range(5):
                    cam.sequence=i
                    raw=engine.inputs[i%2]
                    raw[0]=i
                    yield raw
            finally:
                events.append('release')
        feed=vk.processed(cam,frames())
        for i in range(4):
            current=next(feed)
            self.assertEqual(current.sequence,i)
            self.assertEqual(current[0],bytes([i]))
        feed.close()
        self.assertEqual(events,['release','unmap'])
        self.assertIsNone(cam.capture_buffers)

    @patch.object(vk,'Processor')
    def test_cached_camera_buffer(self,mock):
        cam=self.cam
        cam.w=cam.h=4
        cam.transform='mirror'
        cam.cache_uhd_output=True
        engine=mock.return_value
        engine.inputs=[C.create_string_buffer(24) for _ in range(2)]
        src=C.create_string_buffer(bytes(range(24)),24)
        engine.convert.return_value=src
        feed=vk.processed(cam,(raw for raw in engine.inputs))
        try:
            result=next(feed)
            self.assertIsNot(result,src)
            self.assertEqual(bytes(result),bytes(src))
            self.assertTrue(cam.processing['cachedOutput'])
        finally:
            feed.close()
