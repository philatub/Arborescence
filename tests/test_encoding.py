import ctypes as C
from types import SimpleNamespace
import unittest
from unittest.mock import patch,Mock
from common import CODEC_PATH,Codec,native,I,P,OMT_PROFILES,omt_target,sampling_options
from pi_media import SendMeter,Camera
import ndi_media

class Encoder(unittest.TestCase):
    def test_quality(self):
        self.assertEqual([omt_target(2160,15,p) for p in OMT_PROFILES],[52.43,78.64,157.29])
        self.assertEqual(omt_target(1080,60,'SQ'),209.72)
        self.assertEqual(sampling_options('UYVY-CSI'),['422'])
        self.assertEqual(sampling_options('YUV420'),['420'])
        self.assertEqual(sampling_options('yuyv422'),['420','422'])
        for option in [dict(threads=-1),dict(threads=True),dict(quality='no'),dict(sampling='422')]:
            with self.assertRaises(ValueError):
                Camera('127.0.0.1',0,'csi:0',3840,2160,15,'Test',print,'YUV420',**option)

    def test_telemetry(self):
        cam=SimpleNamespace(w=3840,h=2160,fps=15,quality='HQ',threads=4,sampling='420',notify=Mock())
        with patch('pi_media.time.monotonic',side_effect=[1,3,5]):
            meter=SendMeter(cam)
            meter.add(1000000,.96,.99,0xffffffff)
            meter.add(1000000,2.96,2.99,0)
            self.assertEqual(cam.stats['lost'],0)
            meter.add(1000000,4.96,4.99,2)
            self.assertEqual((cam.stats['lost'],cam.stats['frames'],cam.stats['lossPct']),(1,3,25))
            self.assertEqual((cam.stats['encodeMs'],cam.stats['mbps'],cam.stats['ratio']),(30,4,12.44))
        with patch('pi_media.time.monotonic',side_effect=[1,3]):
            meter=SendMeter(cam)
            meter.add(0,1,1,None)
            meter.add(0,3,3,None)
            self.assertTrue(cam.stats['estimated'])
            self.assertEqual(cam.stats['lost'],29)
            self.assertNotIn('mbps',cam.stats)

    def test_ndi(self):
        for preview,bandwidth in [(True,0),(False,100)]:
            with patch('ndi_media.runtime') as runtime:
                stream=ndi_media.Stream('Test',None,preview=preview)
                stream.stop()
                stream.run()
                cfg=runtime.return_value.recv_create_v3.call_args.args[0]._obj
                self.assertEqual(cfg.bandwidth,bandwidth)

    @unittest.skipUnless(CODEC_PATH.exists(),'Compiler le codec')
    def test_422(self):
        enc=native(C.CDLL(str(CODEC_PATH)),'ar_encode422',I,P,P,I,I,P,I)
        w,h=640,480
        raw=C.create_string_buffer(bytes((80,126,200,126))*(w*h//2))
        packet=C.create_string_buffer(w*h*4)
        pixels=C.create_string_buffer(w*h*4)
        for q in OMT_PROFILES:
            v=Codec(4,w,h,601,q)
            d=Codec(2,w,h,601)
            try:
                n=enc(v.ctx,raw,w,h,packet,len(packet))
                self.assertGreater(n,0)
                self.assertTrue(d.decode(d.ctx,packet,n,pixels,w*4))
                self.assertGreater(pixels[2][0],pixels[0][0]+60)
            finally:
                v.close()
                d.close()
