"""Independent paired UHD receivers. No pixels written to disk. Times are monotonic."""
import argparse
import ctypes as C
import json
import math
from pathlib import Path
import statistics
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ndi_media
import pi_media
from common import native, CODEC_PATH, I, P, LATENCIES
from mac.dual_playout import Queue, HZ, NS, tick_time

W,H,FPS=3840,2160,15


class Lane:
    """One buffer per VMX decoder. NDI lends a surface until consume() returns."""
    yuv=packed_uyvy=True
    fallback=False

    def __init__(self, protocol, source, consume, rgb=False, reserve=None):
        self.queue=reserve if hasattr(reserve,"submit") else (Queue(reserve,W,H) if reserve is not None else None)
        self.consume=consume
        self.error=None
        self.done=threading.Event()
        self.samples=[]
        self.decode=None
        if protocol=='OMT' and not rgb:
            self.decode=native(C.CDLL(str(CODEC_PATH)),'ar_decode422',I,P,P,I,P,I)
            if self.queue is None:
                self.pixels=C.create_string_buffer(W*H*2)
        cls=ndi_media.Stream if protocol=='NDI' else pi_media.Stream
        self.stream=cls(source,self.rgb,direct=None if rgb else self)
        self.stream.measure=True
        self.thread=threading.Thread(target=self.run,daemon=True)

    def accept_size(self,w,h):
        return (w,h)==(W,H)

    def rgb(self,buf,w,h,pts,n,d):
        if not self.accept_size(w,h):
            raise ValueError('3840 × 2160 requis')
        self.frame(C.addressof(buf),w*4,pts,n,d,getattr(self.stream,'last_timing',None))

    def write(self,src,stride,pts,num,den,codec=None,length=0):
        timing=None
        slot=None
        if codec:
            slot=self.queue.acquire(time.monotonic_ns()) if self.queue else self.pixels
            start=time.monotonic()
            if not self.decode(codec.ctx,src,length,slot,W*2):
                raise ValueError('Décodage VMX impossible')
            timing=(self.stream.last_timing[0],time.monotonic()-start)
            src,stride=C.addressof(slot),W*2
        self.frame(src,stride,pts,num,den,timing,slot)

    def frame(self,src,stride,pts,num,den,timing,slot=None):
        if den<=0 or num!=FPS*den:
            raise ValueError('Cadence attendue 15 i/s')
        now=time.monotonic()
        if self.queue:
            if slot is None:
                slot=self.queue.copy(src,stride)
            self.queue.submit(slot,pts,time.monotonic_ns())
        elif self.consume is not None:
            self.consume(src,stride,pts)
        self.samples.append((now,pts,*(timing or (None,None))))

    def run(self):
        try:
            self.stream.run()
        except Exception as exc:
            if not self.stream.stopped.is_set():
                self.error=exc
        finally:
            # Release the decoder's references to this lane and its UHD pool.
            self.stream.direct=None
            self.stream.deliver=None
            self.done.set()


def stats(rows,start,seconds):
    window=[r for r in rows if start<=r[0]<start+seconds]
    if len(window)<2:
        raise ValueError('Fenêtre sans vidéo exploitable')
    gaps=[(b[0]-a[0])*1000 for a,b in zip(window,window[1:])]
    ordered=sorted(gaps)
    edges=[1000*(window[0][0]-start),1000*(start+seconds-window[-1][0])]
    pts=[(b[1]-a[1])/10000 for a,b in zip(window,window[1:])]
    valid=window[0][1]>0 and min(pts)>0
    data=dict(frames=len(window),fps=round(len(window)/seconds,4),
              p95Ms=round(ordered[math.ceil(.95*len(gaps))-1],2),
              p99Ms=round(ordered[math.ceil(.99*len(gaps))-1],2),
              maxMs=round(max(gaps),2),edgesMs=[round(v,2) for v in edges],
              over100=sum(g>100 for g in gaps),over200=sum(g>200 for g in gaps),
              over400=sum(g>400 for g in gaps),ptsOver100=sum(g>100 for g in pts) if valid else None)
    if window[0][2] is not None:
        data.update(readMs=round(statistics.mean(r[2] for r in window)*1000,3),
                    decodeMs=round(statistics.mean(r[3] for r in window)*1000,3),
                    readOver100=sum(r[2]>.1 for r in window))
    return data


