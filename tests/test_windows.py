import unittest
from unittest.mock import patch
from windows import win_media

class Windows(unittest.TestCase):
    def test_tcp_info_v0_layout_and_closed_socket(self):
        import struct
        import socket
        block=bytearray(88)
        struct.pack_into('<I',block,20,530)
        struct.pack_into('<Q',block,48,2**34)
        struct.pack_into('<4I',block,68,1460,1,7,2)
        info=dict(zip(win_media._TCP_NAMES,win_media._TCP_INFO.unpack(block)))
        self.assertEqual((info['rttUs'],info['bytesOut'],info['bytesRetrans'],
                          info['fastRetrans'],info['dupAcksIn'],info['timeoutEpisodes']),
                         (530,2**34,1460,1,7,2))
        sock=socket.socket()
        sock.close()
        self.assertIsNone(win_media.tcp_snapshot(sock))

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

    @patch.object(win_media,'ffmpeg',return_value='ffmpeg.exe')
    def test_quick_sync_uhd_mjpeg(self,_):
        from types import SimpleNamespace
        import os
        cam=SimpleNamespace(device='dshow:0:HD Camera',w=3840,h=2160,fps=15,fmt='mjpeg')
        cam.command=win_media.capture_command(cam.device,cam.w,cam.h,cam.fps,cam.fmt)
        with patch.dict(os.environ,ARBO_MJPEG_QSV='auto'):
            (engine,cmd),fallback=list(win_media.camera_commands(cam))
            self.assertEqual(engine,'MJPEG QSV')
            self.assertEqual(fallback,('CPU',cam.command))
            self.assertLess(cmd.index('mjpeg_qsv'),cmd.index('-i'))
            self.assertEqual(cmd[cmd.index('-video_size')+1],'3840x2160')
            self.assertEqual(cmd[cmd.index('-framerate')+1],'15')
            self.assertEqual(cmd[cmd.index('-fps_mode')+1],'passthrough')
            for key,value in [('fmt','yuyv422'),('fmt',''),('fps',30),('device','dshow:0:USB Video')]:
                with patch.object(cam,key,value):
                    self.assertEqual(list(win_media.camera_commands(cam)),[fallback])
        with patch.dict(os.environ,ARBO_MJPEG_QSV='0'):
            self.assertEqual(list(win_media.camera_commands(cam)),[fallback])

    def test_uhd_capture_ownership_and_eof(self):
        import ctypes as C
        import io, threading
        from unittest.mock import Mock
        for overlap in (False,True):
            proc=Mock(stdout=io.BytesIO(b'AAAABBBBCCCCDD'))
            gen=win_media.read_frames(proc,threading.Event(),C.create_string_buffer(4),overlap)
            first=next(gen)
            self.assertEqual(first.raw,b'AAAA')
            second=next(gen)
            self.assertEqual(second.raw,b'BBBB')
            if overlap:
                self.assertIsNot(first,second)
                self.assertEqual(first.raw,b'AAAA')
            self.assertEqual(next(gen).raw,b'CCCC')
            self.assertRaises(StopIteration,next,gen)

    def test_uhd_capture_unblocks_pending_read(self):
        import ctypes as C
        import threading
        from unittest.mock import Mock
        proc=Mock()
        proc.poll.return_value=None
        blocked=threading.Event()
        release=threading.Event()
        proc.kill.side_effect=release.set
        def read(view):
            if not blocked.is_set():
                view[:]=b'ABCD'
                blocked.set()
                return 4
            release.wait(3)
            return 0
        proc.stdout.readinto.side_effect=read
        gen=win_media.read_frames(proc,threading.Event(),C.create_string_buffer(4),True)
        self.assertEqual(next(gen).raw,b'ABCD')
        gen.close()
        proc.kill.assert_called_once()

    def test_direct_uhd_pitch_and_mode_change(self):
        from windows import win_display as display
        from pi_media import direct_size
        from collections import deque
        from unittest.mock import Mock
        import ctypes as C
        self.assertTrue(direct_size(object(),1920,1080))
        self.assertFalse(direct_size(object(),3840,2160))
        d=display.Direct3D.__new__(display.Direct3D)
        d.free=deque([None])
        d.ready=deque()
        d.ptr=1
        d.lib=Mock()
        d.lib.present.return_value=1
        d.decode=Mock(return_value=1)
        d.presented=d.discarded=d.dropped=0
        d.playout=display.Playout(0)
        self.assertFalse(direct_size(d,2560,1440))
        self.assertTrue(direct_size(d,3840,2160))
        frame=d.free[0]
        self.assertEqual(len(frame),7680*2160)
        self.assertTrue(direct_size(d,3840,2160))
        self.assertIs(d.free[0],frame)
        self.assertFalse(direct_size(d,1920,1080))
        d.write(None,0,0,15,1,Mock(),1024)
        self.assertEqual(d.decode.call_args.args[-1],7680)
        d.pump()
        d.lib.present.assert_called_once_with(1,frame,7680*2160)
        src=C.create_string_buffer(7680*2160)
        src[-1]=97
        d.write(C.addressof(src),7680,0,15,1)
        self.assertEqual(d.ready[0][1][-1],b'a')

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
