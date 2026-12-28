"""One bounded UYVY pool per feed, two independent schedules on shared ticks."""
from collections import deque
import ctypes as C
import math
import threading
import time

from common import Playout

NS = 1_000_000_000
HZ = 60


def tick_time(origin, index):
    return origin + index * NS // HZ


class _Playout(Playout):
    """Use the same arrival instant in the live test and offline replay."""

    def now(self):
        return self.ready


class Queue:
    """Single writer and single reader. Ownership transfers at submit/release."""

    def __init__(self, frames, width=3840, height=2160, slots=None):
        self.clock = _Playout(frames)
        self.row = width * 2
        self.height = height
        # Also allow a frame being decoded, one in the callback and burst headroom.
        self.free = list(slots) if slots is not None else [C.create_string_buffer(self.row * height) for _ in range(frames + 3)]
        self.lock = threading.Lock()
        self.pending = deque()
        self.overflow = []
        self.superseded = []
        self.presented = []

    def acquire(self, now):
        with self.lock:
            if self.free:
                return self.free.pop()
            self.overflow.append(now)
            return self.pending.popleft()[2]

    def copy(self, src, stride):
        if stride < self.row:
            raise ValueError('Pas de ligne UYVY insuffisant')
        slot = self.acquire(time.monotonic_ns())
        if stride == self.row:
            C.memmove(slot, src, stride * self.height)
        else:
            for y in range(self.height):
                C.memmove(C.addressof(slot) + y*self.row, src + y*stride, self.row)
        return slot

    def submit(self, slot, pts, ready):
        self.clock.ready = ready
        due = max(ready, self.clock.due(pts, 15, 1))
        with self.lock:
            self.pending.append((due, ready, slot, pts))

    def present(self, now, consume=None):
        with self.lock:
            if not self.pending or self.pending[0][0] > now:
                return
            item = self.pending.popleft()
            while self.pending and self.pending[0][0] <= now:
                self.free.append(item[2])
                self.superseded.append(now)
                item = self.pending.popleft()
        _, ready, slot, pts = item
        try:
            if consume is not None:
                consume(C.addressof(slot), self.row, pts)
            self.presented.append((now, ready))
        finally:
            with self.lock:
                self.free.append(slot)

    def report(self, start, end):
        presented = [(t, r) for t, r in self.presented if start <= t < end]
        waits = sorted((t-r)/1e6 for t, r in presented)
        gaps = [(b[0]-a[0])/1e6 for a, b in zip(presented, presented[1:])]
        def percentile(p):
            return round(waits[math.ceil(p*len(waits))-1], 2) if waits else None
        return dict(frames=len(waits), waitMedianMs=percentile(.5), waitP95Ms=percentile(.95),
                    over100=sum(g > 100 for g in gaps), over200=sum(g > 200 for g in gaps),
                    maxMs=round(max(gaps), 2) if gaps else None,
                    overflow=sum(start <= t < end for t in self.overflow),
                    superseded=sum(start <= t < end for t in self.superseded))


def replay(lanes, seconds, frames):
    """Simulate shared ideal 60 Hz ticks using arrival traces, including warm-up."""
    origin = round(min(lane[0][0] for lane in lanes)*NS)
    end = round(seconds*NS)
    reports = []
    for lane in lanes:
        q = Queue(frames, 1, 1)
        index = 0
        for t, pts, *_ in lane:
            now = round(t*NS)
            if now >= end:
                break
            while tick_time(origin, index) < now:
                q.present(tick_time(origin, index))
                index += 1
            q.submit(q.acquire(now), pts, now)
        while tick_time(origin, index) < end:
            q.present(tick_time(origin, index))
            index += 1
        reports.append(q.report(0, end))
    return reports
