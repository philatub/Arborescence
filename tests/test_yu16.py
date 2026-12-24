import ctypes as C
import sys
import unittest
from common import ROOT, I, P, native, Codec, SIZE, MAX_PACKET

@unittest.skipUnless(sys.platform=='linux' and (ROOT/'build/libarbo.so').exists(),'Pi ARM64 requis')
class Planar(unittest.TestCase):
    def test_exact_planes(self):
        lib=C.CDLL(str(ROOT/'build/libarbo.so'))
        if not hasattr(lib,'ar_decode_yu16'):
            self.skipTest('Décodeur YU16 absent')
        planar=native(lib,'ar_decode_yu16',I,P,P,I,P,I)
        packed=native(lib,'ar_decode422',I,P,P,I,P,I)
        span=1920*1088
        visible=1920*1080
        pix=C.create_string_buffer(SIZE)
        packet=C.create_string_buffer(MAX_PACKET)
        ref=C.create_string_buffer(visible*2)
        out=C.create_string_buffer(span*2+128)
        enc=Codec(2)
        dec=Codec(2)
        check=Codec(2)
        try:
            for i in [0,1,7,30,1234,65535]:
                enc.pattern(pix,1920,1080,1,i,int(i>0))
                n=enc.encode(enc.ctx,pix,1920*4,packet,MAX_PACKET)
                self.assertGreater(n,0)
                self.assertTrue(packed(check.ctx,packet,n,ref,3840))
                self.assertFalse(planar(dec.ctx,packet,n,out,span*2-1))
                self.assertTrue(planar(dec.ctx,packet,n,out,span*2))
                payload=out.raw
                self.assertTrue(ref.raw[1::2]==payload[:visible],'Y')
                self.assertTrue(ref.raw[::4]==payload[span:span+visible//2],'U')
                self.assertTrue(ref.raw[2::4]==payload[span*3//2:span*3//2+visible//2],'V')
                self.assertTrue(payload[span*2:]==bytes(128))
        finally:
            enc.close()
            dec.close()
            check.close()
