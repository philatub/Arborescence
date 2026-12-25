import unittest
from unittest.mock import patch
from windows import win_media

class Windows(unittest.TestCase):
    def test_video_only_duplicate_and_spaces(self):
        data='''[dshow @ a] "Caméra USB" (video)
[dshow @ a]   Alternative name "@device_pnp_abcd"
[dshow @ a] "Caméra USB" (video)
[dshow @ a] "Caméra USB" (audio)'''
        result=win_media.parse_devices(data)
        self.assertEqual(list(result),['dshow:0:Caméra USB','dshow:1:Caméra USB'])
        self.assertEqual(result['dshow:1:Caméra USB'],'Caméra USB · 2')

    @patch.object(win_media,'ffmpeg',return_value='C:/Program Files/ffmpeg.exe')
    def test_capture(self,_):
        cmd=win_media.capture_command('dshow:1:HD Cam & USB',1920,1080,30)
        self.assertEqual(cmd[cmd.index('-i')+1],'video=HD Cam & USB')
        self.assertEqual(cmd[cmd.index('-video_device_number')+1],'1')
        self.assertIn('1920x1080',cmd)
        self.assertIn('yuv420p',cmd)
        self.assertIn('-an',cmd)
        self.assertEqual(cmd[-1],'pipe:1')
        with self.assertRaises(ValueError):
            win_media.capture_command('/dev/video0',640,480,30)

    def test_quick_sync_scope_and_cpu_fallback(self):
        from types import SimpleNamespace
        import os, threading, io
        from unittest.mock import Mock
        cam=SimpleNamespace(device='dshow:0:HD Camera',w=1920,h=1080,fps=30,
                            command=['ffmpeg','-i','video=HD Camera'],notify=Mock(),
                            stopped=threading.Event())
        with patch.dict(os.environ,ARBO_MJPEG_QSV='auto'):
            choices=list(win_media.camera_commands(cam))
            self.assertEqual(choices[0][1][1:5],['-c:v','mjpeg_qsv','-async_depth','1'])
            self.assertEqual(choices[1],('CPU',cam.command))
            procs=[Mock(stdout=io.BytesIO(b'')),Mock(stdout=io.BytesIO(b'12345678'))]
            with patch.object(win_media.subprocess,'CREATE_NO_WINDOW',0,create=True), \
                 patch.object(win_media.subprocess,'Popen',side_effect=procs):
                g=win_media.camera_frames_win(cam,8)
                self.assertEqual(next(g).raw,b'12345678')
                self.assertEqual(cam.engine,'CPU')
                g.close()
                self.assertIsNone(cam.process)
            cam.fps=60
            self.assertEqual(list(win_media.camera_commands(cam)),[('CPU',cam.command)])
            cam.fps=30
            cam.device='dshow:0:NewTek NDI Video'
            self.assertEqual(list(win_media.camera_commands(cam)),[('CPU',cam.command)])

    def test_d3d_ownership_clock_and_lost_device(self):
        from windows import win_display as display
        from collections import deque
        from unittest.mock import Mock
        from common import stamp
        import ctypes as C
        d=display.Direct3D.__new__(display.Direct3D)
        d.ptr=1
        d.lib=Mock()
        d.lib.present.side_effect=[1,-1]
        d.ready=deque()
        d.free=deque(C.create_string_buffer(display.SIZE) for _ in range(2))
        d.presented=d.discarded=d.dropped=0
        d.playout=display.Playout(4,True)
        d.fallback=False
        src=C.create_string_buffer(display.SIZE)
        with patch.object(display.time,'time_ns',return_value=10**9):
            d.write(src,3840,stamp(30,30),30,1)
            d.write(src,3840,stamp(31,30),30,1)
            d.write(src,3840,stamp(32,30),30,1)
            self.assertEqual(d.dropped,1)
            self.assertEqual(d.pump(),0)
            d.lib.present.assert_not_called()
        with patch.object(display.time,'time_ns',return_value=1200000000):
            self.assertEqual(d.pump(),0)
            self.assertEqual((d.discarded,d.presented,len(d.free)),(1,1,2))
            d.playout=display.Playout(0)
            d.write(src,3840,0,30,1)
            self.assertEqual(d.pump(),-1)
            self.assertTrue(d.fallback)
