"""Private OMT test sender and OMT/NDI return meter. No image files."""
import argparse
import ipaddress
import json
from pathlib import Path
import statistics
import signal
import sys
import threading
import time
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pi_media
from common import profile

def send(a):
    class PrivateCamera(pi_media.Camera):
        def control(self,s):
            if s.getpeername()[0]!=a.mac:
                s.close()
                self.slots.release()
                return
            super().control(s)
    camera=PrivateCamera(a.pi,a.port,a.device,profile(a.height,30)[0],a.height,30,'RetourTest',lambda msg:print(msg,flush=True))
    signal.signal(signal.SIGTERM,lambda *_: camera.stop())
    timer=threading.Timer(a.seconds,camera.stop)
    timer.start()
    try:
        with patch.object(pi_media,'publish',return_value=None):
            camera.run()
    finally:
        timer.cancel()
        camera.stop()

def receive(a):
    samples=[]
    errors=[]
    width=profile(a.height,30)[0]
    def count(_,w,h,pts,n,d):
        if (w,h)!=(width,a.height) or d<=0 or n!=30*d:
            raise RuntimeError(f'Profil caméra inattendu · {w} × {h}, {n}/{d} i/s')
        samples.append((time.monotonic(),time.time()))
    if a.ndi_source:
        import ndi_media
        src=ndi_media.Stream(a.ndi_source,count)
    else:
        src=pi_media.Stream(f'{a.pi}:{a.port}',count)
    def run():
        try:
            src.run()
        except Exception as exc:
            if not src.stopped.is_set():
                errors.append(str(exc))
    worker=threading.Thread(target=run,daemon=True)
    worker.start()
    try:
        until=time.monotonic()+12
        while not samples and not errors and time.monotonic()<until:
            time.sleep(.05)
        if not samples:
            raise RuntimeError(errors or 'Caméra indisponible')
        print('Retour actif',flush=True)
        time.sleep(2)
        start=time.monotonic()
        wall=time.time()
        worker.join(timeout=a.seconds)
        if time.monotonic()<start+a.seconds:
            raise RuntimeError(errors or 'Fin du flux avant la fin de la mesure')
    finally:
        src.stop()
        worker.join(timeout=5)
    rows=[t for t,_ in samples if start<=t<start+a.seconds]
    if len(rows)<3:
        raise RuntimeError(errors or 'Retour trop court')
    intervals=[(b-x)*1000 for x,b in zip(rows,rows[1:])]
    print(json.dumps(dict(start=wall,end=wall+a.seconds,frames=len(rows),fps=round(len(rows)/a.seconds,2),
          p95_ms=round(statistics.quantiles(intervals,n=100,method='inclusive')[94],2),
          p95_exclusive_ms=round(statistics.quantiles(intervals,n=100,method='exclusive')[94],2),
          max_ms=round(max(intervals),2),errors=errors)),flush=True)
    if a.times:
        Path(a.times).write_text(json.dumps([t for _,t in samples]))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('send','receive'))
    p.add_argument('pi',nargs='?',help='Adresse de la station OMT')
    p.add_argument('mac',nargs='?',help='Adresse du Mac pour le banc OMT')
    p.add_argument('--ndi-source',help='Nom NDI complet annoncé par la station, en réception uniquement')
    p.add_argument('--seconds',type=int,required=True)
    p.add_argument('--device',default='csi:0')
    p.add_argument('--height',type=int,choices=[480,720,1080],default=1080)
    p.add_argument('--port',type=int,default=16510)
    p.add_argument('--times',help='Horodatages de réception uniquement')
    args=p.parse_args()
    if args.ndi_source is not None:
        if args.mode!='receive' or args.pi or args.mac or not args.ndi_source.strip():
            p.error('Pour NDI, utiliser receive --ndi-source NOM sans adresses OMT')
    elif not args.pi or not args.mac:
        p.error('Adresses de la station et du Mac requises pour OMT')
    for addr in ([] if args.ndi_source else [args.pi,args.mac]):
        if not ipaddress.IPv4Address(addr).is_private or addr=='0.0.0.0':
            p.error('Adresse privée attendue')
    if not 1<=args.seconds<=300:
        p.error('Durée hors plage')
    (send if args.mode=='send' else receive)(args)
