"""Receive Arborescence test cards only. No display, changes to routes or recording."""
import argparse
import ctypes as C
import json
import math
import os
from pathlib import Path
import queue
import threading
import sys
import time

HERE = Path(__file__).resolve().parent
if (HERE.parent.parent/'common.py').is_file():
    sys.path.insert(0, str(HERE.parent.parent))
from common import CODEC_PATH, I, P, native
from pi_media import Stream as OMT
import ndi_media

HD = 1920*1080
SZ = HD*4
clock = time.perf_counter


class Engine:
    def __init__(self, scale):
        self.scale = scale
        lib = C.CDLL(str(HERE/('convert.dll' if os.name == 'nt' else 'convert.so')))
        self.free = native(lib, 'ar_free', None, P)
        self.map = native(lib, 'ar_map', P, P, I, I)
        self.submit = native(lib, 'ar_submit', I, P, I)
        self.seconds = native(lib, 'ar_seconds', C.c_double, P, I)
        self.wait = native(lib, 'ar_wait', I, P, I)
        self.cpu = native(lib, 'ar_cpu', None, P, P, I)
        spv = (HERE/'convert.spv').read_bytes()
        binary = (C.c_uint32*(len(spv)//4)).from_buffer_copy(spv)
        self.ptr = native(lib, 'ar_init', P, I, P, C.c_size_t)(scale, binary, len(spv))
        if not self.ptr:
            raise RuntimeError('Vulkan initialization failed')
        self.name = native(lib, 'ar_gpu', C.c_char_p, P)(self.ptr).decode()
        self.inputs = [self.map(self.ptr, i, 0) for i in range(2)]
        self.reference = C.create_string_buffer(SZ)

    def verify(self):
        # Exercise both slots, including the last row, 0/255 extremes and stride.
        n = HD*2*self.scale**2
        for slot in (0, 1):
            C.memmove(self.inputs[slot], os.urandom(n), n)
            if not self.submit(self.ptr, slot) or self.map(self.ptr, slot, 1):
                raise RuntimeError('Invalid ownership')
        for slot in (0, 1):
            self.cpu(self.inputs[slot], self.reference, self.scale)
            if not self.wait(self.ptr, slot):
                raise RuntimeError('Fence timeout')
            if self.reference.raw != C.string_at(self.map(self.ptr, slot, 1), SZ):
                raise RuntimeError('CPU/Vulkan mismatch')
        print(json.dumps(dict(gpu=self.name, verified_pixels=HD*2, scale=self.scale)), flush=True)

    def close(self):
        self.free(self.ptr)
        self.ptr = None


def temperature():
    path = Path('/sys/class/thermal/thermal_zone0/temp')
    return round(int(path.read_text())/1000, 1) if path.exists() else None


def percentile(values, p):
    return round(1000*sorted(values)[math.ceil(len(values)*p)-1], 3) if values else None


def summary(rows, elapsed, cpu, fps):
    ids = [r[1] for r in rows]
    steps = [(b-a) % 65536 for a, b in zip(ids, ids[1:])]
    gaps = [b[0]-a[0] for a, b in zip(rows, rows[1:])]
    times = [r[2] for r in rows]
    gpu = [r[4] for r in rows if r[4] >= 0]
    return dict(gpu50_ms=percentile(gpu, .5), gpu95_ms=percentile(gpu, .95),
                gpu_duty_pct=round(100*sum(gpu)/elapsed, 2) if gpu else None,
                frames=len(rows), seconds=round(elapsed, 4), rate=round(len(rows)/elapsed, 3),
                cpu_pct=round(100*cpu/elapsed, 1), missed=sum(d-1 for d in steps if 1<d<32768),
                duplicates=steps.count(0), backwards=sum(d>=32768 for d in steps),
                p50_ms=percentile(times, .5), p95_ms=percentile(times, .95),
                interval95_ms=percentile(gaps, .95), late=sum(d>1.5/fps for d in gaps),
                input50_ms=percentile([r[3] for r in rows], .5), temp=temperature())


class Receiver:
    yuv = bt709_only = True
    fallback = False

    def __init__(self, engine, args):
        self.e, self.args = engine, args
        self.scale = engine.scale
        self.pitch = 3840*self.scale
        self.decode = native(C.CDLL(str(CODEC_PATH)), 'ar_decode422', I, P, P, I, P, I)
        self.buffer = C.create_string_buffer(HD*2*self.scale**2)
        self.modes = iter(args.modes)
        self.mode = next(self.modes)
        self.start = None
        self.slot = 0
        self.completed = queue.Queue()
        self.pending = queue.Queue(maxsize=2)
        self.available = queue.Queue(maxsize=2)
        for i in range(2):
            self.available.put(i)
        self.worker = threading.Thread(target=self.complete)
        self.error = None
        self.trace = {}

    def complete(self):
        while True:
            job = self.pending.get()
            if job is None:
                return
            slot, index, decoded, before = job
            try:
                if not self.e.wait(self.e.ptr, slot):
                    raise RuntimeError('GPU timeout')
                now = clock()
                self.completed.put((now, index, now-decoded, decoded-before,
                                    self.e.seconds(self.e.ptr, slot)))
            except Exception as exc:
                self.error = exc
                return
            finally:
                self.available.put(slot)


    def accept_size(self, w, h):
        return (w, h) == (1920*self.scale, 1080*self.scale)

    def write(self, src, stride, pts, num, den, codec=None, length=0):
        if num != self.args.fps*den:
            raise ValueError(f'Unexpected cadence {num}/{den}')
        if self.start is None:
            self.start = clock()+self.args.warmup
            self.rows = []
        if self.mode == 'overlap':
            self.slot = self.available.get(timeout=3)
            if self.error:
                raise self.error
        dst = self.e.inputs[self.slot] if self.mode in ('vk', 'overlap') else C.addressof(self.buffer)
        before = clock()
        if codec:
            if not self.decode(codec.ctx, src, length, dst, self.pitch):
                raise ValueError('VMX decode failed')
        elif stride == self.pitch:
            C.memmove(dst, src, len(self.buffer))
        elif stride >= self.pitch:
            for y in range(1080*self.scale):
                C.memmove(dst+y*self.pitch, src+y*stride, self.pitch)
        else:
            raise ValueError('Invalid UYVY stride')
        # Read the 16-bit counter embedded by ar_pattern, independent of NDI timecodes.
        base = dst + (950*self.scale)*self.pitch
        index = 0
        for cell in range(4, 20):
            pos = base+(96*cell+48)*2*self.scale+1
            index = index*2 + (C.c_ubyte.from_address(pos).value > 128)
        decoded = clock()
        gpu = -1
        if self.mode in ('vk', 'overlap'):
            if not self.e.submit(self.e.ptr, self.slot):
                raise RuntimeError('Vulkan submit failed')
            if self.mode == 'overlap':
                self.pending.put((self.slot, index, decoded, before))
                while not self.completed.empty():
                    self.record(self.completed.get_nowait())
                    if self.mode is None:
                        return
                return
            if not self.e.wait(self.e.ptr, self.slot):
                raise RuntimeError('Vulkan timeout')
            now = clock()
            gpu = self.e.seconds(self.e.ptr, self.slot)
            self.slot ^= 1
        else:
            if self.mode == 'cpu':
                self.e.cpu(dst, self.e.reference, self.scale)
            now = clock()
        self.record((now, index, now-decoded, decoded-before, gpu))

    def record(self, row):
        now = row[0]
        if now < self.start:
            return
        if not self.rows:
            self.t0, self.c0 = now, time.process_time()
        if now-self.t0 >= self.args.seconds:
            if self.args.trace:
                self.trace[self.mode] = [r[:2] for r in self.rows]
            data = summary(self.rows, now-self.t0, time.process_time()-self.c0, self.args.fps)
            print(json.dumps(dict(protocol=self.args.protocol, mode=self.mode,
                                  height=1080*self.scale, fps=self.args.fps, **data)), flush=True)
            self.mode = next(self.modes, None)
            self.start = None
            if not self.mode:
                if os.name == 'nt' and self.args.protocol=='NDI':
                    # The standalone Windows SDK process can hang on shutdown.
                    def watchdog():
                        print('NDI shutdown timeout', file=sys.stderr, flush=True)
                        os._exit(3)
                    timeout = threading.Timer(6, watchdog)
                    timeout.daemon = True
                    timeout.start()
                self.stream.stop()
        else:
            self.rows.append(row)

    def run(self):
        a = self.args
        if a.protocol == 'OMT':
            self.stream = OMT(a.source, None, direct=self)
        else:
            sources = [s for s in ndi_media.discover(3) if s.endswith('('+a.source+')')]
            if len(sources) != 1:
                raise RuntimeError('Test source unavailable or ambiguous')
            self.stream = ndi_media.Stream(sources[0], None, direct=self)
        self.worker.start()
        try:
            self.stream.run()
        finally:
            self.stream.stop()
            self.pending.put(None)
            self.worker.join()
            if self.error:
                raise self.error


def calibrate():
    print('SYNC', flush=True)
    for _ in range(12):
        if sys.stdin.readline().strip() != 'ping':
            raise RuntimeError('Expected clock probe')
        print(clock(), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--protocol', choices=['OMT', 'NDI'])
    p.add_argument('--source')
    p.add_argument('--height', type=int, choices=[1080, 2160], default=1080)
    p.add_argument('--fps', type=int, choices=[15, 30, 60], default=30)
    p.add_argument('--seconds', type=int, default=12)
    p.add_argument('--warmup', type=int, default=2)
    p.add_argument('--modes', nargs='+', choices=['raw', 'cpu', 'vk', 'overlap'], default=['raw', 'cpu', 'vk'])
    p.add_argument('--trace', action='store_true')
    a = p.parse_args()
    if a.protocol and (not a.source or a.seconds<1 or a.warmup<0):
        p.error('Missing test source or invalid duration')
    if 'overlap' in a.modes[:-1]:
        p.error('overlap must be last')
    e = Engine(a.height//1080)
    try:
        e.verify()
        if a.protocol:
            rx = Receiver(e, a)
            if a.trace:
                calibrate()
            rx.run()
            if a.trace:
                calibrate()
                print(json.dumps(dict(trace=rx.trace)), flush=True)
    finally:
        e.close()
        if a.protocol == 'NDI':
            native(ndi_media.runtime(), 'NDIlib_destroy', None)()
        print('closed', flush=True)
