import ctypes as C
import unittest
from unittest.mock import patch
from common import profile
from regie import routes
from ndi_media import Video, check_frame, fourcc, Stream, runtime

class Formats(unittest.TestCase):
    def test_profiles(self):
        for height,width in [(480,640),(720,1280),(1080,1920),(2160,3840)]:
            for fps in [24,25,30,50,60]:
                if height==2160 and fps>30:
                    with self.assertRaises(ValueError):
                        profile(height,fps)
                else:
                    self.assertEqual(profile(height,fps)[0],width)

    def test_default_and_override(self):
        command=routes({'version':1,'outputs':[dict(channel=1,pattern='detail'),
                         dict(channel=2,pattern='bars',height=2160,fps=25)]})
        for i,h,f in [(1,'1080','30'),(2,'2160','25')]:
            self.assertEqual(command[i][command[i].index('--height')+1],h)
            self.assertEqual(command[i][command[i].index('--fps')+1],f)

    def test_ndi_formats(self):
        frame=Video(3840,2160,fourcc('BGRA'),30000,1001,16/9,1,0,1,15360,None,0)
        check_frame(frame)
        for k,v in [('height',2161),('width',3841),('den',0),('num',60000),('data',None),
                    ('stride',100),('format',fourcc('UYVY')),('scan',0)]:
            old=getattr(frame,k)
            setattr(frame,k,v)
            with self.assertRaises(ValueError):
                check_frame(frame)
            setattr(frame,k,old)

    def test_release_and_padding(self):
        raw=C.create_string_buffer(80*16)
        raw[80]=b'X'
        def capture(_,ptr,*args):
            f=C.cast(ptr,C.POINTER(Video))
            f[0]=Video(16,16,fourcc('BGRX'),30,1,1,1,0,C.addressof(raw),80,None,0)
            return 1
        def consume(buf,*args):
            self.assertEqual(buf[64],b'X')
            raise ValueError('fin du test')
        with patch('ndi_media.runtime') as getlib:
            lib=getlib.return_value
            lib.recv_capture_v2.side_effect=capture
            with self.assertRaisesRegex(ValueError,'fin du test'):
                Stream('Test',consume).run()
            lib.recv_free_video_v2.assert_called_once()
            lib.recv_destroy.assert_called_once()

    def test_no_runtime(self):
        runtime.cache_clear()
        with patch('ndi_media.C.CDLL',side_effect=OSError):
            with self.assertRaisesRegex(RuntimeError,'absente'):
                runtime()
