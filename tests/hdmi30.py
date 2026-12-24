"""Measure both Qt outputs with Arborescence numbered patterns in 1080p30."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pi_app as ui
import ndi_media
from compare import rx_bytes

def p95(items):
    return round(statistics.quantiles(items,n=100,method='inclusive')[94],2) if len(items)>1 else None

def read_counter(img):
    code=0
    for i in range(20):
        code=2*code+((img.pixel((2*i+1)*48,945)&255)>128)
    return code

class Probe(ui.Output):
    def __init__(self,number,*args):
        self.channel=number
        self.draws=[]
        self.previous=None
        super().__init__(number,*args)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.image.isNull() or self.previous==self.image.cacheKey():
            return
        self.previous=self.image.cacheKey()
        self.draws.append((time.monotonic(),read_counter(self.image)))

def measure(args):
    targets=[args.host+':6501',args.host+':6502']
    if args.protocol=='NDI':
        names=ndi_media.discover(4)
        targets=[]
        for i in [1,2]:
            found=[name for name in names if name.endswith(' ('+args.name+'-'+str(i)+')')]
            if len(found)!=1:
                raise RuntimeError('Source de mire NDI absente ou ambiguë')
            targets.append(found[0])
    app=ui.W.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    screens=sorted(ui.displays(),key=lambda s:s.name())
    if len(screens)!=2 or screens[0].geometry().intersects(screens[1].geometry()):
        raise RuntimeError('Deux sorties en bureau étendu sont nécessaires')
    print([(s.name(),s.geometry().getRect(),s.refreshRate()) for s in screens],flush=True)
    ui.Output=Probe
    lanes=[]
    def pump(delay):
        loop=ui.Q.QEventLoop()
        ui.Q.QTimer.singleShot(delay,loop.quit)
        loop.exec_()
    def verify():
        for i,lane in enumerate(lanes):
            if not lane.output or not lane.job:
                raise RuntimeError(lane.state.text())
            o=lane.output
            s=o.windowHandle().screen()
            if s!=screens[i] or not o.isFullScreen() or not o.windowHandle().isExposed():
                raise RuntimeError('Vérifier plein écran '+str(i+1)+' sur '+s.name())
            if (o.image.width(),o.image.height())!=(1920,1080):
                raise RuntimeError('Image 1080p absente')
    try:
        for i,screen in enumerate(screens):
            lane=ui.Lane(i+1)
            lanes.append(lane)
            lane.protocol.setCurrentIndex(int(args.protocol=='NDI'))
            lane.source.setEditText(targets[i])
            lane.screen.addItems([s.name() for s in ui.displays()])
            lane.screen.setCurrentIndex(ui.displays().index(screen))
            lane.mode.setCurrentIndex(1)
            lane.sync.setChecked(args.protocol=='OMT' and not args.live)
            lane.action(True,allow_direct=False)
        pump(4500)
        verify()
        net=rx_bytes()
        cpu=time.process_time()
        start=time.monotonic()
        wall=time.time()
        while time.monotonic()<start+args.seconds:
            pump(min(500,max(1,int((start+args.seconds-time.monotonic())*1000))))
            verify()
        elapsed=time.monotonic()-start
        cores=(time.process_time()-cpu)/elapsed
        rate=(rx_bytes()-net)*8/elapsed/1e6 if net is not None else None
        stats=[]
        nums=[]
        for i,lane in enumerate(lanes):
            draws=[(t,c) for t,c in lane.output.draws if start<=t<start+args.seconds]
            if len(draws)<3:
                raise RuntimeError('Aucune séquence de mire')
            wrong=sum(c>>16!=i+1 for t,c in draws)
            values={c&65535:t for t,c in draws if c>>16==i+1}
            nums.append(values)
            gaps=[(t2-t1)*1e3 for (t1,_),(t2,_) in zip(draws,draws[1:])]
            skipped=sum(((b-a)&65535)-1 for a,b in zip(values,list(values)[1:]))
            stats.append(dict(screen=screens[i].name(),draws=len(draws),unique=len(values),
                fps=round(len(values)/args.seconds,2),wrong=wrong,skipped=skipped,
                interval_p95=p95(gaps),max_interval=round(max(gaps),2)))
        matched=[abs(t-nums[1][k])*1e3 for k,t in nums[0].items() if k in nums[1]]
        print(json.dumps(dict(protocol=args.protocol,wall=wall,seconds=args.seconds,
            clocked=lanes[0].clocked,cores=round(cores,3),Mbps=round(rate,2) if rate else None,
            outputs=stats,paired=len(matched),paint_skew_p95=p95(matched))),flush=True)
    finally:
        for lane in lanes:
            lane.stop()
        until=time.monotonic()+5
        while any(l.job for l in lanes) and time.monotonic()<until:
            pump(50)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('protocol',choices=['OMT','NDI'])
    p.add_argument('--host',required=True)
    p.add_argument('--name',default='Arbo-Mire')
    p.add_argument('--seconds',type=int,default=30)
    p.add_argument('--live',action='store_true')
    a=p.parse_args()
    if not 1<=a.seconds<=300:
        p.error('Durée hors plage')
    measure(a)
