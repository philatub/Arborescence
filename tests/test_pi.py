import ctypes as C
import unittest
from unittest.mock import patch
from common import Codec, CAP, ROOT, P, I, native
from pi_media import capture_command, endpoint


class Interfaces(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(endpoint('omt://pi.local:6501'),('pi.local',6501))
        for bad in ['bad:0','bad:70000','bad','a/b:700','x;ls:123']:
            with self.assertRaises(ValueError):
                endpoint(bad)

    def test_usb_modes(self):
        from pi_media import parse_modes
        modes=parse_modes("""[0]: 'YUYV'
             Size: Discrete 1920x1080
               Interval: Discrete 0.200s (5.000 fps)
           [1]: 'MJPG'
             Size: Discrete 1920x1080
               Interval: Discrete 0.033s (30.000 fps)""")
        self.assertEqual(len(modes),2)
        with patch('pi_media.usb_modes',return_value=modes):
            cmd=capture_command('/dev/video7',1920,1080,30)
            self.assertIn('mjpeg',cmd)
            self.assertIn('passthrough',cmd)
            with self.assertRaises(ValueError):
                capture_command('/dev/video7',1920,1080,60)

    @patch('pi_media.usb_modes',return_value=[])
    def test_select_camera(self,_):
        self.assertIn('/dev/video7',capture_command('/dev/video7',640,480,30))
        with patch('pi_media.shutil.which',return_value='/usr/bin/rpicam-vid'):
            args = capture_command('csi:2',1280,720,30)
            self.assertEqual(args[args.index('--camera')+1],'2')
        with self.assertRaises(ValueError):
            capture_command('/dev/videoX',640,480,30)

    @unittest.skipUnless((ROOT/'build/libarbo.so').exists(),'Compiler le codec avant le test')
    def test_yuv(self):
        enc = native(C.CDLL(str(ROOT/'build/libarbo.so')),'ar_encode420',I,P,P,I,I,P,I)
        for w,h in [(640,480),(1280,720),(1920,1080)]:
            v = Codec(2,w,h,601 if h==480 else 709)
            d = Codec(2,w,h,601 if h==480 else 709)
            try:
                raw = C.create_string_buffer(w*h*3//2)
                packet = C.create_string_buffer(CAP)
                out = C.create_string_buffer(w*h*4)
                C.memset(raw,126,w*h)
                C.memset(C.byref(raw,w*h),80,w*h//4)
                C.memset(C.byref(raw,w*h*5//4),200,w*h//4)
                size=enc(v.ctx,raw,w,h,packet,CAP)
                self.assertGreater(size,0)
                self.assertTrue(d.decode(d.ctx,packet,size,out,w*4))
                self.assertGreater(out[2][0],out[0][0]+60)
            finally:
                v.close()
                d.close()
