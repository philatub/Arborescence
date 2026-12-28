"""Finite presentation test. Explicit test pattern required. No station daemon or camera."""
import argparse
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
import pi_app
from pi_app import W, Console, Lane, ndi_media
import vulkan_display


def run(a):
    app = W.QApplication(['Arborescence test Vulkan'])
    app.setQuitOnLastWindowClosed(False)
    screens = [s for s in app.screens() if s.name() == a.display]
    if len(screens)!=1:
        raise ValueError(f'Choose a connected display: {[s.name() for s in app.screens()]}')
    screen = screens[0]
    address = a.source
    if a.protocol == 'NDI':
        for _ in range(3):
            names = sorted({s for s in ndi_media.discover(3, a.sender) if s.endswith('('+address+')')})
            if names:
                break
        if len(names)!=1:
            raise RuntimeError(f'Test source {address} found {len(names)} times')
        address = names[0]
        if a.sender:
            print("Test peer", address, ndi_media._hints.get(address.encode()), flush=True)
    if a.fallback:
        # Simulate a missing shader in this process only.
        vulkan_display.SPV = root / 'deliberately-missing.spv'
    lane = Lane(a.lane)
    lane.screen.addItem(screen.name())
    def report(error=''):
        if error:
            raise RuntimeError(error)
    control = SimpleNamespace(lanes=[lane,lane], ndi_ready=True, report=report)
    def tick():
        app.processEvents()
        time.sleep(.0007)
    qt_frames = 0
    original = pi_app.Output.update
    def qt_submit(output,*args):
        nonlocal qt_frames
        if lane.direct is None and output is lane.output:
            qt_frames += 1
        return original(output,*args)
    def metrics():
        d = lane.direct
        if not lane.job:
            raise RuntimeError(lane.state.text())
        return (d.presented, d.dropped+d.discarded) if d else (qt_frames,0)
    # "NOOP" may be deliberately selected for laboratory tests only.
    with patch.object(pi_app, 'displays', return_value=screens), patch.object(pi_app.Output,'update',qt_submit):
        try:
            Console.command(control, dict(op='receive',lane=a.lane, address=address, protocol=a.protocol,
                            full=True, screen=0, latency=a.latency, vulkan=not a.auto))
            stop = time.monotonic()+10
            while time.monotonic()<stop and metrics()[0]<10:
                tick()
            start = time.monotonic()
            n, dropped = metrics()
            mapped=getattr(lane.direct,'direct_frames',0)
            if not n:
                print("Diagnostics",lane.job.worker.name if a.protocol=='NDI' else None,
                      getattr(lane.direct,'gpu',''),getattr(lane.direct,'shape',''),flush=True)
                raise RuntimeError('No output: '+lane.state.text())
            while time.monotonic()-start<a.seconds:
                tick()
            elapsed = time.monotonic()-start
            count, errors = metrics()
            d = lane.direct
            renderer = getattr(d,'renderer','D3D11' if sys.platform=='win32' else 'DMA-BUF')
            if not d:
                renderer = 'Qt'
            print(json.dumps(dict(protocol=a.protocol, renderer=renderer, gpu=getattr(d,'gpu',''),
                fallback=lane.vk_failed, display=screen.name(), lane=a.lane, seconds=round(elapsed,3),
                mapped=getattr(d,'direct_frames',0)-mapped, frames=count-n, discarded=errors-dropped, fps=round((count-n)/elapsed,2),
                **(d or lane).playout.stats())),flush=True)
            if count<=n or (not a.auto and not a.fallback and renderer!='Vulkan FIFO'):
                raise RuntimeError('Output mismatch')
            if a.fallback and not lane.vk_failed:
                raise RuntimeError('Expected automatic fallback')
        finally:
            Console.command(control, dict(op='stop',lane=a.lane))
            until=time.monotonic()+5
            while lane.job and time.monotonic()<until:
                tick()
            if lane.job:
                raise RuntimeError('Receiver did not stop')
            lane.close()
            app.processEvents()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('protocol', choices=['OMT','NDI'])
    p.add_argument('source')
    p.add_argument('--display', required=True)
    p.add_argument('--sender', help='Optional private IPv4 of the NDI test publisher')
    p.add_argument('--seconds', type=int, default=8, choices=range(1,121), metavar='1..120')
    p.add_argument('--lane', type=int, default=1, choices=[1,2])
    p.add_argument('--latency', type=int, default=1, choices=[0,1,2,4,6])
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--auto', action='store_true')
    mode.add_argument('--fallback', action='store_true')
    args=p.parse_args()
    try:
        run(args)
    finally:
        if args.protocol=='NDI':
            from common import native
            native(ndi_media.runtime(),'NDIlib_destroy',None)()
