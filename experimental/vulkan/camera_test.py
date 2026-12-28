"""Finite LAN camera test. No recording. Requires an explicit station camera."""
import argparse
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import pi_media
import ndi_media
from pi_station import ndi_sender_profile


def run(a):
    device = a.camera
    if device not in pi_media.cameras():
        raise ValueError('Caméra absente')
    width = a.height*16//9
    fps = 15 if a.height == 2160 else 30
    def report(msg):
        if cam.stats:
            print('STATS',json.dumps(dict(cam.stats, engine=getattr(cam,'engine','CSI'),
                processing=getattr(cam,'processing',None))),flush=True)
        else:
            print(msg,flush=True)
    args = (device,width,a.height,fps,a.name,report,a.format)
    if a.protocol=='NDI':
        cam=ndi_media.Camera(*args)
    else:
        if a.ip not in dict(pi_media.interfaces()):
            raise ValueError('Interface absente')
        cam=pi_media.Camera(a.ip,6510,*args,tcp_mode=a.tcp_mode)
    cam.transform=a.mode
    if a.mode!='direct':
        from vulkan_camera import configure
        configure(cam)
    # Allow startup, then stop after the first viewer leaves or on timeout.
    def guard():
        end=time.monotonic()+a.seconds
        active=False
        while time.monotonic()<end and not cam.stopped.wait(.15):
            if cam.transport().get('receivers',0):
                active=True
            elif active:
                break
        cam.stop()
    thread=threading.Thread(target=guard,daemon=True)
    thread.start()
    try:
        cam.run()
    finally:
        cam.stop()
        thread.join(2)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('protocol',choices=['OMT','NDI'])
    p.add_argument('--camera',required=True)
    p.add_argument('--format',required=True)
    p.add_argument('--name',required=True)
    p.add_argument('--ip')
    p.add_argument('--tcp-mode',choices=['direct','balanced','spread','paced','adaptive'])
    p.add_argument('--seconds',type=int,choices=range(5,661),default=30,metavar='5..660')
    p.add_argument('--height',type=int,choices=[1080,2160],default=2160)
    p.add_argument('--mode',choices=['direct','mirror','hd'],default='direct')
    a=p.parse_args()
    if a.tcp_mode and (sys.platform!='win32' or a.protocol!='OMT' or a.height!=2160 or a.mode=='hd'):
        p.error('--tcp-mode requires Windows OMT 2160p15 output')
    if sys.platform=='win32':
        import win_media, common, re
        # The isolated lab copy uses the installed FFmpeg and DirectShow helpers.
        win_media.ROOT=common.ROOT
        if not sys.stdout and re.fullmatch('ArboCam[0-9a-f]{8}',a.name):
            sys.stdout=sys.stderr=open(Path(__file__).resolve().parents[2]/(a.name+'.stats'),'x',buffering=1)
    with ndi_sender_profile():
        run(a)
