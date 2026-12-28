"""No hardware required. Verify frame ownership and isolation from capture settings."""
import ctypes as C
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import MagicMock, patch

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

    @patch('sys.platform','linux')
    def test_release_camera_before_mirror(self):
        from pi_media import raw_frames
        cam=self.cam
        cam.w=cam.h=4
        cam.transform='mirror'
        cam.cache_uhd_output=True
        cam.device='csi:0'
        cam.fmt='YUV420'
        cam.fps=15
        cam.settings={}
        cam.capture_buffers=[C.create_string_buffer(24) for _ in range(2)]
        camera=MagicMock()
        camera.camera_configuration.return_value=dict(main=dict(
            stride=4,size=(4,4),format=cam.fmt,framesize=24))
        request=camera.capture_request.return_value
        source=C.create_string_buffer(24)
        picam=MagicMock()
        picam.Picamera2.return_value=camera
        image=picam.MappedArray.return_value.__enter__.return_value.array
        image.nbytes=24
        image.ctypes.data=C.addressof(source)
        request.release.side_effect=lambda:C.memset(source,0,24)
        with patch.dict('sys.modules',picamera2=picam):
            frames=raw_frames(cam)
            try:
                for i in range(4):
                    source[0]=i+1
                    request.request.sequence=i
                    frame=next(frames)
                    self.assertIs(frame,cam.capture_buffers[i%2])
                    self.assertEqual(frame[0],bytes([i+1]))
                    self.assertEqual(source[0],bytes([0]))
                    self.assertEqual(cam.sequence,i)
                    self.assertEqual(request.release.call_count,i+1)
            finally:
                frames.close()
        camera.close.assert_called_once()

    @patch.object(vk,'Processor')
    def test_two_frames_ahead_do_not_overwrite_current(self,mock):
        cam=self.cam
        cam.w=cam.h=4
        cam.transform='mirror'
        cam.cache_uhd_output=True
        engine=mock.return_value
        engine.inputs=[C.create_string_buffer(24) for _ in range(2)]
        engine.convert.side_effect=lambda raw,slot:raw
        ahead=threading.Event()
        def source():
            for n in range(12):
                raw=engine.inputs[n%2]
                raw[0]=n
                cam.sequence=n
                if n==2:
                    ahead.set()
                yield raw
        feed=vk.processed(cam,source())
        try:
            first=next(feed)
            self.assertTrue(ahead.wait(1))
            self.assertEqual(first.sequence,0)
            self.assertEqual(first[0],bytes([0]))
            for n,img in enumerate(feed,1):
                self.assertEqual((img.sequence,img[0]),(n,bytes([n])))
            self.assertEqual(n,11)
        finally:
            feed.close()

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
