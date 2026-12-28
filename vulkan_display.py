"""Experimental full-screen Vulkan FIFO output. All Vulkan calls run on the GUI thread."""
from collections import deque
import ctypes as C
from functools import lru_cache
from pathlib import Path
import os
import sys
import time

from common import CODEC_PATH, I, P, Playout, native

DIR = Path(__file__).resolve().parent/'experimental'/'vulkan'
LIB = DIR/('convert.dll' if sys.platform == 'win32' else 'convert.so')
SPV = DIR/'convert.spv'


@lru_cache(maxsize=1)
def runtime():
    lib = C.CDLL(str(LIB))
    if hasattr(lib,'ar_display_slots'):
        lib.open_slots = native(lib,'ar_display_slots',P,I,P,C.c_size_t,P,P,I)
        lib.slots = native(lib,'ar_slots',I,P)
    lib.open = native(lib, 'ar_display', P, I, P, C.c_size_t, P, P)
    lib.close = native(lib, 'ar_free', None, P)
    lib.available = native(lib, 'ar_available', I, P, I)
    lib.present = native(lib, 'ar_present', I, P, I)
    lib.buffer = native(lib, 'ar_map', P, P, I, I)
    lib.gpu = native(lib, 'ar_gpu', C.c_char_p, P)
    return lib


def supported():
    if not LIB.is_file() or not SPV.is_file():
        return False
    try:
        runtime()
        if sys.platform != 'win32':
            from pi_display import library
            return hasattr(library(), 'ar_vk_window')
        return True
    except (AttributeError, OSError):
        return False


