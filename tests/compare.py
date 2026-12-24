"""Measure decoded frames and receiver CPU. Only transmit an explicit test pattern."""
import argparse
import ctypes as C
import json
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ndi_media
import pi_media
from common import Codec, deadline, wait_until, profile, ROOT

def publish(args):
    w,_=profile(args.height,args.fps)
    h=args.height
    codec=Codec(3,w,h)
    pix=C.create_string_buffer(w*h*4)
    pubs=[]
    try:
        for i in range(args.count):
            pubs.append(ndi_media.Publisher(args.name+'-'+str(i+1)))
        end=time.monotonic()+args.seconds
        frame=0
        while time.monotonic()<end:
            frame=max(frame+1,time.time_ns()*args.fps//10**9)
            wait_until(deadline(frame,args.fps))
            for i,pub in enumerate(pubs):
                if pub.connected():
                    codec.pattern(pix,w,h,i+1,frame&65535,not args.bars)
                    pub.send(pix,w,h,args.fps,'BGRX')
    finally:
        for pub in pubs:
            pub.close()
        codec.close()

def rx_bytes():
    counter=Path('/sys/class/net/eth0/statistics/rx_bytes')
    return int(counter.read_text()) if counter.exists() else None

def measure(args):
    w,_=profile(args.height,args.fps)
    if args.protocol=='NDI':
        names=ndi_media.discover(3)
        sources=[]
        for i in range(args.count):
            found=[name for name in names if name.endswith(' ('+args.name+'-'+str(i+1)+')')]
            if len(found)!=1:
                raise RuntimeError('Source de mire NDI absente ou ambiguë')
            sources.append(found[0])
        stream=ndi_media.Stream
    else:
        sources=[args.host+':'+str(6501+i) for i in range(args.count)]
        stream=pi_media.Stream
    times=[[] for _ in sources]
    errors=[]
    threads=[]
    workers=[]
    def receive(i,buf,width,height,pts,num,den):
        if (width,height)!=(w,args.height) or num!=args.fps*den:
            raise ValueError('Format inattendu')
        times[i].append(time.monotonic())
    def work(s):
        try:
            s.run()
        except Exception as e:
            if not s.stopped.is_set():
                errors.append(str(e))
    try:
        for i,source in enumerate(sources):
            s=stream(source,lambda *a,idx=i:receive(idx,*a))
            workers.append(s)
            t=threading.Thread(target=work,args=(s,),daemon=True)
            threads.append(t)
            t.start()
        limit=time.monotonic()+12
        while not all(times) and not errors and time.monotonic()<limit:
            time.sleep(.05)
        if errors or not all(times):
            raise RuntimeError(errors or 'Aucune image')
        time.sleep(2)
        start=time.monotonic()
        cpu=time.process_time()
        data=rx_bytes()
        time.sleep(args.seconds)
        end=time.monotonic()
        cpu=time.process_time()-cpu
        duration=end-start
        mbps=round((rx_bytes()-data)*8/1e6/duration,2) if data is not None else None
        if errors:
            raise RuntimeError(errors)
        rows=[]
        for ts in times:
            sample=[t for t in ts if start<=t<end]
            if len(sample)<3 or end-sample[-1]>1:
                raise RuntimeError('Flux interrompu')
            gaps=[(b-a)*1000 for a,b in zip(sample,sample[1:])]
            rows.append(dict(frames=len(sample),fps=round(len(sample)/duration,2),
                             p95_interval_ms=round(statistics.quantiles(gaps,n=100,method='inclusive')[94],2)))
        print(json.dumps(dict(protocol=args.protocol,seconds=round(duration,2),height=args.height,
                              target=args.fps,cpu_cores=round(cpu/duration,3),eth0_Mbps=mbps,
                              streams=rows)),flush=True)
    finally:
        for s in workers:
            s.stop()
        for t in threads:
            t.join(timeout=5)

def local(args):
    cmd=[sys.executable,str(ROOT/'tests/lan.py'),'127.0.0.1','127.0.0.1']
    if args.protocol=='NDI':
        cmd=[sys.executable,__file__,'publish','NDI','--name',args.name,'--count',str(args.count)]
    if args.bars:
        cmd.append('--bars')
    p=subprocess.Popen(cmd+['--height',str(args.height),'--fps',str(args.fps),
                            '--seconds',str(args.seconds+25)],stdout=subprocess.DEVNULL)
    try:
        time.sleep(1)
        if p.poll() is not None:
            raise RuntimeError('Émetteur arrêté')
        args.host='127.0.0.1'
        measure(args)
    finally:
        p.terminate()
        p.wait(timeout=6)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['publish','measure','local'])
    p.add_argument('protocol',choices=['NDI','OMT'])
    p.add_argument('--bars',action='store_true',help='Mire de barres à faible débit pour la source')
    p.add_argument('--host',default='127.0.0.1')
    p.add_argument('--count',type=int,choices=[1,2],default=1)
    p.add_argument('--name',default='Arbo-Mire')
    p.add_argument('--height',type=int,default=1080)
    p.add_argument('--fps',type=int,default=30)
    p.add_argument('--seconds',type=int,default=15)
    args=p.parse_args()
    if args.mode=='publish' and args.protocol=='OMT':
        p.error('Pour publier la mire OMT, utiliser tests/lan.py avec les deux adresses')
    if not 1<=args.seconds<=7200:
        p.error('Durée hors plage')
    globals()[args.mode](args)
