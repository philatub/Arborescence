"""Opt-in live NDI loop, announced on the LAN. Synthetic images only."""
import ctypes as C
from pathlib import Path
import sys
import threading
import time
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ndi_media import Publisher, Stream, discover

def run(fmt):
    name='Arbo-test-'+uuid.uuid4().hex[:8]
    pub=Publisher(name)
    stream=worker=None
    samples=[]
    errors=[]
    try:
        sources=[s for s in discover(3) if name in s]
        if len(sources)!=1:
            raise RuntimeError('Source de test introuvable')
        def receive(buf,w,h,pts,num,den):
            assert (w,h)==(640,480) and num==30*den
            samples.append(tuple(memoryview(buf).cast('B')[:3]))
        stream=Stream(sources[0],receive)
        def reader():
            try:
                stream.run()
            except Exception as e:
                errors.append(e)
        worker=threading.Thread(target=reader)
        worker.start()
        raw=C.create_string_buffer(640*480*4)
        if fmt=='I420':
            C.memset(raw,126,640*480)
            C.memset(C.byref(raw,640*480),80,640*480//4)
            C.memset(C.byref(raw,640*480*5//4),200,640*480//4)
        else:
            raw.raw=bytes([40,90,200,255])*(640*480)
        until=time.monotonic()+8
        while len(samples)<20 and not errors and time.monotonic()<until:
            if pub.connected(100):
                pub.send(raw,640,480,30,fmt)
            time.sleep(1/30)
        if errors:
            raise errors[0]
        print(fmt,len(samples),samples[-1:] or 'sans vidéo')
        assert len(samples)>=20 and samples[-1][2]>samples[-1][0]+60
    finally:
        if stream:
            stream.stop()
        if worker:
            worker.join(timeout=3)
        pub.close()

if __name__=='__main__':
    for fmt in ['I420','BGRX']:
        run(fmt)
