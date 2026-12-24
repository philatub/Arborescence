"""Pi 4 dual DMA-BUF, physical 1080p outputs, numbered test sources only."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ndi_media
import pi_media
from pi_display import Direct, phase
from compare import rx_bytes

def p95(items):
    return round(statistics.quantiles(items,n=100,method='inclusive')[94],2) if len(items)>1 else None

def measure(a):
    targets=[a.host+':6501',a.host+':6502']
    if a.protocol=='NDI':
        names=ndi_media.discover(4)
        targets=[]
        for i in [1,2]:
            found=[name for name in names if name.endswith(' ('+a.name+'-'+str(i)+')')]
            if len(found)!=1:
                raise RuntimeError('Source de mire NDI absente ou ambiguë')
            targets.append(found[0])
    lanes=[]
    if a.app:
        import pi_app as ui
        app=ui.W.QApplication([])
        app.setQuitOnLastWindowClosed(False)
    workers=[]
    threads=[]
    displays=[]
    errors=[]
    def worker(stream):
        try:
            stream.run()
        except Exception as e:
            if not stream.stopped.is_set():
                errors.append(str(e))
    def pump(until):
        while time.monotonic_ns()<until:
            if a.app:
                app.processEvents()
                if any(not l.direct or not l.job for l in lanes):
                    raise RuntimeError([l.state.text() for l in lanes])
            for d in displays:
                if not a.app and d.pump():
                    raise RuntimeError('Sortie interrompue')
            if errors:
                raise RuntimeError(errors)
            time.sleep(.001)
    try:
        cls=ndi_media.Stream if a.protocol=='NDI' else pi_media.Stream
        for n in range(a.count):
            if a.app:
                lane=ui.Lane(n+1)
                lanes.append(lane)
                lane.protocol.setCurrentIndex(int(a.protocol=='NDI'))
                lane.source.setEditText(targets[n])
                names=[s.name() for s in ui.displays()]
                lane.screen.addItems(names)
                lane.screen.setCurrentIndex(names.index('HDMI-A-'+str(n+1)))
                lane.mode.setCurrentIndex(1)
                lane.sync.setChecked(a.protocol=='OMT' and not a.live)
                lane.action(True)
                if not lane.direct:
                    raise RuntimeError('Mode direct indisponible '+lane.state.text())
                lane.direct.probe=True
                displays.append(lane.direct)
                continue
            d=Direct('HDMI-A-'+str(n+1),a.protocol=='OMT' and not a.live,a.yuv,True)
            displays.append(d)
            workers.append(cls(targets[n],None,d))
        for s in workers:
            t=threading.Thread(target=worker,args=(s,),daemon=True)
            threads.append(t)
            t.start()
        pump(time.monotonic_ns()+4_000_000_000)
        for d in displays:
            if not d.lib.entered(d.ptr) or not d.presented:
                raise RuntimeError('Pas de retour de présentation sur le HDMI demandé')
        net=rx_bytes()
        cpu=time.process_time()
        start=time.monotonic_ns()
        wall=time.time()
        end=start+a.seconds*10**9
        pump(end)
        cores=(time.process_time()-cpu)/a.seconds
        mbps=(rx_bytes()-net)*8/1e6/a.seconds
        pump(end+130000000)
        stats=[]
        nums=[]
        for i,d in enumerate(displays):
            rows=[(c,t,f) for c,t,f in d.feedback if start<=t<end]
            if len(rows)<3:
                raise RuntimeError('Présentation interrompue')
            wrong=sum(c>>16!=i+1 for c,t,f in rows)
            values={c&65535:t for c,t,f in rows if c>>16==i+1}
            nums.append(values)
            gaps=[(t2-t1)/1e6 for (_,t1,_),(_,t2,_) in zip(rows,rows[1:])]
            skipped=sum(((b-x)&65535)-1 for x,b in zip(values,list(values)[1:]))
            stats.append(dict(screen=i+1,presented=len(rows),unique=len(values),
                fps=round(len(values)/a.seconds,2),wrong=wrong,skipped=skipped,
                interval_p95=p95(gaps),max_interval=round(max(gaps),2),
                zero_copy=sum(bool(f&8) for _,_,f in rows)))
        matched=[abs(t-nums[-1][k])/1e6 for k,t in nums[0].items() if k in nums[-1]]
        print(json.dumps(dict(protocol=a.protocol,wall=wall,seconds=a.seconds,yuv=displays[0].yuv,app=a.app,planar=bool(displays[0].planar),
            clocked=displays[0].clk,cores=round(cores,3),Mbps=round(mbps,2),
            outputs=stats,paired=len(matched),skew_p95=p95(matched),
            skew_median=round(statistics.median(matched),2) if matched else None,
            skew_max=round(max(matched),2) if matched else None,
            skew_over_refresh=sum(x>1000/60 for x in matched),
            skew_over_half_refresh=sum(x>500/60 for x in matched),
            final_delay_ms={name:ns/1e6 for name,ns in phase.offset.items()})),flush=True)
    finally:
        for lane in lanes:
            lane.closing=True
            lane.stop()
        for lane in lanes:
            if lane.job:
                lane.job.thread.join()
        for s in workers:
            s.stop()
        for t in threads:
            t.join()
        for d in displays:
            d.close()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('protocol',choices=['OMT','NDI'])
    p.add_argument('--host',required=True)
    p.add_argument('--name',default='Arbo-Mire')
    p.add_argument('--seconds',type=int,default=30)
    p.add_argument('--count',type=int,choices=[1,2],default=2)
    p.add_argument('--app',action='store_true',help='Use actual PyQt lanes and their timers')
    p.add_argument('--live',action='store_true')
    p.add_argument('--yuv',action='store_true')
    a=p.parse_args()
    if not 1<=a.seconds<=300:
        p.error('Durée hors plage')
    measure(a)
