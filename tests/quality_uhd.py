"""Offline luminance comparison using one reproducible source. No camera or network."""
import ctypes as C
import math
from pathlib import Path
import random
import statistics
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import I,P,Codec,MAX_PACKET,OMT_PROFILES,CODEC_PATH,native

def main():
    w,h=3840,2160
    size=w*h
    src=C.create_string_buffer(size*3//2)
    dst=C.create_string_buffer(size*2)
    packet=C.create_string_buffer(MAX_PACKET)
    lib=C.CDLL(str(CODEC_PATH))
    encode=native(lib,'ar_encode420',I,P,P,I,I,P,I)
    decode=native(lib,'ar_decode422',I,P,P,I,P,I)
    # Vertical gradient, checker detail at six scales and low amplitude noise.
    rng=random.Random(67)
    levels=bytes((i%11 for i in range(256)))
    rows=[]
    for y in range(h):
        line=b''.join(bytes([42+y*152//h+24*((x ^ (y//step))&1)])*step
                      for step in (2,4,8,16,32,64) for x in range(640//step))
        noise=rng.randbytes(w).translate(levels)
        rows.append(bytes(v+n-5 for v,n in zip(line,noise)))
    ref=b''.join(rows)
    C.memset(src,128,len(src))
    C.memmove(src,ref,size)
    for profile in OMT_PROFILES:
        coder=Codec(4,w,h,709,profile)
        decoder=Codec(4,w,h)
        try:
            bits=[]
            quality=[]
            for i in range(56):
                n=encode(coder.ctx,src,w,h,packet,MAX_PACKET)
                assert n>0
                if i>=48:
                    assert decode(decoder.ctx,packet,n,dst,w*2)
                    y=dst.raw[1::2]
                    mse=sum((a-b)**2 for a,b in zip(ref,y))/size
                    quality.append(10*math.log10(255**2/max(1e-12,mse)))
                    bits.append(n)
            print(profile,round(statistics.mean(bits)*15*8e-6,2),'Mbit/s · PSNR Y',
                  round(statistics.mean(quality),2),'dB',flush=True)
        finally:
            coder.close()
            decoder.close()
if __name__=='__main__':
    main()
