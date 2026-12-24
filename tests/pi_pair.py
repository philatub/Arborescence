"""Rejouer deux séries VMX1 en mémoire à 30 i/s, sans encodeur concurrent, réseau ni écran."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as C
from pathlib import Path
import statistics
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import Codec, W, H, SIZE, MAX_PACKET
from receiver import code


def prepare(channel):
    enc=Codec(2)
    raw=C.create_string_buffer(SIZE)
    packet=C.create_string_buffer(MAX_PACKET)
    cache=[]
    try:
        for i in range(60):
            enc.pattern(raw,W,H,channel,i,1)
            n=enc.encode(enc.ctx,raw,4*W,packet,MAX_PACKET)
            if not 0<n<=MAX_PACKET:
                raise RuntimeError('Encodage VMX')
            cache.append(C.create_string_buffer(packet.raw[:n],n))
    finally:
        enc.close()
    return cache


def measure(seconds):
    frames=[prepare(i) for i in (1,2)]
    dec=[Codec(2),Codec(2)]
    out=[C.create_string_buffer(SIZE) for _ in dec]
    def decode(lane,i):
        codec=dec[lane]
        buf=frames[lane][i]
        if not codec.decode(codec.ctx,buf,len(buf),out[lane],W*4):
            raise RuntimeError('Décodage VMX')
        if code(out[lane])!=((lane+1)<<16|i):
            raise RuntimeError('Numéro incorrect')
    intervals=[]
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            start=time.monotonic()+.1
            cpu=time.process_time()
            for n in range(seconds*30):
                tick=start+n/30
                time.sleep(max(0,tick-time.monotonic()))
                jobs=[pool.submit(decode,lane,n%60) for lane in (0,1)]
                for job in jobs:
                    job.result()
                intervals.append(1000*(time.monotonic()-tick))
            cores=(time.process_time()-cpu)/(time.monotonic()-start)
    finally:
        for codec in dec:
            codec.close()
    print('Paires vérifiées',len(intervals),'après 33,33 ms',sum(x>1000/30 for x in intervals),
          'P95 ms',round(statistics.quantiles(intervals,n=100,method='inclusive')[94],2),
          'max ms',round(max(intervals),2),'cœurs',round(cores,2),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=30,choices=range(1,301),metavar='1..300')
    measure(parser.parse_args().seconds)