class Vulkan:
    yuv = bt709_only = True
    align = False
    renderer = 'Vulkan FIFO'

    def __init__(self, screen, clocked, frames, hwnd=None):
        self.lib = runtime()
        self.decode = native(C.CDLL(str(CODEC_PATH)), 'ar_decode422', I, P, P, I, P, I)
        code = SPV.read_bytes()
        if len(code)<20 or len(code)%4 or code[:4]!=b'\x03\x02#\x07':
            raise ValueError('Shader Vulkan invalide')
        self.code = (C.c_uint32*(len(code)//4)).from_buffer_copy(code)
        self.playout = Playout(frames, clocked)
        self.ptr = self.window = self.display = self.handle = None
        self.slot = 0
        self.presented = self.discarded = self.dropped = 0
        self.gpu = ''
        self.fallback = False
        self.shape = None
        self.ready, self.free = deque(), deque()
        self.stall = None
        self.mapped = False
        self.flight = {}
        self.direct_frames = 0
        if hwnd:
            self.handle = hwnd
        else:
            from pi_display import library
            self.wl = library()
            conn = native(self.wl, 'ar_vk_display', P, P)
            surface = native(self.wl, 'ar_vk_surface', P, P)
            self.window = native(self.wl, 'ar_vk_window', P, C.c_char_p)(screen.encode())
            if not self.window:
                raise RuntimeError('Surface Wayland indisponible')
            self.display, self.handle = conn(self.window), surface(self.window)

    def accept_size(self, w, h):
        if self.shape:
            return self.shape == (w, h)
        if (w, h) not in ((1920,1080), (3840,2160)):
            return False
        self.pitch, self.rows = w*2, h
        try:
            self.free.extend(C.create_string_buffer(w*h*2) for _ in range(self.playout.frames+3))
        except MemoryError:
            return False
        self.shape = w, h
        return True

    def write(self, src, stride, pts, num, den, codec=None, length=0):
        # Decoder owns a slot exclusively until it hands it off to the UI.
        if self.fallback:
            return
        try:
            frame = self.free.popleft()
        except IndexError:
            self.dropped += 1
            return
        if codec:
            if not self.decode(codec.ctx, src, length, frame, self.pitch):
                raise ValueError('Image VMX 422 invalide')
        elif stride == self.pitch:
            C.memmove(frame, src, len(frame))
        elif self.pitch <= stride <= 65536:
            for y in range(self.rows):
                C.memmove(C.addressof(frame)+y*self.pitch, src+y*stride, self.pitch)
        else:
            raise ValueError('Pas de ligne UYVY invalide')
        self.ready.append((self.playout.due(pts, num, den), frame, time.monotonic_ns()))

    def fail(self):
        self.fallback = True
        return -1

    def enable_mapping(self):
        # Keep slot zero for any CPU frames already held by the decoder at startup.
        # Longer playout queues retain the CPU pool to bound GPU allocations.
        if self.playout.frames>1 or not hasattr(self.lib,'slots') or os.getenv('ARBO_VK_STAGING'):
            return
        count=self.lib.slots(self.ptr)
        if count!=4:
            return
        mapped=deque()
        for slot in range(1,count):
            ptr=self.lib.buffer(self.ptr,slot,0)
            if not ptr:
                return
            frame=(C.c_ubyte*(self.pitch*self.rows)).from_address(ptr)
            frame.slot=slot
            mapped.append(frame)
        self.warmup=True
        self.mapped=True
        self.free=mapped

    def recycle(self,frame):
        if not self.mapped or hasattr(frame,'slot'):
            self.free.append(frame)

    def pump(self):
        if self.window:
            status = self.wl.pump(self.window)
            if status:
                return self.fail() if status<0 or status==3 else status
        for index in tuple(self.flight):
            status=self.lib.available(self.ptr,index)
            frame,submitted=self.flight[index]
            if status==1:
                del self.flight[index]
                self.free.append(frame)
            elif status!=2 or time.monotonic()-submitted>2:
                return self.fail()
        if not self.ready:
            return 0
        if not self.ptr:
            args=(self.rows//1080,self.code,C.sizeof(self.code),self.display,self.handle)
            if self.playout.frames<=1 and hasattr(self.lib,'open_slots') and not os.getenv('ARBO_VK_STAGING'):
                self.ptr=self.lib.open_slots(*args,4)
            if not self.ptr:
                self.ptr=self.lib.open(*args)
            if not self.ptr:
                return self.fail()
            self.gpu = self.lib.gpu(self.ptr).decode(errors='replace')
            self.enable_mapping()
        target = self.playout.now()
        if self.ready[0][0] > target:
            return 0
        while len(self.ready)>1 and self.ready[1][0]<=target:
            self.recycle(self.ready.popleft()[1])
            self.discarded += 1
        frame = self.ready[0][1]
        slot = getattr(frame,'slot',0 if self.mapped else self.slot)
        status = self.lib.available(self.ptr,slot)
        if status == 1:
            if not hasattr(frame,'slot'):
                dst = self.lib.buffer(self.ptr,slot,0)
                if not dst:
                    return self.fail()
                C.memmove(dst, frame, len(frame))
            status = self.lib.present(self.ptr,slot)
        if status == 2:
            now = time.monotonic()
            if self.stall is None:
                self.stall = now
            return self.fail() if now-self.stall > 2 else 0
        if status != 1:
            return self.fail()
        self.stall = None
        _, frame, stamp = self.ready.popleft()
        self.playout.submitted(stamp)
        if hasattr(frame,'slot'):
            self.flight[slot]=(frame,time.monotonic())
            self.direct_frames+=1
            # A single decoder delivers frames in order. When the first mapped
            # frame arrives, all earlier heap frames have left the playout queue.
            if self.warmup and self.lib.available(self.ptr,0)==1:
                ptr=self.lib.buffer(self.ptr,0,0)
                if ptr:
                    spare=(C.c_ubyte*(self.pitch*self.rows)).from_address(ptr)
                    spare.slot=0
                    self.free.append(spare)
                    self.warmup=False
        else:
            self.recycle(frame)
        self.presented += 1
        self.slot ^= 1
        return 0

    def close(self):
        if self.ptr:
            self.lib.close(self.ptr)
            self.ptr = None
        if self.window:
            self.wl.close(self.window)
            self.window = None
