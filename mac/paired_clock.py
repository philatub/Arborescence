"""Common 15 Hz media cursor and adaptive reserve on a 60 Hz render clock."""
from collections import deque
import math
import time
from mac.dual_playout import Queue, NS, tick_time

STEP = NS//15


def pct(values, p):
    if not values:
        return None
    return round(sorted(values)[math.ceil(len(values)*p)-1], 3)


class Timeline(Queue):
    """Estimate each sender's offset from low-delay arrivals. Never assume NTP."""
    def __init__(self, slots):
        super().__init__(6, slots=slots)
        self.offset = None
        self.last = self.phase = None
        self.offsets = deque(maxlen=90)
        self.jitter = deque(maxlen=30)
        self.resets = 0
        self.late = []

    def submit(self, slot, pts, ready):
        with self.lock:
            stamp = pts*100 if pts > 0 else ready
            delta = ready-stamp
            if self.last is not None and (stamp <= self.last or
                    not -NS < delta-self.offset < 5*NS):
                self.resets += 1
                self.offsets.clear()
                self.jitter.clear()
                self.offset = self.phase = None
                while self.pending:
                    self.free.append(self.pending.popleft()[2])
                    self.superseded.append(ready)
            self.last = stamp
            self.offsets.append(delta)
            # P10 removes positive network outliers. Limit long-term phase slew.
            low = sorted(self.offsets)[len(self.offsets)//10]
            if len(self.offsets) <= 15:
                self.offset = low
            else:
                self.offset += max(-250000,min(250000,low-self.offset))
            mapped = stamp+self.offset
            # Source PTS can reflect encoder scheduling rather than exposure.
            # Smooth its phase without inventing frames across a real gap.
            if self.phase is not None:
                error = mapped-(self.phase+STEP)
                if abs(error) < STEP:
                    mapped = self.phase+STEP+error//24
            self.phase = mapped
            self.jitter.append(max(0,ready-mapped))
            self.pending.append((mapped,ready,slot,pts))

    def demand(self):
        with self.lock:
            return min(6,1+(max(self.jitter,default=0)+STEP//2)//STEP)

    def select(self, cursor, now):
        with self.lock:
            chosen = None
            while self.pending and self.pending[0][0] <= cursor+STEP//2:
                if chosen is not None:
                    if chosen[0] >= cursor-STEP*3//4:
                        break
                    self.free.append(chosen[2])
                    self.superseded.append(now)
                chosen = self.pending.popleft()
            # If everything missed the deadline, use the freshest decoded
            # image rather than freezing until the source catches up.
            if chosen and chosen[0] < cursor-STEP*3//2:
                self.late.append(now)
            return chosen


class PairClock:
    def __init__(self, renderer, origin):
        self.renderer = renderer
        self.lanes = [Timeline(renderer.inputs(i)) for i in range(2)]
        self.origin = origin
        self.seq = 0
        self.delay = STEP*2
        self.target = 2
        self.release = origin
        self.frames = []
        self.skips = []

    def step(self, now):
        cursor = tick_time(self.origin,self.seq*4)
        if now < cursor+self.delay:
            return
        while tick_time(self.origin,(self.seq+1)*4)+self.delay <= now:
            self.seq += 1
            self.skips.append(now)
            cursor = tick_time(self.origin,self.seq*4)
        self.seq += 1
        items = [q.select(cursor,now) for q in self.lanes]
        mask = sum(1<<i for i,it in enumerate(items) if it is not None)
        gpu = skew = raw = None
        done = now
        if mask == 3:
            skew = abs(items[0][0]-items[1][0])/1e6
            raw = abs(items[0][3]-items[1][3])/10000
        if mask:
            try:
                gpu = self.renderer.render(*(it[2] if it is not None else None for it in items))
                done = time.monotonic_ns()
                for q,it in zip(self.lanes,items):
                    if it is not None:
                        q.presented.append((done,it[1]))
            finally:
                for q,it in zip(self.lanes,items):
                    if it is not None:
                        with q.lock:
                            q.free.append(it[2])
        self.frames.append((done,mask,self.delay/1e6,skew,raw,gpu,(done-now)/1e6))
        demand = max(q.demand() for q in self.lanes)
        if demand >= self.target:
            self.target = demand
            self.release = now+3*NS
        elif now >= self.release:
            self.target -= 1
            self.release = now+3*NS
        # Both lanes move by at most one 60 Hz tick together.
        self.delay += min(NS//60,max(-NS//60,self.target*STEP-self.delay))

    def report(self, start, end):
        rows = [r for r in self.frames if start <= r[0] < end]
        def column(i):
            return [r[i] for r in rows if r[i] is not None]
        gpu = column(5)
        if not gpu:
            raise RuntimeError('Aucune conversion Metal')
        return dict(ticks=len(rows),skipped=sum(start<=t<end for t in self.skips),
                    both=sum(r[1]==3 for r in rows),neither=sum(r[1]==0 for r in rows),
                    onlyFirst=sum(r[1]==1 for r in rows),onlySecond=sum(r[1]==2 for r in rows),
                    correctedSkewMedianMs=pct(column(3),.5),correctedSkewP95Ms=pct(column(3),.95),
                    rawPtsSkewP95Ms=pct(column(4),.95),reserveMedianMs=pct(column(2),.5),
                    gpuMeanMs=round(sum(gpu)/len(gpu),3),gpuP95Ms=pct(gpu,.95),
                    renderP95Ms=pct([r[6] for r in rows if r[1]],.95),
                    lateUpdates=[sum(start<=t<end for t in q.late) for q in self.lanes],
                    resetsWithWarmup=[q.resets for q in self.lanes])
