"""Finite numbered test pattern. OMT peers are restricted, NDI is announced on LAN."""
import argparse
import ctypes as C
import ipaddress
import json
import os
import tempfile
from pathlib import Path
import sys
import threading
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bridge import Publisher as OmtPublisher
from common import HEADER, MAX_PACKET, VIDEO, Codec, stamp
from ndi_media import Publisher as NdiPublisher


def private(addr):
    ip = ipaddress.IPv4Address(addr)
    if not ip.is_private or ip.is_unspecified:
        raise ValueError('Private address required')
    return str(ip)


class Limited(OmtPublisher):
    def control(self, s):
        if s.getpeername()[0] in self.allowed:
            return super().control(s)
        s.close()
        self.slots.release()


def send(a):
    w, h, fps = a.height*16//9, a.height, a.fps
    raw = C.create_string_buffer(w*h*4)
    codec = Codec(4, w, h)
    packet = C.create_string_buffer(MAX_PACKET)
    omt = a.protocol == 'OMT'
    if omt:
        pub = Limited(a.ip, a.port)
        pub.allowed = set(a.peer)
        threading.Thread(target=pub.serve, daemon=True).start()
        info = VIDEO.pack(b'VMX1', w, h, fps, 1, w/h, 0, 709)
    else:
        pub = NdiPublisher(a.name)
    try:
        until = time.monotonic()+a.seconds
        begin = None
        last = -1
        skipped = sent = 0
        trace = {}
        print('READY', flush=True)
        while time.monotonic()<until:
            if not (pub.receivers if omt else pub.connected(10)):
                if begin and a.stop_on_disconnect:
                    break
                time.sleep(.02)
                continue
            if begin is None:
                begin = time.monotonic()
            delay = begin+(last+1)/fps-time.monotonic()
            if delay>0:
                time.sleep(delay)
            index = max(last+1, int((time.monotonic()-begin)*fps))
            skipped += index-last-1
            last = index
            if a.trace:
                trace[index] = time.perf_counter()
            codec.pattern(raw, w, h, 1, index & 65535, int(a.detail))
            if omt:
                n = codec.encode(codec.ctx, raw, w*4, packet, MAX_PACKET)
                if not 0<n<=MAX_PACKET:
                    raise RuntimeError('VMX encode failed')
                pub.publish_frame(b''.join((HEADER.pack(1, 2, stamp(index, fps), 0, n+32),
                                            info, memoryview(packet).cast('B')[:n])))
            else:
                pub.send(raw, w, h, fps, 'BGRX')
            sent += 1
        if a.trace:
            print(json.dumps(trace), flush=True)
        print('sent', sent, 'skipped', skipped, flush=True)
    finally:
        pub.close()
        codec.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('protocol', choices=['OMT', 'NDI'])
    p.add_argument('--height', type=int, choices=[1080, 2160], default=1080)
    p.add_argument('--fps', type=int, choices=[15, 30, 60], default=30)
    p.add_argument('--seconds', type=int, default=65)
    p.add_argument('--ip', type=private)
    p.add_argument('--peer', action='append', type=private)
    p.add_argument('--port', type=int, default=16651)
    p.add_argument('--name', default='ArboVulkan')
    p.add_argument('--ndi-tcp', action='store_true', help='Request native TCP for this NDI test publisher only')
    p.add_argument('--detail', action='store_true')
    p.add_argument('--stop-on-disconnect', action='store_true')
    p.add_argument('--trace', action='store_true')
    a = p.parse_args()
    if a.trace and not 0 < a.seconds*a.fps < 65536:
        p.error('Trace must be shorter than the frame counter period')
    if a.protocol=='OMT' and not (a.ip and a.peer):
        p.error('Provide --ip and --peer for OMT')
    if a.height==2160 and a.fps>30:
        p.error('UHD is limited to 30 fps')
    if a.ndi_tcp:
        if a.protocol!='NDI':
            p.error('--ndi-tcp requires NDI')
        config={key:{"send":{"enable":False}} for key in ("rudp","tcp","unicast")}
        with tempfile.TemporaryDirectory(prefix='arbo-ndi-') as folder:
            (Path(folder)/"ndi-config.v1.json").write_text(json.dumps({"ndi":config}))
            os.environ["NDI_CONFIG_DIR"]=folder
            send(a)
    else:
        send(a)
