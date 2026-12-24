"""Receive one or two Arborescence feeds. No display is changed without --kms."""
import argparse
import collections
import ctypes as C
import json
import math
import socket
import signal
import threading
import time
from common import (ROOT, Codec, native, W, H, MAX_PACKET, FORMATS, RATES, profile, HEADER, SUB, P, I,
                    exact, stamp, index, deadline, wait_until, parse_header)


def code(pixels,w=W,h=H):
    # Twenty grey cells: four channel bits, then the low sixteen frame bits.
    value = 0
    for i in range(20):
        offset = 4*((h*7//8)*w + (2*i+1)*w//40)
        value = (value << 1) | (pixels[offset][0] > 128)
    return value


class Feed:
    def __init__(self, host, channel, threads, pool, check, height=1080, fps=30):
        self.w,self.info=profile(height,fps)
        self.h,self.fps=height,fps
        self.channel = channel
        self.codec = Codec(threads,self.w,self.h,601 if height==480 else 709)
        self.free = collections.deque(C.create_string_buffer(self.w*self.h*4) for _ in range(pool))
        self.frames = {}
        self.lock = threading.Lock()
        self.sock = socket.create_connection((host, 6500+channel), timeout=4)
        self.check = check
        self.error = None
        self.stop = False
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.last = None
        self.reset()

    def reset(self):
        self.times = []
        self.bytes = self.gaps = self.bad = self.overrun = self.stale = 0

    def worker(self):
        try:
            self.sock.sendall(HEADER.pack(1,1,0,0,len(SUB))+SUB)
            buf = C.create_string_buffer(MAX_PACKET+32)
            head = bytearray(16)
            data = memoryview(buf).cast('B')
            while not self.stop:
                exact(self.sock, head)
                kind, pts, extra, length = parse_header(head)
                exact(self.sock, data[:length])
                if kind == 1:
                    continue
                if data[:32] != self.info:
                    raise ValueError(f'Flux attendu : VMX1 {self.h}p{self.fps} sans alpha')
                frame = index(pts,self.fps)
                if stamp(frame,self.fps) != pts or (self.last is not None and frame <= self.last):
                    raise ValueError('PTS incompatibles avec la grille Arborescence')
                with self.lock:
                    if not self.free:
                        self.free.append(self.frames.pop(min(self.frames)))
                        self.overrun += 1
                    target = self.free.popleft()
                before = time.monotonic()
                if not self.codec.decode(self.codec.ctx, C.byref(buf,32), length-extra-32, target, self.w*4):
                    raise ValueError('VMX illisible')
                end = time.monotonic()
                wrong = self.check and code(target,self.w,self.h) != (self.channel << 16 | (frame & 65535))
                with self.lock:
                    self.times.append((end-before)*1000)
                    self.bytes += length+16
                    self.bad += int(wrong)
                    if self.last is not None:
                        self.gaps += frame-self.last-1
                    self.last = frame
                    self.frames[frame] = target
                    self.ready.set()
        except (OSError, EOFError, ValueError) as e:
            if not self.stop:
                self.error = str(e)
        finally:
            self.ready.set()

    def take(self, frame):
        with self.lock:
            for n in list(self.frames):
                if n < frame:
                    self.free.append(self.frames.pop(n))
                    self.stale += 1
            return self.frames.pop(frame, None)

    def report(self, elapsed):
        with self.lock:
            times = sorted(self.times)
            n = len(times)
            return dict(channel=self.channel, decoded=n, fps=round(n/elapsed,3),
                        mbps=round(self.bytes*8/elapsed/1e6,2),
                        p95_ms=round(times[math.ceil(.95*n)-1],3) if n else None,
                        gaps=self.gaps, wrong_code=self.bad, late=self.stale,
                        queue_full=self.overrun, error=self.error)

    def close(self):
        self.stop = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
        if self.thread.ident is not None:
            self.thread.join()
        self.codec.close()


class Screen:
    def __init__(self, path, count):
        lib = C.CDLL(str(ROOT/'build/kms.so'))
        self.show = native(lib,'ar_show',I,P,P)
        self.close = native(lib,'ar_restore',None)
        self.missed = native(lib,'ar_missed',C.c_uint64,I)
        if native(lib,'ar_screen',I,C.c_char_p,I)(path.encode(),count):
            raise RuntimeError('KMS indisponible ou mode incompatible')


def run(args):
    rate=args.fps
    feeds = []
    screen = None
    try:
        for ch in args.channels:
            feeds.append(Feed(args.host, ch, args.threads, args.delay+5, args.check,args.height,rate))
        if args.kms:
            screen = Screen(args.kms, len(feeds))
        for f in feeds:
            f.thread.start()
        for f in feeds:
            if not f.ready.wait(6) or f.error:
                raise RuntimeError(f.error or 'Délai de réception dépassé')
            if abs(deadline(f.last,rate)-time.time_ns()) > 1_000_000_000:
                raise RuntimeError('Horloges trop éloignées')
        first = time.time_ns()*rate//10**9 + rate
        missing = groups = worst = 0
        base = []
        start = None
        for frame in range(first-rate, first+args.seconds*rate):
            target = deadline(frame+args.delay,rate)
            wait_until(target)
            if frame == first:
                start = time.monotonic()
                if screen:
                    base = [screen.missed(i) for i in range(len(feeds))]
                for f in feeds:
                    with f.lock:
                        f.reset()
            if any(f.error for f in feeds):
                raise RuntimeError([f.error for f in feeds])
            pair = [f.take(frame) for f in feeds]
            complete = all(p is not None for p in pair)
            lateness = time.time_ns()-target
            if complete and screen:
                if screen.show(pair[0], pair[1] if len(pair)>1 else None):
                    raise RuntimeError('Échec de présentation atomique')
            if frame >= first:
                groups += int(complete)
                missing += int(not complete)
                worst = max(worst, lateness)
            for f, p in zip(feeds,pair):
                if p is not None:
                    with f.lock:
                        f.free.append(p)
        wait_until(deadline(first+args.seconds*rate+args.delay,rate))
        elapsed = time.monotonic()-start
        reports = [f.report(elapsed) for f in feeds]
        missed = [screen.missed(i)-v for i,v in enumerate(base)]
        print(json.dumps(dict(vblank_skips=missed, seconds=round(elapsed,3), delay_frames=args.delay,
                              output='KMS' if screen else 'RAM', groups=groups,
                              holds=missing, max_wake_ms=round(worst/1e6,3), feeds=reports),
                         ensure_ascii=False), flush=True)
        return int(bool(missing or any(missed) or any(r['error'] or r['wrong_code'] or r['gaps']
                         or r['queue_full'] for r in reports)))
    finally:
        if screen:
            screen.close()
        for f in feeds:
            f.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('host')
    p.add_argument('channels', nargs='+', type=int, choices=range(1,9))
    p.add_argument('--height',type=int,choices=FORMATS,default=1080)
    p.add_argument('--fps',type=int,choices=RATES,default=30)
    p.add_argument('--seconds', type=int, default=30)
    p.add_argument('--threads', type=int, choices=range(1,5), default=2)
    p.add_argument('--delay', type=int, choices=range(1,13), default=4)
    p.add_argument('--check', action='store_true', help='Vérifier la mire numérotée')
    p.add_argument('--kms', help='Contrôleur DRM du Pi, par exemple /dev/dri/card1')
    a = p.parse_args()
    if a.kms and (a.height,a.fps)!=(1080,60):
        p.error('Le banc KMS dédié exige --height 1080 --fps 60. Pour les autres profils utiliser la station graphique.')
    try:
        profile(a.height,a.fps)
    except ValueError as exc:
        p.error(str(exc))
    if not 1 <= len(set(a.channels)) == len(a.channels) <= 2 or not 1 <= a.seconds <= 7200:
        p.error('Un ou deux canaux distincts et une durée de 1 à 7200 secondes')
    def terminate(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    try:
        raise SystemExit(run(a))
    except KeyboardInterrupt:
        raise SystemExit(130)
