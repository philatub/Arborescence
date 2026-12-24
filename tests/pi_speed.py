"""Measure pure BGRX decode throughput without any network jitter or display."""
import ctypes as C
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import Codec, CAP, SIZE, W, H

def measure(w,h,detail):
    raw = C.create_string_buffer(SIZE)
    data = C.create_string_buffer(CAP)
    enc = Codec(2,w,h)
    enc.pattern(raw,w,h,1,321,detail)
    size=enc.encode(enc.ctx,raw,w*4,data,CAP)
    enc.close()
    if not 0<size<=CAP:
        raise RuntimeError('VMX encode')
    print(f'{w}x{h} · détail {detail} · {size} octets',flush=True)
    for count in (1,2,3,4):
        dec=Codec(count,w,h)
        def once():
            if not dec.decode(dec.ctx,data,size,raw,w*4):
                raise RuntimeError('VMX decode')
        once()
        n=0
        start=time.monotonic()
        while time.monotonic()-start<2:
            once()
            n+=1
        elapsed=time.monotonic()-start
        dec.close()
        print(f'{count} thread(s) · {n/elapsed:.2f} i/s · {1000*elapsed/n:.2f} ms',flush=True)


if __name__=='__main__':
    for w,h in [(W,H),(1280,720)]:
        for detail in (0,1):
            measure(w,h,detail)
