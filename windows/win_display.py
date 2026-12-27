"""Windows D3D11 presentation. Worker owns incoming frames, GUI owns DXGI."""
from collections import deque
import ctypes as C
from functools import lru_cache
import time
from common import I, P, ROOT, CODEC_PATH, native, Playout

PITCH=1920*2
SIZE=PITCH*1080

@lru_cache(maxsize=1)
def renderer():
    lib=C.CDLL(str(ROOT/'build/arbo_render.dll'))
    lib.open=native(lib,'ar_open',P,P)
    lib.present=native(lib,'ar_present_v2',I,P,P,I)
    lib.close=native(lib,'ar_close',None,P)
    return lib

class Direct3D:
    yuv=True
    align=False
    bt709_only=True
    dimensions=None
    pitch=PITCH
    rows=1080
    def __init__(self,hwnd,clocked=False,frames=None):
        self.lib=renderer()
        self.decode=native(C.CDLL(str(CODEC_PATH)),'ar_decode422',I,P,P,I,P,I)
        self.playout=Playout((4 if clocked else 0) if frames is None else frames,clocked)
        self.fallback=False
        self.discarded=self.presented=self.dropped=0
        self.ready=deque()
        # The producer and consumer exchange exclusive ownership by deque.
        self.free=deque(C.create_string_buffer(SIZE) for _ in range(max(3,self.playout.frames+3) if not clocked else 10))
        self.ptr=self.lib.open(hwnd)
        if not self.ptr:
            raise RuntimeError('Direct3D 11 indisponible')

    def accept_size(self,width,height):
        # The producer negotiates once, before queueing anything. A format
        # change during playback falls back to Qt rather than mixing pools.
        if self.dimensions is not None:
            return self.dimensions==(width,height)
        if (width,height) not in ((1920,1080),(3840,2160)):
            return False
        if width==3840:
            try:
                self.free=deque(C.create_string_buffer(width*height*2) for _ in range(len(self.free)))
            except MemoryError:
                return False
        self.dimensions=(width,height)
        self.pitch,self.rows=width*2,height
        return True

    def write(self,src,stride,pts,num,den,codec=None,length=0):
        try:
            frame=self.free.popleft()
        except IndexError:
            self.dropped+=1
            return
        if codec is not None:
            if not self.decode(codec.ctx,src,length,frame,self.pitch):
                raise ValueError('Image VMX 422 invalide')
        elif stride==self.pitch:
            C.memmove(frame,src,len(frame))
        else:
            if stride<self.pitch or stride>65536:
                raise ValueError('Pas de ligne UYVY invalide')
            dst=C.addressof(frame)
            for row in range(self.rows):
                C.memmove(dst+row*self.pitch,src+row*stride,self.pitch)
        due=self.playout.due(pts,num,den)
        self.ready.append((due,frame,time.monotonic_ns()))

    def pump(self):
        target=self.playout.now()
        item=None
        while self.ready and self.ready[0][0]<=target:
            if item is not None:
                self.free.append(item)
                self.discarded+=1
            _,item,ready=self.ready.popleft()
        if item is not None:
            self.playout.submitted(ready)
            rc=self.lib.present(self.ptr,item,len(item))
            self.free.append(item)
            if rc<0:
                self.fallback=True
                return -1
            self.presented+=rc
            self.discarded+=1-rc
        return 0

    def close(self):
        if self.ptr:
            self.lib.close(self.ptr)
            self.ptr=None