def run(protocol,sources,seconds,rgb=False,trace=None,consumers=(None,None),reserve=None,metal=False):
    """Callbacks receive borrowed (address, stride, pts) valid until return only.

    With a reserve, callbacks run serially on the caller's thread and must not
    block. Otherwise each callback runs directly on its own decoder thread.
    """
    if protocol not in ('NDI','OMT'):
        raise ValueError('Protocole attendu · NDI ou OMT')
    if reserve is not None and (rgb or type(reserve) is not int or reserve not in LATENCIES):
        raise ValueError('Réserve UYVY uniquement · 0, 1, 2, 4 ou 6')
    if (len(sources)!=2 or sources[0]==sources[1] or len(consumers)!=2 or
            type(seconds) is not int or not 1<=seconds<=600):
        raise ValueError('Deux sources distinctes et une durée de 1 à 600 secondes sont requises')
    if trace and Path(trace).exists():
        raise FileExistsError(trace)
    if protocol=='NDI':
        ndi_media.runtime()
    renderer=pair=None
    if metal:
        if reserve!=6 or any(cb is not None for cb in consumers):
            raise ValueError('Metal utilise la réserve adaptative et son propre rendu')
        from mac.paired_clock import PairClock
        from mac.paired_metal import Metal
        renderer=Metal()
        pair=PairClock(renderer,time.monotonic_ns())
    lanes=[]
    try:
        for i,(name,cb) in enumerate(zip(sources,consumers)):
            lanes.append(Lane(protocol,name,cb,rgb,pair.lanes[i] if pair else reserve))
    except BaseException:
        if renderer:
            renderer.close()
        raise
    def check():
        for i,lane in enumerate(lanes,1):
            if lane.done.is_set():
                raise RuntimeError(f'Réception interrompue sur la voie {i}') from lane.error
    try:
        until=time.monotonic()+18
        for lane in lanes:
            lane.thread.start()
        while not all(l.samples for l in lanes):
            check()
            if time.monotonic()>=until:
                raise TimeoutError('Une caméra ne fournit aucune image')
            time.sleep(.025)
        start=time.monotonic()+5
        end=start+seconds
        next_report=start+60
        cpu=None
        origin=time.monotonic_ns()
        index=0
        if pair:
            pair.origin=origin
        while time.monotonic()<end:
            check()
            now=time.monotonic()
            if now>=start and cpu is None:
                cpu=time.process_time()
            if now>=next_report:
                print(json.dumps(dict(elapsed=int(next_report-start),minute=[
                    stats(l.samples,next_report-60,60) for l in lanes])),flush=True)
                next_report+=60
            if reserve is None:
                time.sleep(max(0,min(.05,end-time.monotonic())))
            else:
                tick=time.monotonic_ns()
                if pair:
                    pair.step(tick)
                else:
                    for lane in lanes:
                        lane.queue.present(tick,lane.consume)
                # Skip missed ticks instead of emitting a catch-up burst.
                index=max(index+1,(time.monotonic_ns()-origin)*HZ//NS+1)
                time.sleep(max(0,min(end,tick_time(origin,index)/NS)-time.monotonic()))
        if cpu is None:
            raise TimeoutError('Fenêtre de mesure indisponible')
        used=time.process_time()-cpu
        check()
    finally:
        for lane in lanes:
            lane.stream.stop()
        for lane in lanes:
            if lane.thread.ident is not None:
                lane.thread.join(timeout=5)
        # A late native decoder must never write through a freed Metal pointer.
        if renderer and not any(l.thread.is_alive() for l in lanes):
            renderer.close()
    results=[]
    for lane in lanes:
        if lane.thread.is_alive() or lane.error:
            raise RuntimeError('Arrêt incomplet') from lane.error
        item=stats(lane.samples,start,seconds)
        if protocol=='NDI':
            item['sdkWithWarmup']=lane.stream.performance
        if lane.queue:
            item['playout']=lane.queue.report(round(start*NS),round(end*NS))
        results.append(item)
    if trace:
        with Path(trace).open('x') as out:
            timeline=[[(t-round(start*NS))/NS,*rest] for t,*rest in pair.frames] if pair else []
            json.dump(dict(duration=seconds,paired=timeline,lanes=[[(t-start,*rest) for t,*rest in l.samples]
                for l in lanes]),out)
    paired=pair.report(round(start*NS),round(end*NS)) if pair else None
    return dict(protocol=protocol,seconds=seconds,reserve=reserve,paired=paired,format='BGRX' if rgb else 'UYVY',
                cpuPercent=round(100*used/seconds,2),lanes=results)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('protocol',choices=['OMT','NDI'])
    p.add_argument('source',nargs=2)
    p.add_argument('--seconds',type=int,default=600)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--rgb',action='store_true')
    modes.add_argument('--reserve',type=int,choices=LATENCIES,help='60 Hz playout, 6 = adaptive')
    p.add_argument('--metal',action='store_true',help='Paired adaptive Metal output on Apple silicon')
    p.add_argument('--trace',type=Path)
    p.add_argument('--peers',nargs=2,help='Resolve two NDI camera suffixes via their private IPv4 addresses')
    a=p.parse_args()
    if a.metal:
        if a.rgb or a.reserve not in (None,6):
            p.error('--metal requires adaptive UYVY')
        a.reserve=6
    if a.peers:
        if a.protocol!='NDI':
            p.error('--peers requires NDI')
        for i,ip in enumerate(a.peers):
            suffix=' ('+a.source[i]+')'
            matches={v for v in ndi_media.discover(2,ip,peer_only=True) if v.endswith(suffix)}
            if len(matches)!=1:
                p.error('Source NDI absente ou ambiguë')
            a.source[i]=matches.pop()
    print(json.dumps(run(a.protocol,a.source,a.seconds,a.rgb,a.trace,reserve=a.reserve,metal=a.metal)),flush=True)
