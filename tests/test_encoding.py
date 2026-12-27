import ctypes as C
from types import SimpleNamespace
import unittest
from unittest.mock import patch,Mock
from common import CODEC_PATH,Codec,native,I,P,OMT_PROFILES,omt_target,sampling_options
from pi_media import SendMeter,Camera
import ndi_media

class Encoder(unittest.TestCase):
    def test_stage_metrics(self):
        cam=SimpleNamespace(w=3840,h=2160,fps=15,quality='HQ',threads=4,sampling='420',notify=Mock())
        with patch('pi_media.time.monotonic',side_effect=[1,3,5]):
            meter=SendMeter(cam)
            meter.add(1000000,.96,.99,None,.95,.99)
            meter.add(1000000,2.96,2.97,None,2.95,2.98)
            timings=cam.stats['timingMs']
            for name,ms in [('captureInterval',2000),('captureWait',10),('encode',10),
                            ('writeWait',10),('write',20)]:
                self.assertEqual(timings[name],[ms]*3)
            meter.add(0,4.96,4.96,None,4.95)
            self.assertEqual(cam.stats['timingMs']['ndiCall'],[40]*3)
            self.assertNotIn('encode',cam.stats['timingMs'])

    def test_payload_is_unchanged(self):
        from pi_media import write_payload
        data=bytes(range(256))*520+b'end'
        for paced in (False,'paced','spread','balanced'):
            sock=Mock()
            with patch('pi_media.time.sleep') as wait:
                write_payload(sock,memoryview(data),paced)
                self.assertEqual(b''.join(c.args[0] for c in sock.sendall.call_args_list),data)
                if not paced:
                    wait.assert_not_called()
                    sock.sendall.assert_called_once()
                else:
                    self.assertEqual(len(sock.sendall.call_args_list[0].args[0]),
                                     {'spread':32768,'balanced':16384,'paced':8192}[paced])

    def test_pacing_scope(self):
        from pi_media import tcp_policy
        with patch.dict('os.environ',ARBO_OMT_PACING='auto'),patch('sys.platform','win32'):
            self.assertEqual(tcp_policy(3840,2160,15,'HQ',None),'balanced')
            self.assertEqual(tcp_policy(3840,2160,15,'HQ','direct'),'direct')
            self.assertEqual(tcp_policy(3840,2160,15,'SQ',None),'direct')
            self.assertEqual(tcp_policy(1920,1080,30,'HQ',None),'direct')
            with self.assertRaises(ValueError):
                tcp_policy(3840,2160,15,'HQ','unknown')
        with patch('sys.platform','linux'):
            self.assertEqual(tcp_policy(3840,2160,15,'HQ',None),'direct')

    def test_tcp_sample_per_stats_window(self):
        cam=SimpleNamespace(w=3840,h=2160,fps=15,quality='HQ',threads=4,sampling='420',notify=Mock())
        probe=Mock(side_effect=[{'timeoutEpisodes':2},None])
        meter=SendMeter(cam,probe,'spread')
        with patch('pi_media.time.monotonic',side_effect=[1,2,3,5]):
            for t in (1,2,3):
                meter.add(1000000,t-.02,t-.01,None)
            probe.assert_called_once()
            self.assertEqual(cam.stats['tcpMode'],'spread')
            self.assertEqual(cam.stats['tcp']['timeoutEpisodes'],2)
            meter.add(1000000,4.98,4.99,None)
            self.assertIsNone(cam.stats['tcp'])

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
