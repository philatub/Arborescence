"""Full-screen 1080p Wayland DMA-BUF presenter, with compositor timestamps."""
import ctypes as C
from collections import deque
from functools import lru_cache
import time
from common import I,P,ROOT,native,Playout

W,H=1920,1080
U64=C.c_uint64

class ScanPhase:
    """Compare actual presentations of matching 30p deadlines on two 60 Hz outputs."""
    def __init__(self):
        self.pending={}
        self.offset={}
        self.errors=[]
        self.until=0

    def forget(self,name):
        if name in self.offset:
            self.pending.clear()
            self.offset.clear()
            self.errors.clear()
            self.until=0

    def observe(self,name,due,ns,reserve=4):
        self.offset.setdefault(name,0)
        if due<self.until:
            return
        prev=self.pending.pop((reserve,due),None)
        if not prev or prev[0]==name:
            if len(self.pending)>=12:
                del self.pending[next(iter(self.pending))]
            self.pending[reserve,due]=name,ns
            return
        other,t=prev
        a,b=sorted((name,other))
        self.errors.append(ns-t if name==a else t-ns)
        if len(self.errors)<12:
            return
        # Ignore isolated late frames. Change the relative delay at most once
        # per block and wait for already committed buffers to leave the queue.
        votes=sum((x>8_333_333)-(x< -8_333_333) for x in self.errors)
        self.errors.clear()
        if abs(votes)<3:
            return
        step=5_000_000 if abs(votes)>=8 and not any(self.offset.values()) else 1_000_000
        delta=self.offset[a]-self.offset[b]+(step if votes<0 else -step)
        delta=max(-12_000_000,min(12_000_000,delta))
        self.offset[a],self.offset[b]=max(0,delta),max(0,-delta)
        self.until=due+100_000_000
        self.pending.clear()

phase=ScanPhase()

@lru_cache(maxsize=1)
def library():
    lib=C.CDLL(str(ROOT/'build/wayland.so'))
    for name,r,*args in [
        ('open',P,C.c_char_p,I),('close',None,P),('begin',P,P,C.POINTER(I)),
        ('end',I,P,I),('discard',None,P,I),('copy',None,P,P,I,I),
        ('submit',I,P,I,U64),('pump',I,P),('receipt',I,P,P),('entered',I,P)]:
        setattr(lib,name,native(lib,'ar_'+name,r,*args))
    return lib

class Direct:
    def __init__(self,name,clocked=False,yuv=False,probe=False,planar=False,hz=0,frames=None):
        self.screen=name
        self.deadlines={}
        self.align=clocked and frames!=0 and abs(hz-60)<.01
        self.lib=library()
        self.playout=Playout((4 if clocked else 0) if frames is None else frames,clocked)
        self.clk=self.playout.clocked
        self.yuv=yuv
        self.probe=probe
        self.fallback=False
        self.feedback=[]
        self.receipt=(U64*3)()
        self.ready=deque()
        self.samples=0
        self.presented=0
        self.discarded=0
        self.dropped=0
        self.planar=None
        self.ptr=None
        if planar and yuv:
            lib=C.CDLL(str(ROOT/'build/libarbo.so'))
            if hasattr(lib,'ar_decode_yu16'):
                self.ptr=self.lib.open(name.encode(),2)
                if self.ptr:
                    self.planar=native(lib,'ar_decode_yu16',I,P,P,I,P,I)
        if not self.ptr:
            self.ptr=self.lib.open(name.encode(),int(yuv))
        if not self.ptr:
            raise RuntimeError('DMA-BUF indisponible sur '+name)
        self.scratch=C.create_string_buffer(W*H*2) if yuv and not self.planar else None
        self.decode422=None

    def close(self):
        # Caller must have stopped the decoder before releasing the mappings.
        if self.ptr:
            if self.align:
                phase.forget(self.screen)
            self.lib.close(self.ptr)
            self.ptr=None

    def write(self,src,stride,pts,num,den,codec=None,length=0):
        slot=I()
        dst=self.lib.begin(self.ptr,C.byref(slot))
        if not dst:
            self.dropped+=1
            return
        try:
            if codec is not None:
                if self.planar:
                    if not self.planar(codec.ctx,src,length,dst,W*1088*2):
                        raise ValueError('Image VMX planaire invalide')
                elif self.yuv:
                    if not self.decode422:
                        lib=C.CDLL(str(ROOT/'build/libarbo.so'))
                        self.decode422=native(lib,'ar_decode422',I,P,P,I,P,I)
                    if not self.decode422(codec.ctx,src,length,self.scratch,2*W):
                        raise ValueError('Image VMX 422 invalide')
                    self.lib.copy(dst,self.scratch,2*W,1)
                elif not codec.decode(codec.ctx,src,length,dst,W*4):
                    raise ValueError('Image VMX invalide')
            else:
                if self.planar:
                    raise RuntimeError('Source incompatible avec le mode planaire')
                self.lib.copy(dst,src,stride,int(self.yuv))
            tag=self.samples
            if self.probe:
                tag=0
                step=1 if self.yuv else 4
                for cell in range(20):
                    addr=dst+(945*W+(2*cell+1)*48)*step
                    tag=2*tag+(C.c_ubyte.from_address(addr).value>128)
        finally:
            if self.lib.end(self.ptr,slot.value):
                raise RuntimeError('Synchronisation DMA-BUF impossible')
        due=self.playout.due(pts,num,den)
        self.ready.append((due,slot.value,tag,self.align and num==30,time.monotonic_ns()))
        self.samples+=1

    def pump(self):
        rc=self.lib.pump(self.ptr)
        if rc:
            return rc
        while self.lib.receipt(self.ptr,self.receipt):
            tag,ns,flags=self.receipt
            due=self.deadlines.pop(tag,0)
            if ns:
                self.presented+=1
                if due:
                    phase.observe(self.screen,due,ns,self.playout.frames)
            else:
                self.discarded+=1
            if self.probe:
                self.feedback.append((tag,ns,flags))
        target=self.playout.now()
        item=None
        while self.ready:
            due,_,_,align,_=self.ready[0]
            if due+(phase.offset.get(self.screen,0) if align else 0)>target:
                break
            if item is not None:
                self.lib.discard(self.ptr,item[1])
                self.dropped+=1
            item=self.ready.popleft()
        if item:
            due,slot,tag,align,ready=item
            if align:
                # The probe uses a wrapping 20-bit counter. Keep only in-flight tags.
                if len(self.deadlines)>=32:
                    del self.deadlines[next(iter(self.deadlines))]
                self.deadlines[tag]=due
            self.playout.submitted(ready)
            if self.lib.submit(self.ptr,slot,tag):
                raise RuntimeError('Sortie Wayland indisponible')
        return 0
