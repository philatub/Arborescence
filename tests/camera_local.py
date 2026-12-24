"""Private camera qualification. No file output or LAN announcement."""
import sys
import time
import threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pi_media import Camera, Stream

samples=[]
errors=[]

def collect(_,w,h,pts,n,d):
    assert (w,h,n,d)==(1920,1080,30,1)
    if samples:
        assert pts>samples[-1]
    samples.append(pts)


def execute(worker):
    try:
        worker.run()
    except Exception as exc:
        if not worker.stopped.is_set():
            errors.append(str(exc))


if __name__=='__main__':
    source = Camera('127.0.0.1',0,sys.argv[1],1920,1080,30,'Test',print)
    sink = Stream(f'127.0.0.1:{source.port}',collect)
    jobs=[threading.Thread(target=execute,args=(w,),daemon=True) for w in [source,sink]]
    for t in jobs:
        t.start()
    try:
        start=time.monotonic()
        while not errors and len(samples)<150 and time.monotonic()-start<20:
            time.sleep(.05)
    finally:
        sink.stop()
        source.stop()
        for t in jobs:
            t.join(timeout=3)
    print('Images décodées',len(samples),'erreurs',errors)
    if len(samples)>1:
        print('Images/s',round((len(samples)-1)*1e7/(samples[-1]-samples[0]),2))
    sys.exit(int(bool(errors) or len(samples)<150 or any(t.is_alive() for t in jobs)))
