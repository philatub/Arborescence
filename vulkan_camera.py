"""Optional I420 pre-processing. Encoder consumes the mapped output synchronously."""
import ctypes as C
from functools import lru_cache
import time
from concurrent.futures import ThreadPoolExecutor

from common import I, P, native
from vulkan_display import LIB, DIR

SHADER = DIR/'camera.spv'


@lru_cache(maxsize=1)
def runtime():
    lib = C.CDLL(str(LIB))
    lib.create = native(lib,'ar_camera',P,I,P,C.c_size_t)
    lib.free = native(lib,'ar_free',None,P)
    lib.buffer = native(lib,'ar_map',P,P,I,I)
    lib.submit = native(lib,'ar_submit',I,P,I)
    lib.wait = native(lib,'ar_wait',I,P,I)
    lib.gpu = native(lib,'ar_gpu',C.c_char_p,P)
    return lib


def supported():
    if not LIB.is_file() or not SHADER.is_file():
        return False
    try:
        runtime()
        return True
    except (AttributeError,OSError):
        return False


def configure(cam):
    if (cam.sampling!='420' or (cam.w,cam.h) not in ((1920,1080),(3840,2160))
            or cam.transform not in ('mirror','hd') or (cam.transform=='hd' and cam.h!=2160)):
        raise ValueError('Vulkan caméra requiert I420 HD ou UHD, réduction depuis UHD uniquement')
    if not supported():
        raise ValueError('Module Vulkan caméra absent')
    cam.tx_size=(1920,1080) if cam.transform=='hd' else (cam.w,cam.h)
    if cam.transform=='hd' and hasattr(cam,'tcp_mode'):
        cam.tcp_mode='direct'
        cam.requested_tcp_mode=None
    cam.processing=None


class Processor:
    def __init__(self, cam):
        configure(cam)
        self.lib=runtime()
        data=SHADER.read_bytes()
        if len(data)<20 or len(data)%4 or data[:4]!=b'\x03\x02#\x07':
            raise ValueError('Shader caméra invalide')
        binary=(C.c_uint32*(len(data)//4)).from_buffer_copy(data)
        mode=3 if cam.transform=='hd' else cam.h//1080
        self.ptr=self.lib.create(mode,binary,len(data))
        if not self.ptr:
            raise RuntimeError('Initialisation Vulkan caméra impossible')
        try:
            self.name=self.lib.gpu(self.ptr).decode(errors='replace')
            self.inputs=[self.view(i,0,cam.w*cam.h*3//2) for i in range(2)]
            self.outputs=[self.view(i,1,cam.tx_size[0]*cam.tx_size[1]*3//2) for i in range(2)]
        except BaseException:
            self.close()
            raise

    def view(self, slot, output, size):
        ptr=self.lib.buffer(self.ptr,slot,output)
        if not ptr:
            raise RuntimeError('Tampon Vulkan indisponible')
        return (C.c_ubyte*size).from_address(ptr)

    def convert(self, raw, slot):
        buf=self.inputs[slot]
        if len(raw)!=len(buf):
            raise ValueError('Taille de capture I420 incorrecte')
        if raw is not buf:
            C.memmove(buf,raw,len(buf))
        if not self.lib.submit(self.ptr,slot) or not self.lib.wait(self.ptr,slot):
            raise RuntimeError('Calcul Vulkan caméra interrompu')
        return self.outputs[slot]

    def close(self):
        if self.ptr:
            self.lib.free(self.ptr)
            self.ptr=None


def processed(cam, frames):
    # The producer owns input and Vulkan. While the encoder reads output i,
    # prepare i+1. Never reuse i until the synchronous encoder has returned.
    cached=None
    if getattr(cam,'cache_uhd_output',False) and cam.transform=='mirror':
        cached=[C.create_string_buffer(cam.w*cam.h*3//2) for _ in range(2)]
    engine=Processor(cam)
    cam.capture_buffers=engine.inputs
    def prepare(slot):
        raw=next(frames,None)
        if raw is None:
            return None
        start=time.monotonic()
        if raw is engine.inputs[slot ^ 1]:
            raise RuntimeError('Tampon vidéo hors séquence')
        out=engine.convert(raw,slot)
        if cached:
            C.memmove(cached[slot],out,len(out))
            out=cached[slot]
        out.ready_at=getattr(raw,'ready_at',start)
        out.sequence=cam.sequence
        return out,time.monotonic()-start,raw is engine.inputs[slot]
    try:
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='ArboCapture') as worker:
            slot=0
            cost=total=0
            pending=worker.submit(prepare,slot)
            try:
                while not cam.stopped.is_set():
                    result=pending.result()
                    if result is None or cam.stopped.is_set():
                        return
                    out,elapsed,mapped=result
                    cost+=elapsed
                    total+=1
                    cam.processing=dict(mode=cam.transform,gpu=engine.name,
                                        meanMs=round(1000*cost/total,3),mappedInput=mapped,cachedOutput=bool(cached))
                    slot^=1
                    pending=worker.submit(prepare,slot)
                    yield out
            finally:
                pending.cancel()
                proc=cam.process
                if not pending.done() and proc and proc.poll() is None:
                    proc.kill()
                # Release camera requests on the capture thread after the last read.
                worker.submit(frames.close).result()
    finally:
        cam.capture_buffers=None
        engine.close()
